package pipeline

import (
	"context"
	"time"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/embedding"
	"github.com/almaz03/sciextract-go/internal/extractor"
)

// Runner wraps the pipeline for use as a handler.PipelineRunner.
type Runner struct {
	llm extractor.LLMClient
	emb embedding.EmbeddingClient
}

// New creates a new pipeline runner with default HTTP clients.
func New() *Runner {
	return &Runner{
		llm: extractor.NewHTTPLLMClient(nil),
		emb: embedding.NewNoopClient(),
	}
}

// ProcessPaper implements handler.PipelineRunner.
func (r *Runner) ProcessPaper(pdfPath string, cfg config.Config) (map[string]any, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
	defer cancel()
	return ProcessPaper(ctx, pdfPath, &cfg, r.llm, r.emb)
}
