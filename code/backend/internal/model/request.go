package model

// HealthResponse is returned by GET /api/health.
type HealthResponse struct {
	Status    string  `json:"status"`
	LLMServer string  `json:"llm_server"`
	ModelName *string `json:"model_name"`
}

// LLMProgressResponse is returned by GET /api/llm-progress.
type LLMProgressResponse struct {
	Active          bool     `json:"active"`
	Phase           *string  `json:"phase,omitempty"`
	Progress        *float64 `json:"progress,omitempty"`
	TokensGenerated *int     `json:"tokens_generated,omitempty"`
	TokensRemaining *int     `json:"tokens_remaining,omitempty"`
	MaxTokens       *int     `json:"max_tokens,omitempty"`
}

// ParsePDFResponse is returned by POST /api/parse-pdf.
type ParsePDFResponse struct {
	Text    string   `json:"text"`
	Title   *string  `json:"title"`
	Authors []string `json:"authors"`
}

// SimilarityRequest is the body for POST /api/similarity.
type SimilarityRequest struct {
	Text     string   `json:"text"`
	Problems []string `json:"problems"`
}

// ProblemSimilarity holds per-problem similarity score.
type ProblemSimilarity struct {
	Problem    string  `json:"problem"`
	Similarity float64 `json:"similarity"`
}

// SimilarityResponse is returned by POST /api/similarity.
type SimilarityResponse struct {
	OverallSimilarity float64             `json:"overall_similarity"`
	PerProblem        []ProblemSimilarity `json:"per_problem"`
}

// ChatMessage is a single message in a chat conversation.
type ChatMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

// ChatRequest is the body for POST /api/chat.
type ChatRequest struct {
	Messages    []ChatMessage `json:"messages"`
	Context     string        `json:"context"`
	ServerURL   string        `json:"server_url"`
	Temperature float64       `json:"temperature"`
}

// ChatResponse is returned by POST /api/chat.
type ChatResponse struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

// StrategyInfo describes an available prompt strategy.
type StrategyInfo struct {
	Value       string `json:"value"`
	Label       string `json:"label"`
	Description string `json:"description"`
}

// ConfigDefaultsResponse is returned by GET /api/config/defaults.
type ConfigDefaultsResponse struct {
	ServerURL       string         `json:"server_url"`
	Temperature     float64        `json:"temperature"`
	PromptStrategy  string         `json:"prompt_strategy"`
	UseVerification bool           `json:"use_verification"`
	Strategies      []StrategyInfo `json:"strategies"`
}

// ErrorResponse is a standard JSON error envelope.
type ErrorResponse struct {
	Detail string `json:"detail"`
}
