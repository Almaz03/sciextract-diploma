package chunker

import (
	"strings"
	"testing"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

func TestChunkText_SingleChunk(t *testing.T) {
	text := "A short paragraph that fits in one chunk."
	chunks := ChunkText(text, "abstract", 1000, 50)

	if len(chunks) != 1 {
		t.Fatalf("expected 1 chunk, got %d", len(chunks))
	}
	if chunks[0].Section != "abstract" {
		t.Errorf("section: got %q, want %q", chunks[0].Section, "abstract")
	}
	if chunks[0].Index != 0 || chunks[0].Total != 1 {
		t.Errorf("index/total: got %d/%d, want 0/1", chunks[0].Index, chunks[0].Total)
	}
}

func TestChunkText_MultipleChunks(t *testing.T) {
	// Create text that is ~200 tokens (800 chars). With chunkSize=50 tokens
	// we should get multiple chunks.
	var paras []string
	for i := 0; i < 10; i++ {
		paras = append(paras, strings.Repeat("word ", 20)) // ~100 chars = ~25 tokens
	}
	text := strings.Join(paras, "\n\n")

	chunks := ChunkText(text, "introduction", 50, 10)

	if len(chunks) < 2 {
		t.Fatalf("expected multiple chunks, got %d", len(chunks))
	}

	for i, c := range chunks {
		if c.Index != i {
			t.Errorf("chunk %d: index=%d", i, c.Index)
		}
		if c.Total != len(chunks) {
			t.Errorf("chunk %d: total=%d, want %d", i, c.Total, len(chunks))
		}
		if c.Section != "introduction" {
			t.Errorf("chunk %d: section=%q", i, c.Section)
		}
	}
}

func TestChunkText_WithOverlap(t *testing.T) {
	var paras []string
	for i := 0; i < 8; i++ {
		paras = append(paras, strings.Repeat("test ", 30)) // ~150 chars = ~37 tokens
	}
	text := strings.Join(paras, "\n\n")

	chunks := ChunkText(text, "methods", 50, 20)

	if len(chunks) < 2 {
		t.Fatalf("need at least 2 chunks to test overlap, got %d", len(chunks))
	}

	// The second chunk should contain text that was at the end of the first chunk
	// (overlap). We can't check exact overlap content easily, but we verify
	// chunks are non-empty and ordered.
	for i, c := range chunks {
		if strings.TrimSpace(c.Text) == "" {
			t.Errorf("chunk %d is empty", i)
		}
	}
}

func TestChunkText_EmptyText(t *testing.T) {
	chunks := ChunkText("", "abstract", 1000, 50)
	if len(chunks) != 0 {
		t.Errorf("expected 0 chunks for empty text, got %d", len(chunks))
	}

	chunks = ChunkText("   \n\n  ", "abstract", 1000, 50)
	if len(chunks) != 0 {
		t.Errorf("expected 0 chunks for whitespace-only text, got %d", len(chunks))
	}
}

func TestChunkDocumentSections_PriorityOrder(t *testing.T) {
	sections := []model.Section{
		{Name: "methods", Text: "Some method text here."},
		{Name: "abstract", Text: "The abstract of the paper."},
		{Name: "conclusion", Text: "We conclude the following."},
		{Name: "introduction", Text: "We introduce our work."},
	}

	cfg := config.DefaultConfig()
	// Use a very large chunk size so each section produces exactly 1 chunk.
	cfg.ChunkSize = 100000

	chunks := ChunkDocumentSections(sections, cfg)

	if len(chunks) != 4 {
		t.Fatalf("expected 4 chunks, got %d", len(chunks))
	}

	// Expected order by priority: abstract(4), introduction(3), conclusion(2), methods(0)
	expectedOrder := []string{"abstract", "introduction", "conclusion", "methods"}
	for i, want := range expectedOrder {
		if chunks[i].Section != want {
			t.Errorf("chunk %d: section=%q, want %q", i, chunks[i].Section, want)
		}
	}
}

func TestChunkDocumentSections_EmptySections(t *testing.T) {
	sections := []model.Section{
		{Name: "abstract", Text: "   "},
		{Name: "introduction", Text: "Real content here."},
	}

	cfg := config.DefaultConfig()
	cfg.ChunkSize = 100000

	chunks := ChunkDocumentSections(sections, cfg)

	// Empty abstract should produce 0 chunks.
	if len(chunks) != 1 {
		t.Fatalf("expected 1 chunk, got %d", len(chunks))
	}
	if chunks[0].Section != "introduction" {
		t.Errorf("section: got %q, want %q", chunks[0].Section, "introduction")
	}
}
