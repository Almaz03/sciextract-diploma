// Package config provides pipeline configuration loaded from environment variables.
package config

import (
	"os"
	"strconv"
	"strings"
)

// Config holds all tuneable parameters for the extraction pipeline.
type Config struct {
	// Server
	Port    string `json:"port"`
	APIOnly bool   `json:"api_only"`

	// LLM server
	ServerURL string `json:"server_url"`
	ModelName string `json:"model_name"`

	// Generation parameters
	Temperature float64 `json:"temperature"`
	MaxTokens   int     `json:"max_tokens"`
	TopP        float64 `json:"top_p"`

	// Chunking (approximate tokens; 1 token ≈ 4 chars)
	ChunkSize    int `json:"chunk_size"`
	ChunkOverlap int `json:"chunk_overlap"`

	// Postprocessing
	DedupThreshold float64 `json:"dedup_threshold"`
	EmbeddingModel string  `json:"embedding_model"`

	// Verification pass
	UseVerification bool `json:"use_verification"`

	// Prompt strategy: "focused", "balanced", "exhaustive", "markers"
	PromptStrategy string `json:"prompt_strategy"`

	// If true, send entire document as one chunk
	NoChunking bool `json:"no_chunking"`

	// Section filtering
	SectionsOnly   bool     `json:"sections_only"`
	TargetSections []string `json:"target_sections"`

	// Whether the model supports system role in chat
	SupportsSystemRole bool `json:"supports_system_role"`

	// Section priorities (higher = more important)
	SectionPriorities map[string]int `json:"section_priorities"`

	// Logging
	LogLevel string `json:"log_level"`
}

// Load returns a Config populated from environment variables with sensible defaults.
func Load() Config {
	cfg := Config{
		Port:            envStr("PORT", "8000"),
		APIOnly:         envBool("API_ONLY", false),
		ServerURL:       envStr("LLM_SERVER_URL", "http://localhost:8080"),
		ModelName:       envStr("MODEL_NAME", "gemma-3-12b"),
		Temperature:     envFloat("TEMPERATURE", 0.1),
		MaxTokens:       envInt("MAX_TOKENS", 4096),
		TopP:            envFloat("TOP_P", 0.95),
		ChunkSize:       envInt("CHUNK_SIZE", 28000),
		ChunkOverlap:    envInt("CHUNK_OVERLAP", 512),
		DedupThreshold:  envFloat("DEDUP_THRESHOLD", 0.85),
		EmbeddingModel:  envStr("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
		UseVerification: envBool("USE_VERIFICATION", true),
		PromptStrategy:  envStr("PROMPT_STRATEGY", "focused"),
		NoChunking:      envBool("NO_CHUNKING", false),
		SectionsOnly:    envBool("SECTIONS_ONLY", false),
		TargetSections:  strings.Split(envStr("TARGET_SECTIONS", "abstract,introduction,conclusion"), ","),
		SupportsSystemRole: envBool("SUPPORTS_SYSTEM_ROLE", false),
		LogLevel:        envStr("LOG_LEVEL", "info"),
		SectionPriorities: map[string]int{
			"abstract":     4,
			"introduction": 3,
			"conclusion":   2,
			"related work": 1,
			"discussion":   1,
		},
	}
	return cfg
}

// DefaultConfig returns a Config with production defaults (for tests).
func DefaultConfig() Config {
	return Load()
}

func envStr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func envInt(key string, fallback int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return fallback
}

func envFloat(key string, fallback float64) float64 {
	if v := os.Getenv(key); v != "" {
		if f, err := strconv.ParseFloat(v, 64); err == nil {
			return f
		}
	}
	return fallback
}

func envBool(key string, fallback bool) bool {
	if v := os.Getenv(key); v != "" {
		return v == "1" || v == "true" || v == "yes"
	}
	return fallback
}
