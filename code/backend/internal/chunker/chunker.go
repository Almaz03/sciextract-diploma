// Package chunker splits parsed document sections into LLM-sized chunks.
package chunker

import (
	"sort"
	"strings"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// ChunkText splits text into chunks of approximately chunkSize tokens,
// respecting paragraph boundaries (\n\n). Overlap is applied by carrying
// trailing characters from the previous chunk.
//
// Token approximation: 1 token ≈ 4 characters.
func ChunkText(text, section string, chunkSize, overlap int) []model.Chunk {
	return ChunkTextWithPages(text, section, chunkSize, overlap, 0, 0)
}

// ChunkTextWithPages splits text into chunks and carries section page metadata.
func ChunkTextWithPages(text, section string, chunkSize, overlap, pageStart, pageEnd int) []model.Chunk {
	trimmed := strings.TrimSpace(text)
	if trimmed == "" {
		return nil
	}

	// Approximate token count (1 token ≈ 4 chars).
	approxTokens := len(trimmed) / 4
	if approxTokens <= chunkSize {
		return []model.Chunk{
			{Text: trimmed, Section: section, Index: 0, Total: 1, PageStart: pageStart, PageEnd: pageEnd},
		}
	}

	paragraphs := strings.Split(trimmed, "\n\n")
	overlapChars := overlap * 4

	var chunks []string
	var currentParts []string
	currentLen := 0

	for _, para := range paragraphs {
		para = strings.TrimSpace(para)
		if para == "" {
			continue
		}

		paraTokens := len(para) / 4

		if currentLen+paraTokens > chunkSize && len(currentParts) > 0 {
			// Finalize current chunk.
			chunkStr := strings.Join(currentParts, "\n\n")
			chunks = append(chunks, chunkStr)

			// Start new chunk with overlap from previous.
			overlapText := ""
			if overlapChars > 0 && len(chunkStr) > overlapChars {
				overlapText = chunkStr[len(chunkStr)-overlapChars:]
			} else if overlapChars > 0 {
				overlapText = chunkStr
			}

			if overlapText != "" {
				currentParts = []string{overlapText, para}
				currentLen = len(overlapText)/4 + paraTokens
			} else {
				currentParts = []string{para}
				currentLen = paraTokens
			}
		} else {
			currentParts = append(currentParts, para)
			currentLen += paraTokens
		}
	}

	// Flush remaining.
	if len(currentParts) > 0 {
		chunks = append(chunks, strings.Join(currentParts, "\n\n"))
	}

	total := len(chunks)
	result := make([]model.Chunk, total)
	for i, c := range chunks {
		result[i] = model.Chunk{
			Text:      c,
			Section:   section,
			Index:     i,
			Total:     total,
			PageStart: pageStart,
			PageEnd:   pageEnd,
		}
	}
	return result
}

// ChunkDocumentSections chunks all sections of a document, ordering them by
// section priority (highest first) from the config.
func ChunkDocumentSections(sections []model.Section, cfg config.Config) []model.Chunk {
	// Sort by priority descending.
	sorted := make([]model.Section, len(sections))
	copy(sorted, sections)

	priorities := cfg.SectionPriorities
	sort.SliceStable(sorted, func(i, j int) bool {
		pi := priorities[strings.ToLower(sorted[i].Name)]
		pj := priorities[strings.ToLower(sorted[j].Name)]
		return pi > pj
	})

	var all []model.Chunk
	for _, sec := range sorted {
		chunks := ChunkTextWithPages(sec.Text, sec.Name, cfg.ChunkSize, cfg.ChunkOverlap, sec.PageStart, sec.PageEnd)
		all = append(all, chunks...)
	}

	return all
}
