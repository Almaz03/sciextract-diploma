"""SciExtract API — извлечение научных проблем из академических публикаций.

Чистая архитектура:
- Модели (Pydantic) отделены от логики
- LLM-клиент вынесен в отдельный слой
- Тяжёлые операции в фоновых потоках (не блокируют event loop)
"""

import os
import asyncio
import tempfile
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

# Bypass proxy for local LLM connections
os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")
os.environ.setdefault("no_proxy", "127.0.0.1,localhost")

import requests as http_requests
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Config
from .pipeline import process_paper
from .pdf_parser import PDFParseError, parse_pdf

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Thread pool for blocking LLM calls
_executor = ThreadPoolExecutor(max_workers=4)


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class HealthResponse(BaseModel):
    status: str = Field(..., example="ok")
    llm_server: str = Field(..., example="reachable")
    model_name: Optional[str] = Field(None, example="gemma-3-12b-it")


class LLMProgressResponse(BaseModel):
    active: bool = Field(..., example=True)
    phase: Optional[str] = Field(None, example="generation")
    progress: Optional[float] = Field(None, example=0.45)
    tokens_generated: Optional[int] = Field(None, example=128)
    tokens_remaining: Optional[int] = Field(None, example=256)
    max_tokens: Optional[int] = Field(None, example=4096)


class ParsePDFResponse(BaseModel):
    text: str
    title: Optional[str] = None
    authors: Optional[list[str]] = None


class SimilarityRequest(BaseModel):
    text: str
    problems: list[str]


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    context: str = ""
    server_url: str = "http://localhost:8080"
    temperature: float = 0.3


class StrategyInfo(BaseModel):
    value: str
    label: str
    description: str


class ErrorResponse(BaseModel):
    detail: str


# ---------------------------------------------------------------------------
# LLM client helpers
# ---------------------------------------------------------------------------

def _check_llm_health(server_url: str) -> tuple[str, Optional[str]]:
    """Check LLM server health. Returns (status, model_name)."""
    try:
        r = http_requests.get(f"{server_url}/health", timeout=5)
        status = "reachable" if r.ok else "unreachable"
    except Exception:
        return "unreachable", None

    model_name = None
    if status == "reachable":
        try:
            r = http_requests.get(f"{server_url}/v1/models", timeout=5)
            if r.ok:
                data = r.json().get("data", [])
                if data:
                    model_name = data[0].get("id")
        except Exception:
            pass

    return status, model_name


def _parse_llm_progress(server_url: str) -> dict:
    """Parse LLM progress from /slots endpoint."""
    try:
        r = http_requests.get(f"{server_url}/slots", timeout=10)
        logger.debug(f"[llm-progress] /slots status={r.status_code} len={len(r.text)}")
        r.raise_for_status()
        slots = r.json()
    except Exception as e:
        logger.warning(f"[llm-progress] /slots error: {e}")
        return {"active": False}

    for slot in slots:
        if not slot.get("is_processing", False):
            continue

        next_tok = slot.get("next_token", {})
        if isinstance(next_tok, list):
            next_tok = next_tok[0] if next_tok else {}

        n_decoded = next_tok.get("n_decoded", 0) or slot.get("n_decoded", 0)
        n_remain = next_tok.get("n_remain", 0) or slot.get("n_remain", 0)
        max_tokens = slot.get("params", {}).get("n_predict", 4096)

        # Estimate expected output: JSON response typically 100-500 tokens
        # Use 500 as expected max for better progress indication
        expected_tokens = min(500, max_tokens)

        if n_decoded > 0:
            phase = "generation"
            progress = min(n_decoded / expected_tokens, 0.95)
        else:
            phase = "prompt"
            progress = 0.05

        return {
            "active": True,
            "phase": phase,
            "progress": round(progress, 3),
            "tokens_generated": n_decoded,
            "tokens_remaining": n_remain,
            "max_tokens": max_tokens,
        }

    return {"active": False}


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

API_DESCRIPTION = """\
# SciExtract API

Извлечение научных проблем из текстов академических публикаций.

Работает с любым LLM-сервером, совместимым с OpenAI API (`/v1/chat/completions`).

## Быстрый старт

```bash
# 1. Запустите LLM-сервер
llama-server -m model.gguf -c 16384 --port 8080

# 2. Запустите SciExtract
uvicorn src.api:app --port 8000

# 3. Извлеките проблемы
curl -X POST http://localhost:8000/api/extract \\
  -F "file=@paper.pdf" \\
  -F "server_url=http://localhost:8080" \\
  -F "prompt_strategy=focused"
```

## Стратегии промптинга

| Стратегия | Описание | Кол-во проблем |
|-----------|----------|----------------|
| **focused** | Одна главная проблема | 1 |
| **balanced** | Основная + до 2 подпроблем | 1–3 |
| **exhaustive** | Все проблемы из доступных секций | 3–6+ |
| **markers** | Research Gap по лингвистическим маркерам | 1 |
"""

app = FastAPI(
    title="SciExtract API",
    description=API_DESCRIPTION,
    version="2.0.0",
    contact={"name": "Акбаралыев Алмаз", "url": "https://github.com/almaz03/diploma"},
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/extract", tags=["Extraction"], summary="Извлечь научные проблемы из PDF")
async def extract(
    file: UploadFile = File(..., description="PDF-файл научной статьи"),
    server_url: str = Form("http://localhost:8080", description="URL LLM-сервера"),
    temperature: float = Form(0.1),
    prompt_strategy: str = Form("focused", description="focused | balanced | exhaustive | markers"),
    use_verification: bool = Form(True),
    sections_only: bool = Form(False),
):
    """Загрузить PDF и извлечь исследовательские проблемы.

    Обработка выполняется в фоновом потоке, не блокируя API.
    Во время обработки можно опрашивать `/api/llm-progress` для получения прогресса.
    """
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    config = Config(
        server_url=server_url,
        temperature=temperature,
        prompt_strategy=prompt_strategy,
        use_verification=use_verification,
        sections_only=sections_only,
    )

    try:
        # Run blocking LLM call in thread pool — frees event loop for progress polling
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(_executor, process_paper, tmp_path, config)
    except ConnectionError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except PDFParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    return result


@app.get("/api/health", response_model=HealthResponse, tags=["Health"],
         summary="Проверить состояние LLM-сервера")
def health(
    server_url: str = Query("http://localhost:8080", description="URL LLM-сервера"),
):
    """Проверить доступность LLM-сервера."""
    status, model_name = _check_llm_health(server_url)
    return {"status": "ok", "llm_server": status, "model_name": model_name}


@app.get("/api/config/defaults", tags=["Utilities"], summary="Настройки по умолчанию")
def config_defaults():
    """Вернуть настройки по умолчанию для UI."""
    c = Config()
    return {
        "server_url": c.server_url,
        "temperature": c.temperature,
        "prompt_strategy": c.prompt_strategy,
        "use_verification": c.use_verification,
        "strategies": [
            {"value": "focused", "label": "Focused", "description": "Одна главная проблема"},
            {"value": "balanced", "label": "Balanced", "description": "Главная + до 2 подпроблем"},
            {"value": "exhaustive", "label": "Exhaustive", "description": "Все проблемы"},
            {"value": "markers", "label": "Markers", "description": "Поиск по GAP-маркерам"},
        ],
    }


@app.post("/api/similarity", tags=["Utilities"], summary="Вычислить семантическое сходство")
async def compute_similarity(req: SimilarityRequest):
    """Вычислить косинусное сходство между текстом и списком проблем."""
    if not req.text.strip() or not req.problems:
        raise HTTPException(status_code=400, detail="Both text and problems are required.")

    from .postprocessor import _get_embedding_model

    try:
        model = _get_embedding_model("all-MiniLM-L6-v2")
        text_emb = model.encode([req.text], normalize_embeddings=True)
        problem_embs = model.encode(req.problems, normalize_embeddings=True)
        similarities = (problem_embs @ text_emb.T).flatten().tolist()

        return {
            "overall_similarity": round(float(sum(similarities) / len(similarities)), 4),
            "per_problem": [
                {"problem": p, "similarity": round(float(s), 4)}
                for p, s in zip(req.problems, similarities)
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat", tags=["Chat"], summary="Чат с LLM")
async def chat(req: ChatRequest):
    """Отправить сообщение в чат с LLM с опциональным контекстом статьи."""
    preamble = (
        "You are a helpful scientific assistant. "
        "Answer questions accurately and concisely. "
        "Use the language of the user's question."
    )
    if req.context:
        preamble += "\n\nContext:\n" + req.context[:12000]

    messages = []
    preamble_injected = False
    for m in req.messages:
        if not preamble_injected and m.role == "user":
            messages.append({"role": "user", "content": preamble + "\n\n" + m.content})
            preamble_injected = True
        else:
            messages.append({"role": m.role, "content": m.content})

    if not messages or messages[0]["role"] != "user":
        messages.insert(0, {"role": "user", "content": preamble})

    payload = {
        "model": "default",
        "messages": messages,
        "temperature": req.temperature,
        "max_tokens": 1024,
    }

    try:
        resp = http_requests.post(
            f"{req.server_url}/v1/chat/completions", json=payload, timeout=300
        )
        resp.raise_for_status()
    except http_requests.ConnectionError:
        raise HTTPException(status_code=502, detail="LLM сервер недоступен.")
    except http_requests.Timeout:
        raise HTTPException(status_code=504, detail="LLM сервер не отвечает (таймаут).")

    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    return {"role": "assistant", "content": content}


@app.get("/api/llm-progress", response_model=LLMProgressResponse, tags=["Health"],
         summary="Прогресс обработки LLM")
def llm_progress(
    server_url: str = Query("http://localhost:8080", description="URL LLM-сервера"),
):
    """Опросить LLM-сервер для получения прогресса генерации в реальном времени."""
    return _parse_llm_progress(server_url)


@app.post("/api/parse-pdf", response_model=ParsePDFResponse, tags=["Utilities"],
          summary="Парсинг PDF в текст")
async def parse_pdf_endpoint(
    file: UploadFile = File(..., description="PDF-файл"),
):
    """Распарсить PDF и вернуть текст, заголовок и авторов."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        doc = parse_pdf(tmp_path)
        return {"text": doc.full_text, "title": doc.title, "authors": doc.authors}
    except PDFParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Static frontend (production only)
# ---------------------------------------------------------------------------

if not os.environ.get("API_ONLY"):
    FRONTEND_DIR = Path(__file__).parent.parent / "frontend" / "dist"
    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
