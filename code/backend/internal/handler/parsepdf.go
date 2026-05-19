package handler

import (
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"os"
	"strings"

	"github.com/almaz03/sciextract-go/internal/model"
)

// ParsePDFHandler returns an http.HandlerFunc for POST /api/parse-pdf.
func ParsePDFHandler(pdf PDFParser) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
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

		tmpFile, err := os.CreateTemp("", "sciextract-parse-*.pdf")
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

		text, title, authors, err := pdf.Parse(tmpPath)
		if err != nil {
			writeError(w, http.StatusBadRequest, err.Error())
			return
		}

		resp := model.ParsePDFResponse{
			Text:    text,
			Title:   title,
			Authors: authors,
		}

		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(resp); err != nil {
			slog.Error("write response", "error", err)
		}
	}
}
