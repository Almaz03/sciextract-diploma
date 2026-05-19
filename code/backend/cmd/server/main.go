package main

import (
	"context"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/handler"
	"github.com/almaz03/sciextract-go/internal/llmclient"
	"github.com/almaz03/sciextract-go/internal/pdfparser"
	"github.com/almaz03/sciextract-go/internal/pipeline"
)

func main() {
	// Load config from .env / environment variables
	cfg := config.Load()

	// Setup logger
	logLevel := slog.LevelInfo
	switch cfg.LogLevel {
	case "debug":
		logLevel = slog.LevelDebug
	case "warn":
		logLevel = slog.LevelWarn
	case "error":
		logLevel = slog.LevelError
	}
	slog.SetDefault(slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: logLevel})))

	slog.Info("starting server",
		"port", cfg.Port,
		"llm_url", cfg.ServerURL,
		"api_only", cfg.APIOnly,
		"log_level", cfg.LogLevel,
	)

	deps := &handler.Deps{
		Config:   cfg,
		LLM:      llmclient.New(),
		Embedder: llmclient.NewEmbedder(),
		Pipeline: pipeline.New(),
		PDF:      pdfparser.New(),
	}

	router := handler.NewRouter(deps)

	// Serve static frontend if not API_ONLY
	if !cfg.APIOnly {
		staticDir := "frontend/dist"
		if info, err := os.Stat(staticDir); err == nil && info.IsDir() {
			router.Handle("/*", http.FileServer(http.Dir(staticDir)))
			slog.Info("serving static frontend", "dir", staticDir)
		}
	}

	srv := &http.Server{
		Addr:         ":" + cfg.Port,
		Handler:      router,
		ReadTimeout:  30 * time.Second,
		WriteTimeout: 300 * time.Second,
		IdleTimeout:  120 * time.Second,
	}

	// Graceful shutdown
	done := make(chan os.Signal, 1)
	signal.Notify(done, syscall.SIGINT, syscall.SIGTERM)

	go func() {
		slog.Info("listening", "addr", srv.Addr)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			slog.Error("server error", "err", err)
			os.Exit(1)
		}
	}()

	<-done
	slog.Info("shutting down...")

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	if err := srv.Shutdown(ctx); err != nil {
		slog.Error("shutdown error", "err", err)
	}
	slog.Info("server stopped")
}
