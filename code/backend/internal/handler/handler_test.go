package handler_test

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/handler"
	"github.com/almaz03/sciextract-go/internal/model"
)

// --- Mock implementations ---

type mockLLMClient struct {
	healthStatus string
	modelName    *string
	slots        []map[string]any
	slotsErr     error
	chatResp     map[string]any
	chatErr      error
}

func (m *mockLLMClient) CheckHealth(serverURL string) (string, *string) {
	return m.healthStatus, m.modelName
}

func (m *mockLLMClient) FetchSlots(serverURL string) ([]map[string]any, error) {
	return m.slots, m.slotsErr
}

func (m *mockLLMClient) ChatCompletion(serverURL string, payload map[string]any) (map[string]any, error) {
	return m.chatResp, m.chatErr
}

type mockEmbeddingClient struct {
	embeddings [][]float64
	err        error
}

func (m *mockEmbeddingClient) Encode(texts []string) ([][]float64, error) {
	if m.err != nil {
		return nil, m.err
	}
	// Return pre-set embeddings, cycling if needed
	result := make([][]float64, len(texts))
	for i := range texts {
		idx := i % len(m.embeddings)
		result[i] = m.embeddings[idx]
	}
	return result, nil
}

type mockPipeline struct {
	result map[string]any
	err    error
}

func (m *mockPipeline) ProcessPaper(pdfPath string, cfg config.Config) (map[string]any, error) {
	return m.result, m.err
}

type mockPDFParser struct {
	text    string
	title   *string
	authors []string
	err     error
}

func (m *mockPDFParser) Parse(pdfPath string) (string, *string, []string, error) {
	return m.text, m.title, m.authors, m.err
}

// --- Helper ---

func newTestDeps() *handler.Deps {
	modelName := "gemma-3-12b-it"
	return &handler.Deps{
		Config: config.DefaultConfig(),
		LLM: &mockLLMClient{
			healthStatus: "reachable",
			modelName:    &modelName,
		},
		Embedder: &mockEmbeddingClient{
			embeddings: [][]float64{{0.1, 0.2, 0.3}, {0.1, 0.2, 0.3}},
		},
		Pipeline: &mockPipeline{
			result: map[string]any{
				"source":   "test.pdf",
				"problems": []any{},
			},
		},
		PDF: &mockPDFParser{
			text:    "Parsed text content",
			title:   strPtr("Test Paper"),
			authors: []string{"Author A"},
		},
	}
}

func strPtr(s string) *string { return &s }

func newTestServer(deps *handler.Deps) *httptest.Server {
	router := handler.NewRouter(deps)
	return httptest.NewServer(router)
}

// --- Tests ---

func TestHealthEndpoint(t *testing.T) {
	deps := newTestDeps()
	ts := newTestServer(deps)
	defer ts.Close()

	resp, err := http.Get(ts.URL + "/api/health?server_url=http://localhost:8080")
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusOK {
		t.Fatalf("expected 200, got %d", resp.StatusCode)
	}

	var result model.HealthResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		t.Fatalf("decode failed: %v", err)
	}

	if result.Status != "ok" {
		t.Errorf("expected status 'ok', got %q", result.Status)
	}
	if result.LLMServer != "reachable" {
		t.Errorf("expected llm_server 'reachable', got %q", result.LLMServer)
	}
	if result.ModelName == nil || *result.ModelName != "gemma-3-12b-it" {
		t.Errorf("expected model_name 'gemma-3-12b-it', got %v", result.ModelName)
	}
}

func TestHealthUnreachable(t *testing.T) {
	deps := newTestDeps()
	deps.LLM = &mockLLMClient{healthStatus: "unreachable", modelName: nil}
	ts := newTestServer(deps)
	defer ts.Close()

	resp, err := http.Get(ts.URL + "/api/health")
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	var result model.HealthResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if result.LLMServer != "unreachable" {
		t.Errorf("expected 'unreachable', got %q", result.LLMServer)
	}
	if result.ModelName != nil {
		t.Errorf("expected nil model_name, got %v", result.ModelName)
	}
}

func TestConfigDefaults(t *testing.T) {
	deps := newTestDeps()
	ts := newTestServer(deps)
	defer ts.Close()

	resp, err := http.Get(ts.URL + "/api/config/defaults")
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	var result model.ConfigDefaultsResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		t.Fatalf("decode failed: %v", err)
	}

	if len(result.Strategies) != 4 {
		t.Errorf("expected 4 strategies, got %d", len(result.Strategies))
	}
	if result.PromptStrategy != "focused" {
		t.Errorf("expected 'focused', got %q", result.PromptStrategy)
	}
}

func TestChatEndpoint(t *testing.T) {
	deps := newTestDeps()
	deps.LLM = &mockLLMClient{
		healthStatus: "reachable",
		chatResp: map[string]any{
			"choices": []any{
				map[string]any{
					"message": map[string]any{
						"role":    "assistant",
						"content": "Hello, world!",
					},
				},
			},
		},
	}
	ts := newTestServer(deps)
	defer ts.Close()

	body, _ := json.Marshal(model.ChatRequest{
		Messages:    []model.ChatMessage{{Role: "user", Content: "Hi"}},
		ServerURL:   "http://localhost:8080",
		Temperature: 0.3,
	})

	resp, err := http.Post(ts.URL+"/api/chat", "application/json", bytes.NewReader(body))
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusOK {
		b, _ := io.ReadAll(resp.Body)
		t.Fatalf("expected 200, got %d: %s", resp.StatusCode, b)
	}

	var result model.ChatResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if result.Role != "assistant" {
		t.Errorf("expected role 'assistant', got %q", result.Role)
	}
	if result.Content != "Hello, world!" {
		t.Errorf("expected content 'Hello, world!', got %q", result.Content)
	}
}

func TestChatLLMError(t *testing.T) {
	deps := newTestDeps()
	deps.LLM = &mockLLMClient{
		chatErr: fmt.Errorf("connection refused"),
	}
	ts := newTestServer(deps)
	defer ts.Close()

	body, _ := json.Marshal(model.ChatRequest{
		Messages:  []model.ChatMessage{{Role: "user", Content: "Hi"}},
		ServerURL: "http://localhost:8080",
	})

	resp, err := http.Post(ts.URL+"/api/chat", "application/json", bytes.NewReader(body))
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusBadGateway {
		t.Errorf("expected 502, got %d", resp.StatusCode)
	}
}

func TestProgressActive(t *testing.T) {
	deps := newTestDeps()
	deps.LLM = &mockLLMClient{
		slots: []map[string]any{
			{
				"is_processing": true,
				"next_token": map[string]any{
					"n_decoded": float64(100),
					"n_remain":  float64(400),
				},
				"params": map[string]any{
					"n_predict": float64(4096),
				},
			},
		},
	}
	ts := newTestServer(deps)
	defer ts.Close()

	resp, err := http.Get(ts.URL + "/api/llm-progress?server_url=http://localhost:8080")
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	var result model.LLMProgressResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if !result.Active {
		t.Error("expected active=true")
	}
	if result.Phase == nil || *result.Phase != "generation" {
		t.Errorf("expected phase 'generation', got %v", result.Phase)
	}
	if result.Progress == nil || *result.Progress != 0.2 {
		t.Errorf("expected progress 0.2, got %v", result.Progress)
	}
	if result.TokensGenerated == nil || *result.TokensGenerated != 100 {
		t.Errorf("expected tokens_generated 100, got %v", result.TokensGenerated)
	}
}

func TestProgressInactive(t *testing.T) {
	deps := newTestDeps()
	deps.LLM = &mockLLMClient{
		slots:    nil,
		slotsErr: fmt.Errorf("connection refused"),
	}
	ts := newTestServer(deps)
	defer ts.Close()

	resp, err := http.Get(ts.URL + "/api/llm-progress")
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	var result model.LLMProgressResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if result.Active {
		t.Error("expected active=false")
	}
}

func TestProgressNextTokenAsArray(t *testing.T) {
	deps := newTestDeps()
	deps.LLM = &mockLLMClient{
		slots: []map[string]any{
			{
				"is_processing": true,
				"next_token": []any{
					map[string]any{
						"n_decoded": float64(250),
						"n_remain":  float64(200),
					},
				},
				"params": map[string]any{
					"n_predict": float64(4096),
				},
			},
		},
	}
	ts := newTestServer(deps)
	defer ts.Close()

	resp, err := http.Get(ts.URL + "/api/llm-progress")
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	var result model.LLMProgressResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if !result.Active {
		t.Error("expected active=true")
	}
	if result.TokensGenerated == nil || *result.TokensGenerated != 250 {
		t.Errorf("expected 250 tokens, got %v", result.TokensGenerated)
	}
}

func TestExtractWithMockPipeline(t *testing.T) {
	deps := newTestDeps()
	deps.Pipeline = &mockPipeline{
		result: map[string]any{
			"source": "test.pdf",
			"problems": []any{
				map[string]any{
					"id":      1,
					"problem": "Test problem",
				},
			},
		},
	}
	ts := newTestServer(deps)
	defer ts.Close()

	// Create a temp PDF file (minimal content)
	tmpFile, err := os.CreateTemp("", "test-*.pdf")
	if err != nil {
		t.Fatalf("failed to create temp file: %v", err)
	}
	defer func() { _ = os.Remove(tmpFile.Name()) }()
	_, _ = tmpFile.Write([]byte("%PDF-1.4 minimal"))
	_ = tmpFile.Close()

	// Build multipart form
	var buf bytes.Buffer
	writer := multipart.NewWriter(&buf)
	part, err := writer.CreateFormFile("file", "test.pdf")
	if err != nil {
		t.Fatalf("create form file: %v", err)
	}
	f, _ := os.Open(tmpFile.Name())
	_, _ = io.Copy(part, f)
	_ = f.Close()

	_ = writer.WriteField("server_url", "http://localhost:8080")
	_ = writer.WriteField("prompt_strategy", "focused")
	_ = writer.WriteField("temperature", "0.1")
	_ = writer.WriteField("use_verification", "true")
	_ = writer.Close()

	resp, err := http.Post(ts.URL+"/api/extract", writer.FormDataContentType(), &buf)
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusOK {
		b, _ := io.ReadAll(resp.Body)
		t.Fatalf("expected 200, got %d: %s", resp.StatusCode, b)
	}

	var result map[string]any
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if result["source"] != "test.pdf" {
		t.Errorf("expected source 'test.pdf', got %v", result["source"])
	}
}

func TestExtractRejectsNonPDF(t *testing.T) {
	deps := newTestDeps()
	ts := newTestServer(deps)
	defer ts.Close()

	var buf bytes.Buffer
	writer := multipart.NewWriter(&buf)
	part, _ := writer.CreateFormFile("file", "test.txt")
	_, _ = part.Write([]byte("not a pdf"))
	_ = writer.Close()

	resp, err := http.Post(ts.URL+"/api/extract", writer.FormDataContentType(), &buf)
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusBadRequest {
		t.Errorf("expected 400, got %d", resp.StatusCode)
	}
}

func TestExtractPipelineError(t *testing.T) {
	deps := newTestDeps()
	deps.Pipeline = &mockPipeline{
		err: fmt.Errorf("connection refused to LLM server"),
	}
	ts := newTestServer(deps)
	defer ts.Close()

	var buf bytes.Buffer
	writer := multipart.NewWriter(&buf)
	part, _ := writer.CreateFormFile("file", "test.pdf")
	_, _ = part.Write([]byte("%PDF-1.4"))
	_ = writer.Close()

	resp, err := http.Post(ts.URL+"/api/extract", writer.FormDataContentType(), &buf)
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusBadGateway {
		t.Errorf("expected 502, got %d", resp.StatusCode)
	}
}

func TestParsePDF(t *testing.T) {
	deps := newTestDeps()
	ts := newTestServer(deps)
	defer ts.Close()

	var buf bytes.Buffer
	writer := multipart.NewWriter(&buf)
	part, _ := writer.CreateFormFile("file", "paper.pdf")
	_, _ = part.Write([]byte("%PDF-1.4 content"))
	_ = writer.Close()

	resp, err := http.Post(ts.URL+"/api/parse-pdf", writer.FormDataContentType(), &buf)
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusOK {
		b, _ := io.ReadAll(resp.Body)
		t.Fatalf("expected 200, got %d: %s", resp.StatusCode, b)
	}

	var result model.ParsePDFResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if result.Text != "Parsed text content" {
		t.Errorf("expected text 'Parsed text content', got %q", result.Text)
	}
	if result.Title == nil || *result.Title != "Test Paper" {
		t.Errorf("expected title 'Test Paper', got %v", result.Title)
	}
}

func TestSimilarity(t *testing.T) {
	deps := newTestDeps()
	// Both text and problem get the same embedding => cosine similarity = 1.0
	deps.Embedder = &mockEmbeddingClient{
		embeddings: [][]float64{{0.5, 0.5, 0.5}},
	}
	ts := newTestServer(deps)
	defer ts.Close()

	body, _ := json.Marshal(model.SimilarityRequest{
		Text:     "Some research text",
		Problems: []string{"Problem 1", "Problem 2"},
	})

	resp, err := http.Post(ts.URL+"/api/similarity", "application/json", bytes.NewReader(body))
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusOK {
		b, _ := io.ReadAll(resp.Body)
		t.Fatalf("expected 200, got %d: %s", resp.StatusCode, b)
	}

	var result model.SimilarityResponse
	_ = json.NewDecoder(resp.Body).Decode(&result)

	if result.OverallSimilarity != 1.0 {
		t.Errorf("expected overall_similarity 1.0, got %f", result.OverallSimilarity)
	}
	if len(result.PerProblem) != 2 {
		t.Errorf("expected 2 per_problem entries, got %d", len(result.PerProblem))
	}
}

func TestSimilarityEmptyInput(t *testing.T) {
	deps := newTestDeps()
	ts := newTestServer(deps)
	defer ts.Close()

	body, _ := json.Marshal(model.SimilarityRequest{
		Text:     "",
		Problems: []string{},
	})

	resp, err := http.Post(ts.URL+"/api/similarity", "application/json", bytes.NewReader(body))
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode != http.StatusBadRequest {
		t.Errorf("expected 400, got %d", resp.StatusCode)
	}
}

func TestCORSHeaders(t *testing.T) {
	deps := newTestDeps()
	ts := newTestServer(deps)
	defer ts.Close()

	req, _ := http.NewRequest("OPTIONS", ts.URL+"/api/health", nil)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.Header.Get("Access-Control-Allow-Origin") != "*" {
		t.Error("missing CORS Allow-Origin header")
	}
}

// Suppress unused import warnings
var _ = strings.Contains
