package handler

import (
	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/go-chi/chi/v5"
)

// LLMClient is an interface for communicating with an LLM server.
type LLMClient interface {
	// CheckHealth checks the LLM server health and returns (status, modelName).
	CheckHealth(serverURL string) (string, *string)
	// FetchSlots returns the raw /slots response from the LLM server.
	FetchSlots(serverURL string) ([]map[string]any, error)
	// ChatCompletion sends a chat completion request and returns the response body.
	ChatCompletion(serverURL string, payload map[string]any) (map[string]any, error)
}

// EmbeddingClient is an interface for computing text embeddings.
type EmbeddingClient interface {
	// Encode returns normalized embedding vectors for the given texts.
	Encode(texts []string) ([][]float64, error)
}

// PipelineRunner runs the extraction pipeline on a PDF file.
type PipelineRunner interface {
	// ProcessPaper runs extraction on the given PDF path with config.
	ProcessPaper(pdfPath string, cfg config.Config) (map[string]any, error)
}

// PDFParser parses PDF files into text.
type PDFParser interface {
	// Parse extracts text, title, and authors from a PDF file.
	Parse(pdfPath string) (text string, title *string, authors []string, err error)
}

// Deps bundles all handler dependencies.
type Deps struct {
	Config   config.Config
	LLM      LLMClient
	Embedder EmbeddingClient
	Pipeline PipelineRunner
	PDF      PDFParser
}

// NewRouter creates a chi.Router with all API routes registered.
func NewRouter(deps *Deps) chi.Router {
	r := chi.NewRouter()

	r.Use(Recovery)
	r.Use(Logger)
	r.Use(CORS)

	// Swagger UI and OpenAPI spec
	r.Get("/docs", SwaggerUIHandler())
	r.Get("/openapi.json", OpenAPISpecHandler())

	r.Route("/api", func(r chi.Router) {
		r.Get("/health", HealthHandler(deps.LLM, deps.Config.ServerURL))
		r.Get("/llm-progress", ProgressHandler(deps.LLM, deps.Config.ServerURL))
		r.Get("/config/defaults", ConfigDefaultsHandler(deps.Config))
		r.Post("/extract", ExtractHandler(deps.Pipeline, deps.Config))
		r.Post("/parse-pdf", ParsePDFHandler(deps.PDF))
		r.Post("/similarity", SimilarityHandler(deps.Embedder))
		r.Post("/chat", ChatHandler(deps.LLM, deps.Config.ServerURL))
	})

	return r
}
