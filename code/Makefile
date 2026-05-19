.PHONY: install build dev dev-frontend dev-all start stop llm test lint clean \
       download-papers download-models benchmark benchmark-test benchmark-analyze \
       benchmark-ru expert expert-test report docx pptx \
       go-build go-dev go-test go-lint go-docker \
       docker-build docker-up docker-api docker-down

MODEL ?= models/gemma-3-12b-it-Q4_K_M.gguf
LLM_PORT ?= 8080
LLM_CTX ?= 65536

# =====================================================================
# Go Backend (основной)
# =====================================================================

go-build:
	cd backend && go build -o bin/sciextract ./cmd/server

go-dev:
	cd backend && make dev

go-test:
	cd backend && go test ./... -v -race -count=1

go-test-cover:
	cd backend && go test ./... -coverprofile=coverage.out -race
	cd backend && go tool cover -html=coverage.out -o coverage.html

go-lint:
	cd backend && golangci-lint run ./...

go-docker:
	cd backend && docker build -t ghcr.io/almaz03/sciextract-go:latest .

# =====================================================================
# Frontend
# =====================================================================

install:
	cd frontend && npm install

build:
	cd frontend && npm run build

dev-frontend:
	cd frontend && npm run dev

# =====================================================================
# LLM Server
# =====================================================================

llm:
	llama-server -m $(MODEL) -c $(LLM_CTX) --port $(LLM_PORT) -ngl 99

# =====================================================================
# Полный запуск (Go backend + frontend + LLM)
# =====================================================================

dev: go-dev

dev-all:
	@echo "Запуск всех сервисов (3 терминала):"
	@echo "  1) make llm          — LLM-сервер (порт 8080)"
	@echo "  2) make dev          — Go Backend API (порт 8000)"
	@echo "  3) make dev-frontend — Frontend UI (порт 5173)"

start:
	@echo "Запуск llm + Go backend + frontend..."
	llama-server -m $(MODEL) -c $(LLM_CTX) --port $(LLM_PORT) -ngl 99 &
	sleep 5
	cd backend && go run ./cmd/server &
	cd frontend && npm run dev

stop:
	pkill -f "llama-server" || true
	pkill -f "sciextract" || true
	@echo "Остановлено"

test: go-test

# =====================================================================
# Python (deprecated — только для бенчмарков и скриптов)
# =====================================================================

py-dev:
	API_ONLY=1 uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload

py-test:
	pytest tests/ -v

## --- Benchmark (Python scripts) ---

LIMIT ?= 0

benchmark:
	python3 scripts/benchmark.py --limit $(LIMIT)

benchmark-test:
	python3 scripts/benchmark.py --limit 10

benchmark-analyze:
	python3 scripts/analyze_results.py

benchmark-ru:
	python3 scripts/benchmark.py --papers-dir data/papers_ru

## --- Expert Evaluation ---

expert:
	python3 scripts/expert_evaluation.py

expert-test:
	python3 scripts/expert_evaluation.py --limit 3

## --- Reports & Docs ---

report:
	python3 scripts/generate_report.py

docx:
	python3 scripts/generate_docx.py

pptx:
	python3 scripts/generate_pptx.py

## --- Docker ---

docker-build: go-docker
	cd frontend && docker build -t ghcr.io/almaz03/sciextract-frontend:latest .

up:
	docker compose up --build -d
	@echo "Go Backend:   http://localhost:8000/docs"
	@echo "Frontend UI:  http://localhost:3000"
	@echo "LLM-server:   http://localhost:8080"

down:
	docker compose down

up-api:
	docker compose up --build -d backend llama-server
	@echo "Go Backend:   http://localhost:8000/docs"

## --- Downloads ---

download-models:
	huggingface-cli download bartowski/Qwen2.5-7B-Instruct-GGUF \
	  Qwen2.5-7B-Instruct-IQ2_M.gguf --local-dir models/

download-papers:
	python3 scripts/download_papers.py --count 100

## --- Clean ---

clean:
	rm -rf frontend/dist backend/bin/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	docker compose down -v --rmi local --remove-orphans 2>/dev/null || true
	docker system prune -f 2>/dev/null || true
	@echo "Cleaned: build artifacts, containers, volumes, images"
