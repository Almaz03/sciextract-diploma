package pipeline

import (
	"testing"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// defaultCfg returns a pointer to a default config for testing.
func defaultCfg() *config.Config {
	c := config.DefaultConfig()
	return &c
}

// --- Mock embedding client ---

type mockEmbeddingClient struct {
	vecs [][]float32
}

func (m *mockEmbeddingClient) Encode(texts []string) ([][]float32, error) {
	if m.vecs == nil {
		return nil, nil
	}
	out := make([][]float32, len(texts))
	for i := range texts {
		if i < len(m.vecs) {
			out[i] = m.vecs[i]
		} else {
			out[i] = m.vecs[len(m.vecs)-1]
		}
	}
	return out, nil
}

// --- filterSections tests ---

func TestFilterSections_Disabled(t *testing.T) {
	cfg := defaultCfg()
	cfg.SectionsOnly = false

	sections := []model.Section{
		{Name: "Abstract", Text: "text"},
		{Name: "Methods", Text: "text"},
	}

	result := filterSections(sections, cfg)
	if len(result) != 2 {
		t.Errorf("want 2, got %d", len(result))
	}
}

func TestFilterSections_Enabled(t *testing.T) {
	cfg := defaultCfg()
	cfg.SectionsOnly = true
	cfg.TargetSections = []string{"introduction", "conclusion"}

	sections := []model.Section{
		{Name: "Abstract", Text: "abstract text"},
		{Name: "Introduction", Text: "intro text"},
		{Name: "Methods", Text: "methods text"},
		{Name: "Conclusion", Text: "conclusion text"},
	}

	result := filterSections(sections, cfg)
	if len(result) != 2 {
		t.Fatalf("want 2 sections, got %d", len(result))
	}
	if result[0].Name != "Introduction" {
		t.Errorf("want Introduction, got %s", result[0].Name)
	}
	if result[1].Name != "Conclusion" {
		t.Errorf("want Conclusion, got %s", result[1].Name)
	}
}

func TestFilterSections_FallbackWhenNoMatch(t *testing.T) {
	cfg := defaultCfg()
	cfg.SectionsOnly = true
	cfg.TargetSections = []string{"introduction"}

	sections := []model.Section{
		{Name: "full_text", Text: "whole document"},
	}

	result := filterSections(sections, cfg)
	// Should fall back to all sections.
	if len(result) != 1 {
		t.Fatalf("want 1 (fallback), got %d", len(result))
	}
	if result[0].Name != "full_text" {
		t.Errorf("want full_text, got %s", result[0].Name)
	}
}

func TestFilterSections_DeduplicatesSameName(t *testing.T) {
	cfg := defaultCfg()
	cfg.SectionsOnly = true
	cfg.TargetSections = []string{"introduction"}

	sections := []model.Section{
		{Name: "Introduction", Text: "first"},
		{Name: "Introduction", Text: "duplicate"},
	}

	result := filterSections(sections, cfg)
	if len(result) != 1 {
		t.Fatalf("want 1 (deduped), got %d", len(result))
	}
}

// --- computeContextSimilarity tests ---

func TestComputeContextSimilarity_NoProblems(t *testing.T) {
	chunks := []model.Chunk{{Text: "some text", Section: "intro"}}
	emb := &mockEmbeddingClient{vecs: [][]float32{{1, 0}}}
	result := computeContextSimilarity(chunks, nil, emb)
	if result != nil {
		t.Errorf("want nil for no problems, got %v", *result)
	}
}

func TestComputeContextSimilarity_NoChunks(t *testing.T) {
	problems := []model.Problem{{Problem: "test"}}
	emb := &mockEmbeddingClient{vecs: [][]float32{{1, 0}}}
	result := computeContextSimilarity(nil, problems, emb)
	if result != nil {
		t.Errorf("want nil for no chunks, got %v", *result)
	}
}

func TestComputeContextSimilarity_NilEmbClient(t *testing.T) {
	chunks := []model.Chunk{{Text: "some text", Section: "intro"}}
	problems := []model.Problem{{Problem: "test"}}
	result := computeContextSimilarity(chunks, problems, nil)
	if result != nil {
		t.Errorf("want nil for nil emb client, got %v", *result)
	}
}

// --- truncate tests ---

func TestTruncate(t *testing.T) {
	if truncate("hello", 10) != "hello" {
		t.Error("short string should not be truncated")
	}
	if truncate("hello world", 5) != "hello..." {
		t.Error("long string should be truncated")
	}
}
