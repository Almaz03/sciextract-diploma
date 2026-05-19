package pdfparser

import (
	"strings"
	"testing"
)

// --- detectSection ---

func TestDetectSection_EnglishHeadings(t *testing.T) {
	tests := []struct {
		line     string
		wantName string
		wantOK   bool
	}{
		{"Abstract", "abstract", true},
		{"1. Introduction", "introduction", true},
		{"2 Related Work", "related work", true},
		{"III. Methods", "methods", true},
		{"IV. Experimental Results", "results", true},
		{"Discussion", "discussion", true},
		{"5. Conclusion", "conclusion", true},
		{"References", "references", true},
		{"Appendix", "appendix", true},
		{"Acknowledgments", "acknowledgments", true},
		{"Acknowledgements", "acknowledgments", true},
		{"Problem Statement", "introduction", true},
		{"Future Work", "conclusion", true},
		{"Background", "background", true},
		{"Methodology", "methods", true},
		{"Our Approach", "methods", true},
		{"Evaluation", "results", true},
		{"Summary and Future Work", "conclusion", true},
	}

	for _, tt := range tests {
		name, ok := detectSection(tt.line)
		if ok != tt.wantOK {
			t.Errorf("detectSection(%q): got ok=%v, want %v", tt.line, ok, tt.wantOK)
		}
		if name != tt.wantName {
			t.Errorf("detectSection(%q): got name=%q, want %q", tt.line, name, tt.wantName)
		}
	}
}

func TestDetectSection_RussianHeadings(t *testing.T) {
	tests := []struct {
		line     string
		wantName string
		wantOK   bool
	}{
		{"Аннотация", "abstract", true},
		{"1. Введение", "introduction", true},
		{"Обзор литературы", "related work", true},
		{"Методы", "methods", true},
		{"Методика", "methods", true},
		{"Методология", "methods", true},
		{"Результаты", "results", true},
		{"Обсуждение", "discussion", true},
		{"Заключение", "conclusion", true},
		{"Список литературы", "references", true},
		{"Список использованных источников", "references", true},
		{"Приложение", "appendix", true},
		{"Постановка задачи", "introduction", true},
		{"Формулировка проблемы", "introduction", true},
	}

	for _, tt := range tests {
		name, ok := detectSection(tt.line)
		if ok != tt.wantOK {
			t.Errorf("detectSection(%q): got ok=%v, want %v", tt.line, ok, tt.wantOK)
		}
		if name != tt.wantName {
			t.Errorf("detectSection(%q): got name=%q, want %q", tt.line, name, tt.wantName)
		}
	}
}

func TestDetectSection_NoMatch(t *testing.T) {
	noMatch := []string{
		"This is a regular sentence about methods.",
		"The results show that...",
		"",
		strings.Repeat("a", 200), // too long
	}

	for _, line := range noMatch {
		if _, ok := detectSection(line); ok {
			t.Errorf("detectSection(%q): expected no match, but got one", line)
		}
	}
}

func TestDetectSection_NumberedVariants(t *testing.T) {
	tests := []struct {
		line     string
		wantName string
	}{
		{"1. Abstract", "abstract"},
		{"2. Introduction", "introduction"},
		{"§ 3. Methods", "methods"},
		{"A. Discussion", "discussion"},
		{"IV. Conclusion", "conclusion"},
	}

	for _, tt := range tests {
		name, ok := detectSection(tt.line)
		if !ok {
			t.Errorf("detectSection(%q): expected match", tt.line)
			continue
		}
		if name != tt.wantName {
			t.Errorf("detectSection(%q): got %q, want %q", tt.line, name, tt.wantName)
		}
	}
}

// --- cleanText ---

func TestCleanText_Hyphenation(t *testing.T) {
	input := "algo-\nrithm"
	got := cleanText(input)
	if got != "algorithm" {
		t.Errorf("cleanText hyphenation: got %q, want %q", got, "algorithm")
	}
}

func TestCleanText_CollapseNewlines(t *testing.T) {
	input := "hello\n\n\n\n\nworld"
	got := cleanText(input)
	if got != "hello\n\nworld" {
		t.Errorf("cleanText newlines: got %q, want %q", got, "hello\n\nworld")
	}
}

func TestCleanText_CollapseSpaces(t *testing.T) {
	input := "hello     world"
	got := cleanText(input)
	if got != "hello world" {
		t.Errorf("cleanText spaces: got %q, want %q", got, "hello world")
	}
}

func TestCleanText_Trim(t *testing.T) {
	input := "  \n  hello  \n  "
	got := cleanText(input)
	if got != "hello" {
		t.Errorf("cleanText trim: got %q, want %q", got, "hello")
	}
}

// --- splitIntoSections ---

func TestSplitIntoSections_Basic(t *testing.T) {
	text := `Abstract
This paper presents a novel approach.

Introduction
We introduce the problem.

Methods
We use transformer models.

Conclusion
Our results demonstrate improvement.

References
[1] Smith et al. 2020.`

	sections := splitIntoSections(text)

	// References should be excluded
	for _, s := range sections {
		if s.Name == "references" {
			t.Error("references section should be excluded")
		}
	}

	// Should have abstract, introduction, methods, conclusion
	names := make(map[string]bool)
	for _, s := range sections {
		names[s.Name] = true
	}

	for _, want := range []string{"abstract", "introduction", "methods", "conclusion"} {
		if !names[want] {
			t.Errorf("missing section %q; got %v", want, names)
		}
	}
}

func TestSplitIntoSections_NoHeadings(t *testing.T) {
	text := "Just a plain paragraph with no headings at all."
	sections := splitIntoSections(text)
	if len(sections) != 1 {
		t.Fatalf("expected 1 section, got %d", len(sections))
	}
	if sections[0].Name != "full_text" {
		t.Errorf("expected full_text section, got %q", sections[0].Name)
	}
}

// --- extractMetadata ---

func TestExtractMetadata_TitleAndAuthors(t *testing.T) {
	text := "Deep Learning for NLP\nJohn Smith, Jane Doe, Bob Lee\nSome university"
	title, authors := extractMetadata(text)

	if title != "Deep Learning for NLP" {
		t.Errorf("title: got %q, want %q", title, "Deep Learning for NLP")
	}
	if len(authors) != 3 {
		t.Fatalf("authors: got %d, want 3", len(authors))
	}
	if authors[0] != "John Smith" {
		t.Errorf("author[0]: got %q, want %q", authors[0], "John Smith")
	}
}

func TestExtractMetadata_NoAuthors(t *testing.T) {
	text := "A Title\nNo commas here"
	title, authors := extractMetadata(text)
	if title != "A Title" {
		t.Errorf("title: got %q", title)
	}
	if len(authors) != 0 {
		t.Errorf("authors: expected empty, got %v", authors)
	}
}

func TestExtractMetadata_EmptyText(t *testing.T) {
	title, authors := extractMetadata("")
	if title != "" {
		t.Errorf("title: expected empty, got %q", title)
	}
	if len(authors) != 0 {
		t.Errorf("authors: expected empty, got %v", authors)
	}
}
