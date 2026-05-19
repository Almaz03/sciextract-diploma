// Package embedding provides clients for computing text embeddings.
package embedding

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"time"
)

// EmbeddingClient computes dense vector representations of text.
type EmbeddingClient interface {
	Encode(texts []string) ([][]float32, error)
}

// ---- HTTP client ----

// HTTPEmbeddingClient calls an OpenAI-compatible /v1/embeddings endpoint.
type HTTPEmbeddingClient struct {
	BaseURL    string
	Model      string
	HTTPClient *http.Client
}

type embeddingRequest struct {
	Input []string `json:"input"`
	Model string   `json:"model"`
}

type embeddingResponse struct {
	Data []struct {
		Embedding []float32 `json:"embedding"`
	} `json:"data"`
}

// NewHTTPClient returns an HTTPEmbeddingClient with sensible defaults.
func NewHTTPClient(baseURL, model string) *HTTPEmbeddingClient {
	return &HTTPEmbeddingClient{
		BaseURL: baseURL,
		Model:   model,
		HTTPClient: &http.Client{
			Timeout: 60 * time.Second,
		},
	}
}

// Encode sends texts to the embedding service and returns vectors.
func (c *HTTPEmbeddingClient) Encode(texts []string) ([][]float32, error) {
	if len(texts) == 0 {
		return nil, nil
	}

	body, err := json.Marshal(embeddingRequest{
		Input: texts,
		Model: c.Model,
	})
	if err != nil {
		return nil, fmt.Errorf("marshal embedding request: %w", err)
	}

	url := c.BaseURL + "/v1/embeddings"
	resp, err := c.HTTPClient.Post(url, "application/json", bytes.NewReader(body))
	if err != nil {
		return nil, fmt.Errorf("embedding request to %s: %w", url, err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusOK {
		raw, _ := io.ReadAll(resp.Body)
		return nil, fmt.Errorf("embedding service returned %d: %s", resp.StatusCode, string(raw))
	}

	var result embeddingResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode embedding response: %w", err)
	}

	out := make([][]float32, len(result.Data))
	for i, d := range result.Data {
		out[i] = d.Embedding
	}
	return out, nil
}

// ---- Noop client ----

// NoopEmbeddingClient returns nil embeddings. Used when no embedding service
// is available; callers should fall back to string-based dedup.
type NoopEmbeddingClient struct{}

// NewNoopClient returns a new NoopEmbeddingClient.
func NewNoopClient() *NoopEmbeddingClient {
	return &NoopEmbeddingClient{}
}

// Encode always returns (nil, nil).
func (NoopEmbeddingClient) Encode(_ []string) ([][]float32, error) {
	return nil, nil
}

// ---- Helpers ----

// CosineSimilarity computes the cosine similarity between two vectors.
// Returns 0 if either vector is zero-length or the vectors differ in length.
func CosineSimilarity(a, b []float32) float64 {
	if len(a) != len(b) || len(a) == 0 {
		return 0
	}

	var dot, normA, normB float64
	for i := range a {
		dot += float64(a[i]) * float64(b[i])
		normA += float64(a[i]) * float64(a[i])
		normB += float64(b[i]) * float64(b[i])
	}

	denom := math.Sqrt(normA) * math.Sqrt(normB)
	if denom == 0 {
		return 0
	}
	return dot / denom
}
