package embedding

import (
	"math"
	"testing"
)

func TestCosineSimilarity_IdenticalVectors(t *testing.T) {
	a := []float32{1, 2, 3}
	sim := CosineSimilarity(a, a)
	if math.Abs(sim-1.0) > 1e-6 {
		t.Errorf("identical vectors: want 1.0, got %f", sim)
	}
}

func TestCosineSimilarity_OrthogonalVectors(t *testing.T) {
	a := []float32{1, 0, 0}
	b := []float32{0, 1, 0}
	sim := CosineSimilarity(a, b)
	if math.Abs(sim) > 1e-6 {
		t.Errorf("orthogonal vectors: want 0.0, got %f", sim)
	}
}

func TestCosineSimilarity_OppositeVectors(t *testing.T) {
	a := []float32{1, 2, 3}
	b := []float32{-1, -2, -3}
	sim := CosineSimilarity(a, b)
	if math.Abs(sim-(-1.0)) > 1e-6 {
		t.Errorf("opposite vectors: want -1.0, got %f", sim)
	}
}

func TestCosineSimilarity_KnownAngle(t *testing.T) {
	// 45 degree angle in 2D: cos(45) ~ 0.7071
	a := []float32{1, 0}
	b := []float32{1, 1}
	sim := CosineSimilarity(a, b)
	want := 1.0 / math.Sqrt(2)
	if math.Abs(sim-want) > 1e-4 {
		t.Errorf("45-degree: want %f, got %f", want, sim)
	}
}

func TestCosineSimilarity_DifferentLengths(t *testing.T) {
	a := []float32{1, 2}
	b := []float32{1, 2, 3}
	sim := CosineSimilarity(a, b)
	if sim != 0 {
		t.Errorf("different lengths: want 0, got %f", sim)
	}
}

func TestCosineSimilarity_EmptyVectors(t *testing.T) {
	sim := CosineSimilarity(nil, nil)
	if sim != 0 {
		t.Errorf("nil vectors: want 0, got %f", sim)
	}
	sim = CosineSimilarity([]float32{}, []float32{})
	if sim != 0 {
		t.Errorf("empty vectors: want 0, got %f", sim)
	}
}

func TestCosineSimilarity_ZeroVector(t *testing.T) {
	a := []float32{0, 0, 0}
	b := []float32{1, 2, 3}
	sim := CosineSimilarity(a, b)
	if sim != 0 {
		t.Errorf("zero vector: want 0, got %f", sim)
	}
}

func TestNoopEmbeddingClient(t *testing.T) {
	c := NoopEmbeddingClient{}
	vecs, err := c.Encode([]string{"hello", "world"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if vecs != nil {
		t.Errorf("noop client: want nil, got %v", vecs)
	}
}

func TestNoopEmbeddingClient_Empty(t *testing.T) {
	c := NoopEmbeddingClient{}
	vecs, err := c.Encode(nil)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if vecs != nil {
		t.Errorf("noop client empty: want nil, got %v", vecs)
	}
}
