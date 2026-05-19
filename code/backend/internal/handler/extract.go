package handler

import (
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// maxConcurrentExtractions limits parallel pipeline runs.
const maxConcurrentExtractions = 4

var extractSem = make(chan struct{}, maxConcurrentExtractions)

// ExtractHandler returns an http.HandlerFunc for POST /api/extract.
func ExtractHandler(pipeline PipelineRunner, defaultCfg config.Config) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		// Parse multipart form (32 MB max)
		if err := r.ParseMultipartForm(32 << 20); err != nil {
			writeError(w, http.StatusBadRequest, "Failed to parse multipart form: "+err.Error())
			return
		}

		file, header, err := r.FormFile("file")
		if err != nil {
			writeError(w, http.StatusBadRequest, "File is required.")
			return
		}
		defer func() { _ = file.Close() }()

		if !strings.HasSuffix(strings.ToLower(header.Filename), ".pdf") {
			writeError(w, http.StatusBadRequest, "Only PDF files are accepted.")
			return
		}

		// Save to temp file
		tmpFile, err := os.CreateTemp("", "sciextract-*.pdf")
		if err != nil {
			writeError(w, http.StatusInternalServerError, "Failed to create temp file.")
			return
		}
		tmpPath := tmpFile.Name()
		defer func() { _ = os.Remove(tmpPath) }()

		if _, err := io.Copy(tmpFile, file); err != nil {
			_ = tmpFile.Close()
			writeError(w, http.StatusInternalServerError, "Failed to save uploaded file.")
			return
		}
		_ = tmpFile.Close()

		// Build config from form values (keep default LLM URL in Docker)
		cfg := defaultCfg
		if v := r.FormValue("server_url"); v != "" && v != "http://localhost:8080" {
			cfg.ServerURL = v
		}
		if v := r.FormValue("temperature"); v != "" {
			if t, err := strconv.ParseFloat(v, 64); err == nil {
				cfg.Temperature = t
			}
		}
		if v := r.FormValue("prompt_strategy"); v != "" {
			cfg.PromptStrategy = v
		}
		if v := r.FormValue("use_verification"); v != "" {
			cfg.UseVerification = parseBool(v)
		}
		if v := r.FormValue("sections_only"); v != "" {
			cfg.SectionsOnly = parseBool(v)
		}

		// Use semaphore for concurrency control
		extractSem <- struct{}{}

		var (
			result map[string]any
			pipeErr error
			wg      sync.WaitGroup
		)

		wg.Add(1)
		go func() {
			defer wg.Done()
			defer func() { <-extractSem }()
			result, pipeErr = pipeline.ProcessPaper(tmpPath, cfg)
		}()

		wg.Wait()

		if pipeErr != nil {
			errMsg := pipeErr.Error()
			slog.Error("extraction failed", "error", errMsg, "file", filepath.Base(header.Filename))

			if isConnectionError(pipeErr) {
				writeError(w, http.StatusBadGateway, errMsg)
				return
			}
			if isPDFError(pipeErr) {
				writeError(w, http.StatusBadRequest, errMsg)
				return
			}
			writeError(w, http.StatusInternalServerError, errMsg)
			return
		}

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(result); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}

func writeError(w http.ResponseWriter, code int, detail string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	if err := json.NewEncoder(w).Encode(model.ErrorResponse{Detail: detail}); err != nil {
		slog.Error("write error response", "error", err)
	}
}

func parseBool(s string) bool {
	s = strings.ToLower(strings.TrimSpace(s))
	return s == "true" || s == "1" || s == "yes" || s == "on"
}

func isConnectionError(err error) bool {
	msg := strings.ToLower(err.Error())
	return strings.Contains(msg, "connection") || strings.Contains(msg, "unreachable") ||
		strings.Contains(msg, "refused") || strings.Contains(msg, "timeout")
}

func isPDFError(err error) bool {
	msg := strings.ToLower(err.Error())
	return strings.Contains(msg, "pdf") || strings.Contains(msg, "parse")
}
