"""Module 4: Postprocessing — deduplication and structuring."""

import logging
import re

from .config import Config

logger = logging.getLogger(__name__)

# Lazy-load sentence-transformers (heavy import)
_model = None


def _get_embedding_model(model_name: str):
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(model_name)
    return _model


def deduplicate(problems: list[dict], config: Config) -> list[dict]:
    """Remove duplicate problems using semantic similarity.

    Args:
        problems: List of extracted problem dicts.
        config: Pipeline configuration.

    Returns:
        Deduplicated list of problems.
    """
    if len(problems) <= 1:
        return problems

    model = _get_embedding_model(config.embedding_model)
    texts = [p.get("problem", "") for p in problems]
    embeddings = model.encode(texts, normalize_embeddings=True)

    # Compute pairwise cosine similarity
    keep = [True] * len(problems)
    priorities = config.section_priorities

    for i in range(len(problems)):
        if not keep[i]:
            continue
        for j in range(i + 1, len(problems)):
            if not keep[j]:
                continue
            sim = float(embeddings[i] @ embeddings[j])
            if sim >= config.dedup_threshold:
                # Keep the one from higher-priority section
                pi = priorities.get(problems[i].get("section", "").lower(), 0)
                pj = priorities.get(problems[j].get("section", "").lower(), 0)
                if pi >= pj:
                    keep[j] = False
                else:
                    keep[i] = False
                    break

    deduped = [p for p, k in zip(problems, keep) if k]
    removed = len(problems) - len(deduped)
    if removed:
        logger.info(f"Deduplication: removed {removed} duplicate(s)")

    return deduped


def compute_confidence(problem: dict) -> float:
    """Compute a confidence score for an extracted problem.

    Based on:
    - Length of evidence quote
    - Presence of problem markers
    - Section priority
    """
    score = 0.5  # base

    # Ensure string fields (LLM may return nested dicts)
    for field in ("problem", "evidence", "section", "type"):
        val = problem.get(field)
        if val is not None and not isinstance(val, str):
            problem[field] = str(val)

    # Evidence length bonus
    evidence = problem.get("evidence", "")
    if len(evidence) > 100:
        score += 0.15
    elif len(evidence) > 50:
        score += 0.1

    # Problem markers
    markers = [
        "problem", "challenge", "gap", "limitation", "issue",
        "question", "задача", "проблема", "вызов", "ограничение",
        "address", "investigate", "tackle", "overcome",
    ]
    text = (problem.get("problem", "") + " " + evidence).lower()
    marker_count = sum(1 for m in markers if m in text)
    score += min(marker_count * 0.05, 0.2)

    # Section bonus
    section = problem.get("section", "").lower()
    section_bonus = {
        "abstract": 0.15,
        "introduction": 0.1,
        "conclusion": 0.05,
    }
    score += section_bonus.get(section, 0)

    return min(round(score, 2), 1.0)


def structure_output(
    problems: list[dict],
    filename: str,
    title: str,
    authors: list[str],
    model_name: str,
    processing_time: float,
    tokens_in: int = 0,
    tokens_out: int = 0,
    chunks_processed: int = 1,
    perplexity: float | None = None,
    context_similarity: float | None = None,
) -> dict:
    """Structure extracted problems into final JSON output.

    Args:
        problems: List of deduplicated problem dicts.
        filename: Source PDF filename.
        title: Paper title.
        authors: Paper authors.
        model_name: Name of the model used.
        processing_time: Total processing time in seconds.
        tokens_in: Total input tokens.
        tokens_out: Total output tokens.
        chunks_processed: Number of chunks processed.
        perplexity: Average perplexity across LLM calls.
        context_similarity: Cosine similarity between source text and problems.

    Returns:
        Structured output dictionary.
    """
    # Assign IDs and confidence
    for i, p in enumerate(problems, 1):
        p["id"] = i
        p["confidence"] = compute_confidence(p)
        # Ensure required fields
        p.setdefault("problem", "")
        p.setdefault("evidence", "")
        p.setdefault("section", "unknown")
        p.setdefault("type", "primary")

    # Compute average confidence
    avg_confidence = None
    if problems:
        avg_confidence = round(
            sum(p["confidence"] for p in problems) / len(problems), 4
        )

    return {
        "source": {
            "filename": filename,
            "title": title,
            "authors": authors,
        },
        "problems": problems,
        "metadata": {
            "model": model_name,
            "processing_time_sec": round(processing_time, 2),
            "tokens_input": tokens_in,
            "tokens_output": tokens_out,
            "chunks_processed": chunks_processed,
        },
        "metrics": {
            "perplexity": round(perplexity, 4) if perplexity is not None else None,
            "context_similarity": round(context_similarity, 4) if context_similarity is not None else None,
            "avg_confidence": avg_confidence,
            "problem_count": len(problems),
        },
    }
