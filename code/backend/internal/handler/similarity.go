package handler

import (
	"encoding/json"
	"log/slog"
	"math"
	"net/http"
	"strings"

	"github.com/almaz03/sciextract-go/internal/model"
)

// SimilarityHandler returns an http.HandlerFunc for POST /api/similarity.
func SimilarityHandler(emb EmbeddingClient) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		var req model.SimilarityRequest
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			writeError(w, http.StatusBadRequest, "Invalid JSON body: "+err.Error())
			return
		}

		if len(strings.TrimSpace(req.Text)) == 0 || len(req.Problems) == 0 {
			writeError(w, http.StatusBadRequest, "Both text and problems are required.")
			return
		}

		// Encode text
		textEmbs, err := emb.Encode([]string{req.Text})
		if err != nil {
			writeError(w, http.StatusInternalServerError, "Embedding error: "+err.Error())
			return
		}
		if len(textEmbs) == 0 {
			writeError(w, http.StatusInternalServerError, "Empty text embedding.")
			return
		}

		// Encode problems
		probEmbs, err := emb.Encode(req.Problems)
		if err != nil {
			writeError(w, http.StatusInternalServerError, "Embedding error: "+err.Error())
			return
		}

		textVec := textEmbs[0]
		var totalSim float64
		perProblem := make([]model.ProblemSimilarity, len(req.Problems))

		for i, pVec := range probEmbs {
			sim := cosineSimilarity(textVec, pVec)
			perProblem[i] = model.ProblemSimilarity{
				Problem:    req.Problems[i],
				Similarity: roundTo(sim, 4),
			}
			totalSim += sim
		}

		overall := totalSim / float64(len(req.Problems))

		resp := model.SimilarityResponse{
			OverallSimilarity: roundTo(overall, 4),
			PerProblem:        perProblem,
		}

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(resp); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}

func cosineSimilarity(a, b []float64) float64 {
	if len(a) != len(b) || len(a) == 0 {
		return 0
	}
	var dot, normA, normB float64
	for i := range a {
		dot += a[i] * b[i]
		normA += a[i] * a[i]
		normB += b[i] * b[i]
	}
	denom := math.Sqrt(normA) * math.Sqrt(normB)
	if denom == 0 {
		return 0
	}
	return dot / denom
}

func roundTo(val float64, places int) float64 {
	pow := math.Pow(10, float64(places))
	return math.Round(val*pow) / pow
}
