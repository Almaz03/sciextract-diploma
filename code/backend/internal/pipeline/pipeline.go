// Package pipeline orchestrates the full extraction flow:
// PDF parse -> section filter -> chunk -> extract -> dedup -> consolidate -> output.
package pipeline

import (
	"context"
	"fmt"
	"log/slog"
	"math"
	"regexp"
	"strings"
	"time"

	"github.com/almaz03/sciextract-go/internal/chunker"
	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/embedding"
	"github.com/almaz03/sciextract-go/internal/extractor"
	"github.com/almaz03/sciextract-go/internal/model"
	"github.com/almaz03/sciextract-go/internal/pdfparser"
	"github.com/almaz03/sciextract-go/internal/postprocessor"
)

// ProcessPaper runs the full extraction pipeline on a single PDF file.
//
// Steps:
//  1. Parse PDF into sections.
//  2. Filter sections if sections_only mode is enabled.
//  3. Chunk sections (or merge all text into one chunk).
//  4. Extract problems from each chunk via LLM.
//  5. Deduplicate.
//  6. Consolidate to one problem if strategy is "focused" or "markers".
//  7. Compute quality metrics (perplexity, context similarity).
//  8. Structure the output.
func ProcessPaper(
	ctx context.Context,
	filepath string,
	cfg *config.Config,
	llm extractor.LLMClient,
	emb embedding.EmbeddingClient,
) (map[string]interface{}, error) {
	start := time.Now()
	slog.Info("processing paper", "file", filepath)

	// Step 1: Parse PDF.
	doc, err := pdfparser.ParsePDF(filepath)
	if err != nil {
		return nil, fmt.Errorf("parse PDF: %w", err)
	}
	slog.Info("parsed PDF",
		"pages", doc.NumPages,
		"sections", len(doc.Sections),
		"title", truncate(doc.Title, 60),
	)

	// Step 2: Filter sections if sections_only.
	sections := filterSections(doc.Sections, cfg)

	// Step 3: Chunk.
	var chunks []model.Chunk
	if cfg.NoChunking {
		var parts []string
		for _, s := range sections {
			t := strings.TrimSpace(s.Text)
			if t != "" {
				parts = append(parts, t)
			}
		}
		fullText := strings.Join(parts, "\n\n")
		chunks = []model.Chunk{
			{Text: fullText, Section: "full_document", Index: 0, Total: 1, PageStart: 1, PageEnd: doc.NumPages},
		}
	} else {
		chunks = chunker.ChunkDocumentSections(sections, *cfg)
	}
	slog.Info("chunked document", "chunks", len(chunks))

	// Step 4: Extract problems from each chunk.
	var allProblems []model.Problem
	var allPerplexities []float64

	for _, ch := range chunks {
		problems, ppl, err := extractor.ExtractProblems(ctx, ch.Text, ch.Section, llm, *cfg)
		if err != nil {
			slog.Warn("extraction failed for chunk",
				"section", ch.Section,
				"index", ch.Index,
				"error", err,
			)
			continue
		}
		for i := range problems {
			if problems[i].PageStart == 0 {
				problems[i].PageStart = ch.PageStart
			}
			if problems[i].PageEnd == 0 {
				problems[i].PageEnd = ch.PageEnd
			}
		}
		allProblems = append(allProblems, problems...)
		if ppl != nil {
			allPerplexities = append(allPerplexities, *ppl)
		}
		slog.Info("extracted from chunk",
			"chunk", fmt.Sprintf("%d/%d", ch.Index+1, ch.Total),
			"section", ch.Section,
			"problems", len(problems),
		)
	}

	// Step 5: Deduplicate.
	deduped, err := postprocessor.Deduplicate(
		allProblems, emb, cfg.DedupThreshold, cfg.SectionPriorities,
	)
	if err != nil {
		slog.Warn("deduplication error, using raw problems", "error", err)
		deduped = allProblems
	}
	slog.Info("deduplication done",
		"raw", len(allProblems),
		"deduped", len(deduped),
	)

	// Step 6: Consolidate for single-problem strategies.
	if (cfg.PromptStrategy == "focused" || cfg.PromptStrategy == "markers") && len(deduped) > 1 {
		consolidated, consPPL, consErr := extractor.ConsolidateFocused(ctx, deduped, llm, *cfg)
		if consErr != nil {
			slog.Warn("consolidation failed, keeping deduped set", "error", consErr)
		} else {
			deduped = consolidated
			inferProblemPages(deduped, sections)
			if consPPL != nil {
				allPerplexities = append(allPerplexities, *consPPL)
			}
		}
		slog.Info("consolidated", "count", len(deduped))
	}

	// Step 7: Compute quality metrics.
	var avgPerplexity *float64
	if len(allPerplexities) > 0 {
		sum := 0.0
		for _, p := range allPerplexities {
			sum += p
		}
		avg := sum / float64(len(allPerplexities))
		avgPerplexity = &avg
	}

	ctxSim := computeContextSimilarity(chunks, deduped, emb)

	// Step 8: Structure output.
	elapsed := time.Since(start).Seconds()
	result := postprocessor.StructureOutput(doc, deduped, avgPerplexity, ctxSim, cfg, elapsed)

	// Patch metadata with actual chunk count.
	if md, ok := result["metadata"].(map[string]interface{}); ok {
		md["chunks_processed"] = len(chunks)
	}

	slog.Info("pipeline complete",
		"elapsed_sec", math.Round(elapsed*10)/10,
		"problems", len(deduped),
	)

	return result, nil
}

func inferProblemPages(problems []model.Problem, sections []model.Section) {
	byName := make(map[string]model.Section, len(sections))
	for _, section := range sections {
		byName[strings.ToLower(section.Name)] = section
	}
	for i := range problems {
		if problems[i].PageStart != 0 {
			continue
		}
		if section, ok := byName[strings.ToLower(problems[i].Section)]; ok {
			problems[i].PageStart = section.PageStart
			problems[i].PageEnd = section.PageEnd
			continue
		}
		evidence := strings.TrimSpace(problems[i].Evidence)
		if evidence == "" {
			continue
		}
		for _, section := range sections {
			if strings.Contains(section.Text, evidence) {
				problems[i].PageStart = section.PageStart
				problems[i].PageEnd = section.PageEnd
				break
			}
		}
	}
}

// filterSections applies sections_only filtering if enabled.
func filterSections(sections []model.Section, cfg *config.Config) []model.Section {
	if !cfg.SectionsOnly {
		return sections
	}

	target := make(map[string]bool, len(cfg.TargetSections))
	for _, t := range cfg.TargetSections {
		target[strings.ToLower(t)] = true
	}

	seen := make(map[string]bool)
	var filtered []model.Section
	for _, s := range sections {
		name := strings.ToLower(s.Name)
		if target[name] && !seen[name] {
			filtered = append(filtered, s)
			seen[name] = true
		}
	}

	if len(filtered) > 0 {
		names := make([]string, len(filtered))
		for i, s := range filtered {
			names[i] = s.Name
		}
		slog.Info("sections_only filter",
			"kept", len(filtered),
			"total", len(sections),
			"sections", names,
		)
		return filtered
	}

	slog.Warn("sections_only: no target sections found, using all",
		"available", sectionNames(sections),
	)
	return sections
}

// computeContextSimilarity computes cosine similarity between extracted
// problem statements and source text using sentence-level matching.
//
// Strategy (matches Python):
//  1. Evidence quotes as strongest grounding signal.
//  2. Source chunk sentences split at sentence boundaries.
//  3. For each problem, find max similarity to any reference sentence.
//  4. Return the mean of max similarities.
func computeContextSimilarity(
	chunks []model.Chunk,
	problems []model.Problem,
	emb embedding.EmbeddingClient,
) *float64 {
	if len(problems) == 0 || len(chunks) == 0 || emb == nil {
		return nil
	}

	// Collect problem texts.
	var problemTexts []string
	for _, p := range problems {
		if p.Problem != "" {
			problemTexts = append(problemTexts, p.Problem)
		}
	}
	if len(problemTexts) == 0 {
		return nil
	}

	// Build reference texts: evidence quotes + source sentences.
	var refTexts []string

	for _, p := range problems {
		ev := strings.TrimSpace(p.Evidence)
		if len(ev) > 20 {
			refTexts = append(refTexts, ev)
		}
	}

	sentenceRe := regexp.MustCompile(`[.!?]\s+`)
	for _, ch := range chunks {
		text := strings.TrimSpace(ch.Text)
		if text == "" {
			continue
		}
		sentences := sentenceRe.Split(text, -1)
		for _, s := range sentences {
			s = strings.TrimSpace(s)
			if len(s) > 30 && len(s) < 500 {
				refTexts = append(refTexts, s)
			}
		}
	}

	if len(refTexts) == 0 {
		return nil
	}

	// Cap at 200 sentences.
	if len(refTexts) > 200 {
		refTexts = refTexts[:200]
	}

	// Encode both sets.
	refEmbs, err := emb.Encode(refTexts)
	if err != nil || refEmbs == nil {
		slog.Warn("context similarity: failed to encode references", "error", err)
		return nil
	}

	probEmbs, err := emb.Encode(problemTexts)
	if err != nil || probEmbs == nil {
		slog.Warn("context similarity: failed to encode problems", "error", err)
		return nil
	}

	// For each problem, find max similarity to any reference.
	var sumMax float64
	for _, pe := range probEmbs {
		maxSim := -1.0
		for _, re := range refEmbs {
			sim := embedding.CosineSimilarity(pe, re)
			if sim > maxSim {
				maxSim = sim
			}
		}
		sumMax += maxSim
	}

	avg := sumMax / float64(len(probEmbs))
	return &avg
}

func sectionNames(sections []model.Section) []string {
	names := make([]string, len(sections))
	for i, s := range sections {
		names[i] = s.Name
	}
	return names
}

func truncate(s string, maxLen int) string {
	if len(s) <= maxLen {
		return s
	}
	return s[:maxLen] + "..."
}
