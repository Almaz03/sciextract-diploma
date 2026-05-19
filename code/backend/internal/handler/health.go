package handler

import (
	"encoding/json"
	"log/slog"
	"net/http"

	"github.com/almaz03/sciextract-go/internal/model"
)

// HealthHandler returns an http.HandlerFunc for GET /api/health.
func HealthHandler(llm LLMClient, defaultURL string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		serverURL := r.URL.Query().Get("server_url")
		if serverURL == "" || serverURL == "http://localhost:8080" {
			serverURL = defaultURL
		}

		status, modelName := llm.CheckHealth(serverURL)

		resp := model.HealthResponse{
			Status:    "ok",
			LLMServer: status,
			ModelName: modelName,
		}

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(resp); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}
