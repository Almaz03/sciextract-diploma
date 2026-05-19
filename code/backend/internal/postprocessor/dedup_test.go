package postprocessor

import (
	"testing"

	"github.com/almaz03/sciextract-go/internal/embedding"
	"github.com/almaz03/sciextract-go/internal/model"
)

// mockEmbeddingClient returns pre-set embeddings.
type mockEmbeddingClient struct {
	vecs [][]float32
}

func (m *mockEmbeddingClient) Encode(texts []string) ([][]float32, error) {
	if len(m.vecs) == 0 {
		return nil, nil
	}
	// Return first len(texts) vectors (or repeat if needed).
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

func TestDeduplicate_IdenticalProblems(t *testing.T) {
	problems := []model.Problem{
		{Problem: "Neural networks lack interpretability", Section: "introduction", Type: "primary"},
		{Problem: "Neural networks lack interpretability", Section: "conclusion", Type: "primary"},
	}

	// Identical vectors -> cosine similarity = 1.0
	client := &mockEmbeddingClient{
		vecs: [][]float32{{1, 0, 0}, {1, 0, 0}},
	}
	priorities := map[string]int{"introduction": 3, "conclusion": 2}

	result, err := Deduplicate(problems, client, 0.85, priorities)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 1 {
		t.Fatalf("want 1 problem, got %d", len(result))
	}
	if result[0].Section != "introduction" {
		t.Errorf("want introduction kept, got %s", result[0].Section)
	}
}

func TestDeduplicate_DifferentProblems(t *testing.T) {
	problems := []model.Problem{
		{Problem: "Scalability of transformers", Section: "introduction"},
		{Problem: "Data privacy in federated learning", Section: "introduction"},
	}

	// Orthogonal vectors -> cosine similarity = 0
	client := &mockEmbeddingClient{
		vecs: [][]float32{{1, 0, 0}, {0, 1, 0}},
	}
	priorities := map[string]int{"introduction": 3}

	result, err := Deduplicate(problems, client, 0.85, priorities)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 2 {
		t.Fatalf("want 2 problems, got %d", len(result))
	}
}

func TestDeduplicate_SectionPriority(t *testing.T) {
	problems := []model.Problem{
		{Problem: "Same problem statement", Section: "conclusion"},
		{Problem: "Same problem statement", Section: "abstract"},
	}

	// Identical vectors
	client := &mockEmbeddingClient{
		vecs: [][]float32{{1, 1, 0}, {1, 1, 0}},
	}
	priorities := map[string]int{"abstract": 5, "conclusion": 2}

	result, err := Deduplicate(problems, client, 0.85, priorities)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 1 {
		t.Fatalf("want 1, got %d", len(result))
	}
	// abstract has higher priority, should be kept
	if result[0].Section != "abstract" {
		t.Errorf("want abstract kept, got %s", result[0].Section)
	}
}

func TestDeduplicate_SingleProblem(t *testing.T) {
	problems := []model.Problem{
		{Problem: "Only one", Section: "introduction"},
	}
	result, err := Deduplicate(problems, nil, 0.85, nil)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 1 {
		t.Fatalf("want 1, got %d", len(result))
	}
}

func TestDeduplicate_FallbackStringDedup(t *testing.T) {
	problems := []model.Problem{
		{Problem: "Neural networks lack interpretability", Section: "introduction"},
		{Problem: "Neural networks lack interpretability", Section: "conclusion"},
	}

	// Use NoopClient to force string-based fallback.
	noop := embedding.NoopEmbeddingClient{}
	priorities := map[string]int{"introduction": 3, "conclusion": 2}

	result, err := Deduplicate(problems, noop, 0.85, priorities)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 1 {
		t.Fatalf("want 1 after string dedup, got %d", len(result))
	}
}

func TestNormalizedEditDistance(t *testing.T) {
	tests := []struct {
		a, b string
		want float64
	}{
		{"", "", 0},
		{"abc", "abc", 0},
		{"abc", "xyz", 1.0},
		{"kitten", "sitting", 3.0 / 7.0},
	}
	for _, tc := range tests {
		got := normalizedEditDistance(tc.a, tc.b)
		diff := got - tc.want
		if diff < 0 {
			diff = -diff
		}
		if diff > 0.01 {
			t.Errorf("editDist(%q, %q) = %f, want %f", tc.a, tc.b, got, tc.want)
		}
	}
}
