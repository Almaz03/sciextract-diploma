// Package pdfparser extracts text and sections from PDF files.
//
// It uses pdftotext (from poppler-utils) for text extraction, then applies
// regex-based section detection to split the text into logical parts.
package pdfparser

import (
	"fmt"
	"os/exec"
	"strings"

	"github.com/almaz03/sciextract-go/internal/model"
)

// PDFParseError represents a failure during PDF parsing.
type PDFParseError struct {
	Path string
	Err  error
}

func (e *PDFParseError) Error() string {
	return fmt.Sprintf("pdf parse error (%s): %v", e.Path, e.Err)
}

func (e *PDFParseError) Unwrap() error { return e.Err }

// ParsePDF extracts text from a PDF file and splits it into sections.
//
// Strategy:
//  1. Run `pdftotext -layout filepath -` to preserve layout.
//  2. Fallback: `pdftotext filepath -` without -layout.
//  3. Split text into sections via regex pattern matching.
func ParsePDF(filepath string) (*model.ParsedDocument, error) {
	// Try with -layout first (better column handling).
	rawText, err := runPdftotext(filepath, true)
	text := rawText
	if err != nil || strings.TrimSpace(text) == "" {
		// Fallback without -layout.
		rawText, err = runPdftotext(filepath, false)
		text = rawText
		if err != nil {
			return nil, &PDFParseError{Path: filepath, Err: fmt.Errorf("pdftotext failed: %w", err)}
		}
	}

	rawPages := splitRawPages(rawText)
	pages := make([]string, 0, len(rawPages))
	for _, page := range rawPages {
		if cleaned := cleanText(page); cleaned != "" {
			pages = append(pages, cleaned)
		}
	}
	if len(pages) == 0 {
		pages = []string{text}
	}

	text = cleanText(text)
	if strings.TrimSpace(text) == "" {
		return nil, &PDFParseError{
			Path: filepath,
			Err:  fmt.Errorf("no text extracted (possibly scanned image)"),
		}
	}

	title, authors := extractMetadata(text)
	sections := splitIntoSectionsWithPages(pages)

	// If no sections were detected, wrap the full text as a single section.
	if len(sections) == 0 {
		sections = []model.Section{
			{Name: "full_text", Text: text, PageStart: 1, PageEnd: len(pages)},
		}
	}

	return &model.ParsedDocument{
		Title:    title,
		Authors:  authors,
		FullText: text,
		Sections: sections,
		NumPages: len(pages),
		Filename: filepath,
	}, nil
}

func splitRawPages(text string) []string {
	pages := strings.Split(text, "\f")
	if len(pages) == 0 {
		return []string{text}
	}
	out := make([]string, 0, len(pages))
	for _, page := range pages {
		if strings.TrimSpace(page) != "" {
			out = append(out, page)
		}
	}
	if len(out) == 0 {
		return []string{text}
	}
	return out
}

// runPdftotext shells out to pdftotext and returns extracted text.
func runPdftotext(filepath string, layout bool) (string, error) {
	args := []string{}
	if layout {
		args = append(args, "-layout")
	}
	args = append(args, filepath, "-")

	cmd := exec.Command("pdftotext", args...)
	out, err := cmd.Output()
	if err != nil {
		return "", err
	}
	return string(out), nil
}

// extractMetadata extracts title and authors from the first lines of text.
// This is a heuristic: the first non-empty line is treated as the title,
// and the second non-empty line (if short enough) as the author line.
func extractMetadata(text string) (title string, authors []string) {
	lines := strings.Split(text, "\n")

	var nonEmpty []string
	for _, l := range lines {
		trimmed := strings.TrimSpace(l)
		if trimmed != "" {
			nonEmpty = append(nonEmpty, trimmed)
			if len(nonEmpty) >= 5 {
				break
			}
		}
	}

	if len(nonEmpty) > 0 {
		title = nonEmpty[0]
	}

	// Heuristic: if line 2 is short and contains commas, treat as authors.
	if len(nonEmpty) > 1 {
		candidate := nonEmpty[1]
		runeLen := len([]rune(candidate))
		if runeLen < 200 && strings.Contains(candidate, ",") {
			for _, a := range strings.Split(candidate, ",") {
				a = strings.TrimSpace(a)
				if a != "" {
					authors = append(authors, a)
				}
			}
		}
	}

	if authors == nil {
		authors = []string{}
	}

	return title, authors
}

// Adapter wraps ParsePDF to satisfy the handler.PDFParser interface.
type Adapter struct{}

// New creates a new PDF parser adapter.
func New() *Adapter {
	return &Adapter{}
}

// Parse implements handler.PDFParser.
func (a *Adapter) Parse(pdfPath string) (text string, title *string, authors []string, err error) {
	doc, err := ParsePDF(pdfPath)
	if err != nil {
		return "", nil, nil, err
	}
	var titlePtr *string
	if doc.Title != "" {
		titlePtr = &doc.Title
	}
	return doc.FullText, titlePtr, doc.Authors, nil
}
