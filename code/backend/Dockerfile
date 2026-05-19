FROM golang:1.25-alpine AS builder
WORKDIR /app
COPY . .
RUN CGO_ENABLED=0 go build -mod=vendor -o sciextract ./cmd/server

FROM alpine:3.19
RUN apk add --no-cache poppler-utils curl
WORKDIR /app
COPY --from=builder /app/sciextract .
EXPOSE 8000
ENTRYPOINT ["./sciextract"]
