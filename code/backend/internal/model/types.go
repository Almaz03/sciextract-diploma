package model

// Section represents a parsed section of a document.
type Section struct {
	Name      string `json:"name"`
	Text      string `json:"text"`
	PageStart int    `json:"page_start"`
	PageEnd   int    `json:"page_end"`
}

// ParsedDocument represents a fully parsed PDF document.
type ParsedDocument struct {
	Title    string    `json:"title"`
	Authors  []string  `json:"authors"`
	FullText string    `json:"full_text"`
	Sections []Section `json:"sections"`
	NumPages int       `json:"num_pages"`
	Filename string    `json:"filename"`
}

// Chunk represents a text chunk for LLM processing.
type Chunk struct {
	Text      string `json:"text"`
	Section   string `json:"section"`
	Index     int    `json:"index"`
	Total     int    `json:"total"`
	PageStart int    `json:"page_start"`
	PageEnd   int    `json:"page_end"`
}

// Problem represents a single extracted scientific problem.
type Problem struct {
	ID         int     `json:"id"`
	Problem    string  `json:"problem"`
	Evidence   string  `json:"evidence"`
	Section    string  `json:"section"`
	PageStart  int     `json:"page_start,omitempty"`
	PageEnd    int     `json:"page_end,omitempty"`
	Type       string  `json:"type"`
	Marker     string  `json:"marker"`
	Confidence float64 `json:"confidence"`
}

// ExtractionResult is the top-level output of the extraction pipeline.
type ExtractionResult struct {
	Source   string         `json:"source"`
	Problems []Problem      `json:"problems"`
	Metadata map[string]any `json:"metadata"`
	Metrics  map[string]any `json:"metrics"`
}
