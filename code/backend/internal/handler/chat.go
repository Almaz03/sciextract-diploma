package handler

import (
	"encoding/json"
	"log/slog"
	"net/http"

	"github.com/almaz03/sciextract-go/internal/model"
)

const chatPreamble = "You are a helpful scientific assistant. " +
	"Answer questions accurately and concisely. " +
	"Use the language of the user's question."

// ChatHandler returns an http.HandlerFunc for POST /api/chat.
func ChatHandler(llm LLMClient, defaultURL string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		var req model.ChatRequest
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			writeError(w, http.StatusBadRequest, "Invalid JSON body: "+err.Error())
			return
		}

		// Use config default (handles Docker DNS)
		if req.ServerURL == "" || req.ServerURL == "http://localhost:8080" {
			req.ServerURL = defaultURL
		}
		if req.Temperature == 0 {
			req.Temperature = 0.3
		}

		// Build preamble
		preamble := chatPreamble
		if req.Context != "" {
			ctx := req.Context
			if len(ctx) > 12000 {
				ctx = ctx[:12000]
			}
			preamble += "\n\nContext:\n" + ctx
		}

		// Inject preamble into first user message
		messages := make([]map[string]string, 0, len(req.Messages))
		preambleInjected := false
		for _, m := range req.Messages {
			if !preambleInjected && m.Role == "user" {
				messages = append(messages, map[string]string{
					"role":    "user",
					"content": preamble + "\n\n" + m.Content,
				})
				preambleInjected = true
			} else {
				messages = append(messages, map[string]string{
					"role":    m.Role,
					"content": m.Content,
				})
			}
		}

		// Ensure first message is user with preamble
		if len(messages) == 0 || messages[0]["role"] != "user" {
			messages = append([]map[string]string{
				{"role": "user", "content": preamble},
			}, messages...)
		}

		payload := map[string]any{
			"model":       "default",
			"messages":    messages,
			"temperature": req.Temperature,
			"max_tokens":  1024,
		}

		data, err := llm.ChatCompletion(req.ServerURL, payload)
		if err != nil {
			if isConnectionError(err) {
				writeError(w, http.StatusBadGateway, "LLM сервер недоступен.")
				return
			}
			writeError(w, http.StatusBadGateway, "LLM error: "+err.Error())
			return
		}

		// Extract content from response
		choices, ok := data["choices"].([]any)
		if !ok || len(choices) == 0 {
			writeError(w, http.StatusBadGateway, "Invalid LLM response: no choices.")
			return
		}

		choice, ok := choices[0].(map[string]any)
		if !ok {
			writeError(w, http.StatusBadGateway, "Invalid LLM response: bad choice format.")
			return
		}

		msg, ok := choice["message"].(map[string]any)
		if !ok {
			writeError(w, http.StatusBadGateway, "Invalid LLM response: no message.")
			return
		}

		content, _ := msg["content"].(string)

		resp := model.ChatResponse{
			Role:    "assistant",
			Content: content,
		}

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(resp); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}
