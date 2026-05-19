package postprocessor

import (
	"log/slog"
	"strings"
	"github.com/almaz03/sciextract-go/internal/embedding"
	"github.com/almaz03/sciextract-go/internal/model"
)

// Deduplicate removes duplicate problems using semantic similarity when an
// embedding client is available, falling back to normalized edit distance.
//
// threshold is the cosine similarity (or 1-editDistance) above which two
// problems are considered duplicates. sectionPriorities maps lowercased
// section names to priority values; higher priority problems are kept.
func Deduplicate(
	problems []model.Problem,
	embClient embedding.EmbeddingClient,
	threshold float64,
	sectionPriorities map[string]int,
) ([]model.Problem, error) {
	if len(problems) <= 1 {
		return problems, nil
	}

	texts := make([]string, len(problems))
	for i := range problems {
		texts[i] = problems[i].Problem
	}

	// Try embedding-based dedup first.
	var embeddings [][]float32
	if embClient != nil {
		var err error
		embeddings, err = embClient.Encode(texts)
		if err != nil {
			slog.Warn("embedding encode failed, falling back to string dedup", "err", err)
			embeddings = nil
		}
	}

	if embeddings != nil && len(embeddings) == len(problems) {
		return dedupByEmbedding(problems, embeddings, threshold, sectionPriorities), nil
	}

	return dedupByEditDistance(problems, threshold, sectionPriorities), nil
}

// dedupByEmbedding uses pairwise cosine similarity for greedy deduplication.
func dedupByEmbedding(
	problems []model.Problem,
	embeddings [][]float32,
	threshold float64,
	priorities map[string]int,
) []model.Problem {
	keep := make([]bool, len(problems))
	for i := range keep {
		keep[i] = true
	}

	for i := 0; i < len(problems); i++ {
		if !keep[i] {
			continue
		}
		for j := i + 1; j < len(problems); j++ {
			if !keep[j] {
				continue
			}
			sim := embedding.CosineSimilarity(embeddings[i], embeddings[j])
			if sim >= threshold {
				pi := priorities[strings.ToLower(problems[i].Section)]
				pj := priorities[strings.ToLower(problems[j].Section)]
				if pi >= pj {
					keep[j] = false
				} else {
					keep[i] = false
					break
				}
			}
		}
	}

	return collect(problems, keep)
}

// dedupByEditDistance uses normalized Levenshtein distance as a fallback when
// embeddings are unavailable.
func dedupByEditDistance(
	problems []model.Problem,
	threshold float64,
	priorities map[string]int,
) []model.Problem {
	keep := make([]bool, len(problems))
	for i := range keep {
		keep[i] = true
	}

	normalized := make([]string, len(problems))
	for i := range problems {
		normalized[i] = strings.ToLower(strings.TrimSpace(problems[i].Problem))
	}

	for i := 0; i < len(problems); i++ {
		if !keep[i] {
			continue
		}
		for j := i + 1; j < len(problems); j++ {
			if !keep[j] {
				continue
			}
			sim := 1.0 - normalizedEditDistance(normalized[i], normalized[j])
			if sim >= threshold {
				pi := priorities[strings.ToLower(problems[i].Section)]
				pj := priorities[strings.ToLower(problems[j].Section)]
				if pi >= pj {
					keep[j] = false
				} else {
					keep[i] = false
					break
				}
			}
		}
	}

	return collect(problems, keep)
}

// collect returns elements where keep[i] is true.
func collect(problems []model.Problem, keep []bool) []model.Problem {
	var out []model.Problem
	removed := 0
	for i, p := range problems {
		if keep[i] {
			out = append(out, p)
		} else {
			removed++
		}
	}
	if removed > 0 {
		slog.Info("deduplication complete", "removed", removed)
	}
	return out
}

// normalizedEditDistance computes Levenshtein distance / max(len(a), len(b)).
// Returns 0.0 for identical strings, 1.0 for completely different strings.
func normalizedEditDistance(a, b string) float64 {
	ra := []rune(a)
	rb := []rune(b)
	la := len(ra)
	lb := len(rb)

	maxLen := la
	if lb > maxLen {
		maxLen = lb
	}
	if maxLen == 0 {
		return 0
	}

	// Standard DP Levenshtein with two rows.
	prev := make([]int, lb+1)
	curr := make([]int, lb+1)
	for j := 0; j <= lb; j++ {
		prev[j] = j
	}

	for i := 1; i <= la; i++ {
		curr[0] = i
		for j := 1; j <= lb; j++ {
			cost := 1
			if ra[i-1] == rb[j-1] {
				cost = 0
			}
			del := prev[j] + 1
			ins := curr[j-1] + 1
			sub := prev[j-1] + cost
			curr[j] = min3(del, ins, sub)
		}
		prev, curr = curr, prev
	}

	return float64(prev[lb]) / float64(maxLen)
}

func min3(a, b, c int) int {
	if a < b {
		if a < c {
			return a
		}
		return c
	}
	if b < c {
		return b
	}
	return c
}
