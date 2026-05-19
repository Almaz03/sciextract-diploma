#!/usr/bin/env python3
"""LLM-reference evaluation of benchmark results using an external agent SDK.

Uses an authenticated external agent runtime.

Three-phase pipeline:
  Phase 1: external LLM reads FULL paper text and extracts LLM-reference problems
  Phase 2: Semantic similarity comparison model vs LLM-reference
  Phase 3: external LLM generates detailed quality analysis per paper

Usage:
    # Full pipeline (all 3 phases)
    python scripts/expert_evaluation.py

    # Individual phases
    python scripts/expert_evaluation.py --phase 1        # LLM-reference only
    python scripts/expert_evaluation.py --phase 2        # Semantic comparison only
    python scripts/expert_evaluation.py --phase 3        # Expert analysis only

    # Options
    python scripts/expert_evaluation.py --concurrency 5   # Parallel agents (default: 5)
    python scripts/expert_evaluation.py --limit 5         # Process only 5 papers (test)
    python scripts/expert_evaluation.py --papers 2603.29038v1

Requires:
    Authenticated external agent CLI
    pip install claude-agent-sdk sentence-transformers
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path

import anthropic

# --- Proxy for external agent runtime connections ---
PROXY = "http://72.61.136.92:8888"
os.environ.setdefault("HTTPS_PROXY", PROXY)
os.environ.setdefault("HTTP_PROXY", PROXY)

import numpy as np
from claude_agent_sdk import query, ClaudeAgentOptions, ResultMessage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS_DIR = ROOT / "results" / "benchmark"
EXPERT_DIR = ROOT / "results" / "expert"
GOLD_DIR = EXPERT_DIR / "gold"
ANALYSIS_DIR = EXPERT_DIR / "analysis"

MODELS = [
    "gemma-3-12b-it-iq2xs_v2",
    "gemma-3-12b-it-UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M",
]
SHORT_NAMES = {
    "gemma-3-12b-it-iq2xs_v2": "Gemma3 IQ2_XS",
    "gemma-3-12b-it-UD-IQ2_M": "Gemma3 UD",
    "Qwen2.5-7B-Instruct-IQ2_M": "Qwen 7B",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "DeepSeek R1",
    "gemma-4-E4B-it-UD-IQ2_M": "Gemma4 E4B",
}
STRATEGIES = ["focused", "balanced", "exhaustive", "markers"]

CLAUDE_MODELS = {
    "haiku": "claude-haiku-4-5-20251001",
    "sonnet": "claude-sonnet-4-6",
    "opus": "claude-opus-4-6",
}

# --- Prompts ---

GOLD_SYSTEM_PROMPT = """\
Ты — эксперт-рецензент научных публикаций, специализирующийся на выявлении \
исследовательских проблем в академических статьях. Ты читаешь полный текст \
научной статьи и извлекаешь все ключевые исследовательские проблемы, которые \
авторы статьи стремятся решить.

Для каждой проблемы укажи:
- problem: краткая формулировка исследовательской проблемы (на русском языке)
- evidence: прямая цитата или пересказ из текста, подтверждающий эту проблему (на языке оригинала)
- section: из какой секции взято подтверждение
- type: "primary" для основной проблемы, "secondary" для вспомогательных
- confidence: твоя уверенность в корректности извлечения (0.0–1.0)

Верни валидный JSON следующей структуры:
{
  "problems": [
    {
      "problem": "...",
      "evidence": "...",
      "section": "...",
      "type": "primary|secondary",
      "confidence": 0.0-1.0
    }
  ]
}

Будь тщательным и конкретным. Выяви ВСЕ ключевые исследовательские проблемы, \
а не только основную. Сохраняй точную терминологию. Не обобщай и не упрощай."""

GOLD_USER_PROMPT = """\
Извлеки ВСЕ исследовательские проблемы из следующего текста научной статьи. \
Формулировки проблем — на русском языке, цитаты (evidence) — на языке оригинала.

Название: {title}
Авторы: {authors}

--- ТЕКСТ СТАТЬИ ---
{text}
--- КОНЕЦ ---

Верни JSON со всеми выявленными исследовательскими проблемами."""

ANALYSIS_SYSTEM_PROMPT = """\
Ты — эксперт-рецензент, оценивающий качество извлечения исследовательских \
проблем нейросетевой моделью. Ты сравниваешь результат модели с эталоном \
(экспертными проблемами) и даёшь детальный критический анализ на русском языке.

Твой анализ должен быть конкретным: приводи точные цитаты из эталона и из \
ответа модели. Строго следуй шаблону."""

ANALYSIS_USER_PROMPT = """\
Оцени результаты извлечения проблем моделью по сравнению с экспертным эталоном.

## ВАЖНЫЙ КОНТЕКСТ

Модель работает в **ограниченных условиях**:
- Модель — **локальная квантованная LLM** (2-битная, 3–4 ГБ), работающая на потребительском оборудовании
- Модель видела **только 3 секции статьи** (Abstract, Introduction, Conclusion), а НЕ полный текст
- Стратегия промптинга: **{strategy}**
  - focused = извлечь РОВНО 1 главную проблему
  - balanced = до 3 проблем
  - exhaustive = все найденные проблемы (но из 3 секций)
  - markers = 1 Research Gap по лингвистическим маркерам

LLM-reference извлечён из ПОЛНОГО текста статьи большой языковой моделью.

**Оценивай модель СПРАВЕДЛИВО с учётом этих ограничений:**
- Для стратегии focused: модель ДОЛЖНА извлечь 1 проблему. Не штрафуй за "неполноту" — оценивай, нашла ли она ГЛАВНУЮ проблему.
- Для balanced: оценивай, нашла ли модель 2–3 наиболее важные проблемы.
- Для exhaustive: оценивай полноту в рамках того, что видно из 3 секций.
- Не штрафуй за проблемы, которые упомянуты ТОЛЬКО в Method/Results/Discussion — модель эти секции не видела.

## Статья
Название: {title}

## LLM-reference — из ПОЛНОГО текста
{gold_problems}

## Результат модели: {model_name} / {strategy} — из 3 секций
{model_problems}

## Семантическая близость: {similarity:.3f}

---

Дай детальный экспертный анализ на русском языке, строго по шаблону:

```json
{{
  "overall_score": <1-10>,
  "relevance": <0.0-1.0>,
  "formulation_quality": <0.0-1.0>,
  "completeness": <0.0-1.0>,
  "detail_preservation": <0.0-1.0>,
  "analysis": "<текст анализа по шаблону ниже>"
}}
```

Критерии оценки (с учётом ограничений):
- **overall_score**: 7+ если модель верно нашла главную проблему с хорошей формулировкой; 4–6 если нашла тему но размыто; 1–3 если промахнулась
- **relevance**: извлечённая проблема действительно есть в статье?
- **formulation_quality**: насколько конкретна и точна формулировка?
- **completeness**: нашла ли главные проблемы в рамках ограничений стратегии (НЕ все 12 из полного текста)?
- **detail_preservation**: сохранены ли ключевые термины, числа, контекст?

Шаблон для поля "analysis":

"Ответ модели {model_name}/{strategy} [схватывает/не схватывает] общую тему исследования \
[с учётом ограничений: модель видела только 3 секции и стратегия требовала N проблем].

Основные [недостатки/достоинства] ответа:
1. [Формулировка проблемы]. [Сравнение с наиболее релевантной проблемой из эталона]
2. [Контекст и терминология]. [Сохранены ли ключевые термины?]
3. [Детали]. [Какие важные детали из доступных секций сохранены/потеряны?]
4. [Связи]. [Отражены ли причинно-следственные связи?]
5. [Общая оценка]. [Что модель сделала хорошо и что можно улучшить?]

Итоговая оценка: X/10"

Будь конкретным но СПРАВЕДЛИВЫМ. Помни: это 2-битная модель на 3 секциях, не облачный сервис на полном тексте."""


# --- Phase 1: LLM-reference Extraction ---

def _get_parsed_text(paper_stem: str) -> dict | None:
    """Get full parsed text for a paper (try EN then RU directories).

    Uses the complete paper text for richer LLM-reference coverage.
    The external LLM handles up to 200K tokens — even the largest papers
    (~60K tokens) fit comfortably.
    """
    from src.pdf_parser import parse_pdf

    for papers_dir in [ROOT / "data" / "papers", ROOT / "data" / "papers_ru"]:
        pdf_path = papers_dir / f"{paper_stem}.pdf"
        if pdf_path.exists():
            try:
                doc = parse_pdf(str(pdf_path))
                full_text = doc.full_text

                # Cap at 200K chars (~50K tokens) — safety margin for large-context models
                if len(full_text) > 200_000:
                    full_text = full_text[:200_000]
                    logger.warning(f"Truncated {paper_stem} to 200K chars")

                return {
                    "title": doc.title or paper_stem,
                    "authors": ", ".join(doc.authors) if doc.authors else "Unknown",
                    "text": full_text,
                }
            except Exception as e:
                logger.error(f"Failed to parse {pdf_path}: {e}")
                return None
    return None


def _discover_papers() -> list[str]:
    """Discover all unique paper stems from benchmark results."""
    papers = set()
    for model_dir in RESULTS_DIR.iterdir():
        if not model_dir.is_dir() or model_dir.name in ("plots", "expert"):
            continue
        for strat_dir in model_dir.iterdir():
            if not strat_dir.is_dir():
                continue
            for f in strat_dir.glob("*.json"):
                papers.add(f.stem)
    return sorted(papers)


async def _call_claude(
    client: None,  # unused, kept for signature compatibility
    system: str,
    user: str,
    model: str,
    semaphore: asyncio.Semaphore,
    max_retries: int = 3,
) -> str | None:
    """Call the external LLM via Agent SDK."""
    async with semaphore:
        for attempt in range(1, max_retries + 1):
            try:
                result_text = ""
                async for message in query(
                    prompt=user,
                    options=ClaudeAgentOptions(
                        system_prompt=system,
                        model=model,
                        allowed_tools=[],  # no tools needed, text-only
                        max_turns=1,
                    ),
                ):
                    if isinstance(message, ResultMessage):
                        result_text = message.result or ""
                return result_text if result_text else None
            except Exception as e:
                logger.error(f"Agent SDK error (attempt {attempt}): {e}")
                if attempt < max_retries:
                    await asyncio.sleep(2 ** attempt)
                else:
                    return None
    return None


def _extract_json(text: str) -> dict | None:
    """Extract JSON from the model response (handles markdown fences)."""
    import re
    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Try extracting from ```json ... ```
    match = re.search(r'```(?:json)?\s*\n(.*?)\n```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    # Try finding first { ... }
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return None


async def phase1_gold_standard(
    client: anthropic.AsyncAnthropic,
    papers: list[str],
    model: str,
    concurrency: int,
) -> int:
    """Phase 1: Extract LLM-reference problems."""
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(concurrency)

    async def process_paper(paper_stem: str) -> bool:
        # Resume support
        gold_path = GOLD_DIR / f"{paper_stem}.json"
        if gold_path.exists():
            logger.debug(f"SKIP (exists): {paper_stem}")
            return True

        parsed = _get_parsed_text(paper_stem)
        if not parsed:
            logger.warning(f"Cannot parse: {paper_stem}")
            return False

        prompt = GOLD_USER_PROMPT.format(
            title=parsed["title"],
            authors=parsed["authors"],
            text=parsed["text"],
        )

        t0 = time.monotonic()
        response = await _call_claude(client, GOLD_SYSTEM_PROMPT, prompt, model, semaphore)
        elapsed = round(time.monotonic() - t0, 2)

        if not response:
            logger.error(f"No response for: {paper_stem}")
            return False

        result = _extract_json(response)
        if not result or "problems" not in result:
            logger.error(f"Invalid JSON for: {paper_stem}")
            # Save raw response for debugging
            gold_path.with_suffix(".raw").write_text(response, encoding="utf-8")
            return False

        # Enrich with metadata
        result["paper"] = paper_stem
        result["title"] = parsed["title"]
        result["model"] = model
        result["processing_time_sec"] = elapsed
        result["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S")

        with open(gold_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        n_problems = len(result["problems"])
        logger.info(f"GOLD [{paper_stem}]: {n_problems} problems extracted")
        return True

    tasks = [process_paper(p) for p in papers]
    results = await asyncio.gather(*tasks)
    ok = sum(1 for r in results if r)
    logger.info(f"Phase 1 complete: {ok}/{len(papers)} papers")
    return ok


# --- Phase 2: Semantic Comparison (local) ---

def phase2_semantic_comparison(papers: list[str]) -> dict:
    """Phase 2: Compare model outputs vs gold using embeddings."""
    from sentence_transformers import SentenceTransformer

    logger.info("Loading sentence-transformers model...")
    # Multilingual model: LLM-reference in Russian, model outputs in English
    st_model = SentenceTransformer(
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        local_files_only=True,
    )

    comparison_dir = EXPERT_DIR / "comparisons"
    comparison_dir.mkdir(parents=True, exist_ok=True)

    all_scores = []

    for paper_stem in papers:
        gold_path = GOLD_DIR / f"{paper_stem}.json"
        if not gold_path.exists():
            continue

        with open(gold_path, encoding="utf-8") as f:
            gold = json.load(f)

        gold_problems = [p["problem"] for p in gold.get("problems", [])]
        if not gold_problems:
            continue

        gold_embeddings = st_model.encode(gold_problems, normalize_embeddings=True)

        paper_comparisons = {"paper": paper_stem, "title": gold.get("title", ""), "evaluations": {}}

        for model_name in MODELS:
            for strategy in STRATEGIES:
                result_path = RESULTS_DIR / model_name / strategy / f"{paper_stem}.json"
                if not result_path.exists():
                    continue

                with open(result_path, encoding="utf-8") as f:
                    result = json.load(f)

                model_problems = [p["problem"] for p in result.get("problems", []) if p.get("problem")]
                if not model_problems:
                    paper_comparisons["evaluations"][f"{model_name}/{strategy}"] = {
                        "avg_similarity": 0.0,
                        "max_similarity": 0.0,
                        "precision": 0.0,
                        "recall": 0.0,
                        "f1": 0.0,
                        "model_count": 0,
                        "gold_count": len(gold_problems),
                    }
                    continue

                model_embeddings = st_model.encode(model_problems, normalize_embeddings=True)

                # Similarity matrix: model_problems × gold_problems
                sim_matrix = model_embeddings @ gold_embeddings.T

                # Best match for each model problem (precision proxy)
                best_per_model = sim_matrix.max(axis=1)  # best gold match for each model problem
                # Best match for each gold problem (recall proxy)
                best_per_gold = sim_matrix.max(axis=0)   # best model match for each gold problem

                # Threshold-based precision/recall (similarity > 0.5 = match)
                threshold = 0.5
                tp_precision = sum(1 for s in best_per_model if s >= threshold)
                tp_recall = sum(1 for s in best_per_gold if s >= threshold)

                precision = tp_precision / len(model_problems) if model_problems else 0
                recall = tp_recall / len(gold_problems) if gold_problems else 0
                f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

                eval_entry = {
                    "avg_similarity": float(np.mean(best_per_model)),
                    "max_similarity": float(np.max(sim_matrix)),
                    "precision": round(precision, 4),
                    "recall": round(recall, 4),
                    "f1": round(f1, 4),
                    "model_count": len(model_problems),
                    "gold_count": len(gold_problems),
                    "per_problem_similarity": [round(float(s), 4) for s in best_per_model],
                }
                paper_comparisons["evaluations"][f"{model_name}/{strategy}"] = eval_entry
                all_scores.append({
                    "paper": paper_stem, "model": model_name, "strategy": strategy,
                    **eval_entry,
                })

        # Save per-paper comparison
        comp_path = comparison_dir / f"{paper_stem}.json"
        with open(comp_path, "w", encoding="utf-8") as f:
            json.dump(paper_comparisons, f, ensure_ascii=False, indent=2)

    # Aggregate summary
    summary = {}
    for model_name in MODELS:
        for strategy in STRATEGIES:
            key = f"{model_name}/{strategy}"
            entries = [s for s in all_scores if s["model"] == model_name and s["strategy"] == strategy]
            if entries:
                summary[key] = {
                    "avg_similarity": round(np.mean([e["avg_similarity"] for e in entries]), 4),
                    "avg_precision": round(np.mean([e["precision"] for e in entries]), 4),
                    "avg_recall": round(np.mean([e["recall"] for e in entries]), 4),
                    "avg_f1": round(np.mean([e["f1"] for e in entries]), 4),
                    "n_papers": len(entries),
                }

    summary_path = EXPERT_DIR / "comparison_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    logger.info(f"Phase 2 complete: {len(all_scores)} comparisons, summary → {summary_path}")

    # Print table
    print(f"\n{'Model':<20} {'Strategy':<12} {'Sim':>6} {'P':>6} {'R':>6} {'F1':>6} {'N':>4}")
    print("-" * 60)
    for key, v in sorted(summary.items()):
        model, strat = key.rsplit("/", 1)
        short = SHORT_NAMES.get(model, model[:18])
        print(f"{short:<20} {strat:<12} {v['avg_similarity']:>6.3f} {v['avg_precision']:>6.3f} "
              f"{v['avg_recall']:>6.3f} {v['avg_f1']:>6.3f} {v['n_papers']:>4}")

    return summary


# --- Phase 3: Expert Analysis ---

async def phase3_expert_analysis(
    client: anthropic.AsyncAnthropic,
    papers: list[str],
    model: str,
    concurrency: int,
) -> int:
    """Phase 3: external LLM generates detailed quality analysis for each paper×model×strategy."""
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(concurrency)

    async def analyze_paper_model(
        paper_stem: str, model_name: str, strategy: str, gold: dict, parsed_title: str,
    ) -> dict | None:
        key = f"{model_name}__{strategy}"
        analysis_path = ANALYSIS_DIR / paper_stem / f"{key}.json"

        # Resume support
        if analysis_path.exists():
            return None  # Already done

        # Load model result
        result_path = RESULTS_DIR / model_name / strategy / f"{paper_stem}.json"
        if not result_path.exists():
            return None

        with open(result_path, encoding="utf-8") as f:
            result = json.load(f)

        # Load comparison scores
        comp_path = EXPERT_DIR / "comparisons" / f"{paper_stem}.json"
        similarity = 0.0
        if comp_path.exists():
            with open(comp_path, encoding="utf-8") as f:
                comp = json.load(f)
            eval_data = comp.get("evaluations", {}).get(f"{model_name}/{strategy}", {})
            similarity = eval_data.get("avg_similarity", 0.0)

        # Format problems for prompt
        gold_text = "\n".join(
            f"  {i+1}. {p['problem']}\n     Evidence: {p.get('evidence', 'N/A')}"
            for i, p in enumerate(gold.get("problems", []))
        )
        model_text = "\n".join(
            f"  {i+1}. {p.get('problem', 'N/A')}\n     Evidence: {p.get('evidence', 'N/A')}\n     Confidence: {p.get('confidence', 'N/A')}"
            for i, p in enumerate(result.get("problems", []))
        )
        if not model_text.strip():
            model_text = "  (No problems extracted)"

        short = SHORT_NAMES.get(model_name, model_name)
        prompt = ANALYSIS_USER_PROMPT.format(
            title=parsed_title,
            gold_problems=gold_text,
            model_name=short,
            strategy=strategy,
            model_problems=model_text,
            similarity=similarity,
        )

        t0 = time.monotonic()
        response = await _call_claude(client, ANALYSIS_SYSTEM_PROMPT, prompt, model, semaphore)
        elapsed = round(time.monotonic() - t0, 2)

        if not response:
            return None

        analysis = _extract_json(response)
        if not analysis:
            # Save raw for debugging
            analysis_path.parent.mkdir(parents=True, exist_ok=True)
            analysis_path.with_suffix(".raw").write_text(response, encoding="utf-8")
            logger.warning(f"Raw saved (no JSON): {paper_stem}/{key}")
            return None

        # Enrich
        analysis["paper"] = paper_stem
        analysis["model"] = model_name
        analysis["strategy"] = strategy
        analysis["semantic_similarity"] = similarity
        analysis["processing_time_sec"] = elapsed
        analysis["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S")

        analysis_path.parent.mkdir(parents=True, exist_ok=True)
        with open(analysis_path, "w", encoding="utf-8") as f:
            json.dump(analysis, f, ensure_ascii=False, indent=2)

        score = analysis.get("overall_score", "?")
        logger.info(f"ANALYSIS [{paper_stem}] {short}/{strategy}: {score}/10")
        return analysis

    # Collect all tasks
    all_tasks = []
    for paper_stem in papers:
        gold_path = GOLD_DIR / f"{paper_stem}.json"
        if not gold_path.exists():
            continue

        with open(gold_path, encoding="utf-8") as f:
            gold = json.load(f)

        title = gold.get("title", paper_stem)

        for model_name in MODELS:
            for strategy in STRATEGIES:
                all_tasks.append(
                    analyze_paper_model(paper_stem, model_name, strategy, gold, title)
                )

    logger.info(f"Phase 3: {len(all_tasks)} evaluations to process")
    results = await asyncio.gather(*all_tasks)
    ok = sum(1 for r in results if r is not None)
    logger.info(f"Phase 3 complete: {ok} new analyses")

    # Aggregate
    _aggregate_analyses()
    return ok


def _aggregate_analyses():
    """Aggregate all expert analyses into a summary."""
    all_analyses = []
    for paper_dir in sorted(ANALYSIS_DIR.iterdir()):
        if not paper_dir.is_dir():
            continue
        for f in sorted(paper_dir.glob("*.json")):
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
                all_analyses.append(data)
            except Exception:
                continue

    if not all_analyses:
        return

    # Aggregate by model×strategy
    summary = {}
    for model_name in MODELS:
        for strategy in STRATEGIES:
            entries = [a for a in all_analyses
                       if a.get("model") == model_name and a.get("strategy") == strategy]
            if not entries:
                continue

            def safe_avg(key):
                vals = [e[key] for e in entries if isinstance(e.get(key), (int, float))]
                return round(np.mean(vals), 3) if vals else None

            summary[f"{model_name}/{strategy}"] = {
                "avg_overall_score": safe_avg("overall_score"),
                "avg_relevance": safe_avg("relevance"),
                "avg_formulation": safe_avg("formulation_quality"),
                "avg_completeness": safe_avg("completeness"),
                "avg_detail_preservation": safe_avg("detail_preservation"),
                "avg_semantic_similarity": safe_avg("semantic_similarity"),
                "n_papers": len(entries),
            }

    summary_path = EXPERT_DIR / "analysis_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    # Print table
    print(f"\n{'Model':<20} {'Strategy':<12} {'Score':>6} {'Rel':>5} {'Form':>5} {'Compl':>6} {'Detail':>6} {'N':>4}")
    print("-" * 70)
    for key, v in sorted(summary.items()):
        model, strat = key.rsplit("/", 1)
        short = SHORT_NAMES.get(model, model[:18])
        print(f"{short:<20} {strat:<12} "
              f"{v['avg_overall_score'] or 0:>6.1f} "
              f"{v['avg_relevance'] or 0:>5.2f} "
              f"{v['avg_formulation'] or 0:>5.2f} "
              f"{v['avg_completeness'] or 0:>6.2f} "
              f"{v['avg_detail_preservation'] or 0:>6.2f} "
              f"{v['n_papers']:>4}")

    logger.info(f"Analysis summary → {summary_path}")


# --- Main ---

async def async_main(args):
    claude_model = CLAUDE_MODELS.get(args.model, CLAUDE_MODELS["sonnet"])
    logger.info(f"External LLM model: {claude_model} (via Agent SDK)")
    logger.info(f"Concurrency: {args.concurrency}")

    # Discover papers
    papers = args.papers if args.papers else _discover_papers()
    if args.limit:
        papers = papers[:args.limit]
    logger.info(f"Papers: {len(papers)}")

    client = None  # Agent SDK doesn't need a client object

    phases = [args.phase] if args.phase else [1, 2, 3]

    if 1 in phases:
        logger.info("=" * 50)
        logger.info("PHASE 1: LLM-reference Extraction")
        logger.info("=" * 50)
        await phase1_gold_standard(client, papers, claude_model, args.concurrency)

    if 2 in phases:
        logger.info("=" * 50)
        logger.info("PHASE 2: Semantic Comparison (local)")
        logger.info("=" * 50)
        phase2_semantic_comparison(papers)

    if 3 in phases:
        logger.info("=" * 50)
        logger.info("PHASE 3: Quality Analysis")
        logger.info("=" * 50)
        await phase3_expert_analysis(client, papers, claude_model, args.concurrency)


def main():
    parser = argparse.ArgumentParser(description="LLM-reference evaluation of benchmark results")
    parser.add_argument("--phase", type=int, choices=[1, 2, 3], default=None,
                        help="Run specific phase (default: all)")
    parser.add_argument("--concurrency", type=int, default=5,
                        help="Max parallel agents (default: 5)")
    parser.add_argument("--model", choices=["haiku", "sonnet", "opus"], default="sonnet",
                        help="External LLM model alias to use (default: sonnet)")
    parser.add_argument("--limit", type=int, default=0,
                        help="Limit number of papers (0 = all)")
    parser.add_argument("--papers", nargs="+", default=None,
                        help="Specific paper stems to process")
    args = parser.parse_args()

    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
