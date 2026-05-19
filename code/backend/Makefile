.PHONY: build run dev test test-cover lint docker-build clean

ENV_FILE ?= configs/env.local

build:
	go build -o bin/sciextract ./cmd/server

run: build
	set -a && . $(ENV_FILE) && set +a && ./bin/sciextract

dev:
	set -a && . $(ENV_FILE) && set +a && go run ./cmd/server

test:
	go test ./... -v -race -count=1

test-cover:
	go test ./... -coverprofile=coverage.out -race
	go tool cover -html=coverage.out -o coverage.html

lint:
	golangci-lint run ./...

docker-build:
	docker build -t ghcr.io/almaz03/sciextract-go:latest .

clean:
	rm -rf bin/ coverage.out coverage.html
