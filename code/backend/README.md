# SciExtract Go Backend

Go-реализация бэкенда SciExtract — инструмента для извлечения научных проблем из академических публикаций.

## Сборка и запуск

```bash
# Сборка
make build

# Запуск (только API, без фронтенда)
make run

# Запуск с параметрами
PORT=8000 LLM_SERVER_URL=http://localhost:8080 API_ONLY=1 ./bin/sciextract
```

## API-эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/api/health?server_url=...` | Проверка состояния LLM-сервера |
| GET | `/api/config/defaults` | Настройки по умолчанию и стратегии |
| GET | `/api/llm-progress?server_url=...` | Прогресс генерации LLM |
| POST | `/api/extract` | Извлечение проблем из PDF (multipart) |
| POST | `/api/parse-pdf` | Парсинг PDF в текст (multipart) |
| POST | `/api/similarity` | Вычисление семантического сходства |
| POST | `/api/chat` | Чат с LLM |

## Тестирование

```bash
# Все тесты
make test

# С покрытием
make test-cover
```

## Docker

```bash
# Сборка образа
make docker-build

# Запуск контейнера
docker run -p 8000:8000 \
  -e LLM_SERVER_URL=http://host.docker.internal:8080 \
  -e API_ONLY=1 \
  ghcr.io/almaz03/sciextract-go:latest
```

## Переменные окружения

| Переменная | По умолчанию | Описание |
|-----------|-------------|----------|
| `PORT` | `8000` | Порт HTTP-сервера |
| `LLM_SERVER_URL` | `http://localhost:8080` | URL LLM-сервера (llama.cpp) |
| `API_ONLY` | _(пусто)_ | Если задано, не раздавать фронтенд |

## Структура проекта

```
backend/
  cmd/server/main.go          — точка входа
  internal/
    config/config.go           — конфигурация пайплайна
    handler/                   — HTTP-обработчики
      router.go                — маршрутизация
      extract.go               — POST /api/extract
      health.go                — GET /api/health
      config.go                — GET /api/config/defaults
      similarity.go            — POST /api/similarity
      chat.go                  — POST /api/chat
      progress.go              — GET /api/llm-progress
      parsepdf.go              — POST /api/parse-pdf
      middleware.go            — CORS, логирование, recovery
      handler_test.go          — интеграционные тесты
    llmclient/                 — HTTP-клиент для LLM-сервера
    model/                     — структуры данных
    pdfparser/                 — парсинг PDF через pdftotext
    pipeline/                  — пайплайн извлечения (заглушка)
```
