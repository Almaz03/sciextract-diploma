package llmclient

import (
	"fmt"
)

// Embedder computes text embeddings.
// In Go backend, this is a placeholder — real embedding would require
// calling an external embedding server or using a Go ML library.
type Embedder struct{}

// NewEmbedder creates a new embedding client.
func NewEmbedder() *Embedder {
	return &Embedder{}
}

// Encode returns normalized embedding vectors for the given texts.
// This is a stub — in production, it should call an embedding server.
func (e *Embedder) Encode(texts []string) ([][]float64, error) {
	if len(texts) == 0 {
		return nil, fmt.Errorf("no texts provided")
	}

	// Stub: return zero vectors.
	// Real implementation should call sentence-transformers server or similar.
	dim := 384 // all-MiniLM-L6-v2 dimension
	result := make([][]float64, len(texts))
	for i := range texts {
		result[i] = make([]float64, dim)
	}
	return result, nil
}
