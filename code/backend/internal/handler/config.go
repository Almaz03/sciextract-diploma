package handler

import (
	"encoding/json"
	"log/slog"
	"net/http"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// ConfigDefaultsHandler returns an http.HandlerFunc for GET /api/config/defaults.
func ConfigDefaultsHandler(cfg config.Config) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		resp := model.ConfigDefaultsResponse{
			ServerURL:       cfg.ServerURL,
			Temperature:     cfg.Temperature,
			PromptStrategy:  cfg.PromptStrategy,
			UseVerification: cfg.UseVerification,
			Strategies: []model.StrategyInfo{
				{Value: "focused", Label: "Focused", Description: "Одна главная проблема"},
				{Value: "balanced", Label: "Balanced", Description: "Главная + до 2 подпроблем"},
				{Value: "exhaustive", Label: "Exhaustive", Description: "Все проблемы"},
				{Value: "markers", Label: "Markers", Description: "Поиск по GAP-маркерам"},
			},
		}

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(resp); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}
