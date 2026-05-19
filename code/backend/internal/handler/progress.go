package handler

import (
	"encoding/json"
	"log/slog"
	"math"
	"net/http"

	"github.com/almaz03/sciextract-go/internal/model"
)

// Track previous decoded count to detect verification pass (reset)
var prevDecoded int
var passNumber int = 1

// ProgressHandler returns an http.HandlerFunc for GET /api/llm-progress.
func ProgressHandler(llm LLMClient, defaultURL string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		serverURL := r.URL.Query().Get("server_url")
		if serverURL == "" || serverURL == "http://localhost:8080" {
			serverURL = defaultURL
		}

		resp := parseLLMProgress(llm, serverURL)

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(resp); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}

func parseLLMProgress(llm LLMClient, serverURL string) model.LLMProgressResponse {
	slots, err := llm.FetchSlots(serverURL)
	if err != nil {
		slog.Debug("[llm-progress] fetch slots error", "error", err, "url", serverURL)
		return model.LLMProgressResponse{Active: false}
	}

	// slog.Debug("[llm-progress] slots fetched", "count", len(slots))

	for _, slot := range slots {
		isProcessing, _ := slot["is_processing"].(bool)
		if !isProcessing {
			continue
		}

		slog.Debug("[llm-progress] active slot found", "slot_id", slot["id"])

		nextTok := slot["next_token"]
		nextTokMap := make(map[string]any)

		switch v := nextTok.(type) {
		case map[string]any:
			nextTokMap = v
		case []any:
			if len(v) > 0 {
				if m, ok := v[0].(map[string]any); ok {
					nextTokMap = m
				}
			}
		}

		nDecoded := intFromAny(nextTokMap["n_decoded"])
		if nDecoded == 0 {
			nDecoded = intFromAny(slot["n_decoded"])
		}

		nRemain := intFromAny(nextTokMap["n_remain"])
		if nRemain == 0 {
			nRemain = intFromAny(slot["n_remain"])
		}

		maxTokens := 4096
		if params, ok := slot["params"].(map[string]any); ok {
			if np := intFromAny(params["n_predict"]); np > 0 {
				maxTokens = np
			}
		}

		expectedTokens := 500
		if maxTokens < expectedTokens {
			expectedTokens = maxTokens
		}

		// Detect verification pass: decoded resets to near 0
		if nDecoded < prevDecoded-10 && prevDecoded > 50 {
			passNumber++
			slog.Info("[llm-progress] verification pass detected", "pass", passNumber)
		}
		prevDecoded = nDecoded

		var phase string
		var progress float64

		if nDecoded > 0 {
			if passNumber > 1 {
				phase = "verification"
			} else {
				phase = "generation"
			}
			progress = math.Min(float64(nDecoded)/float64(expectedTokens), 0.95)
		} else {
			phase = "prompt"
			progress = 0.05
		}

		progress = math.Round(progress*1000) / 1000

		resp := model.LLMProgressResponse{
			Active:          true,
			Phase:           &phase,
			Progress:        &progress,
			TokensGenerated: &nDecoded,
			TokensRemaining: &nRemain,
			MaxTokens:       &maxTokens,
		}

		slog.Debug("[llm-progress] response",
			"phase", phase, "pass", passNumber, "progress", progress,
			"decoded", nDecoded, "remain", nRemain)

		return resp
	}

	// Reset tracking when idle
	if prevDecoded > 0 {
		prevDecoded = 0
		passNumber = 1
	}
	return model.LLMProgressResponse{Active: false}
}

func intFromAny(v any) int {
	switch n := v.(type) {
	case float64:
		return int(n)
	case int:
		return n
	case int64:
		return int(n)
	default:
		return 0
	}
}
