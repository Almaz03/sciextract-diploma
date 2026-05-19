#!/usr/bin/env python3
"""Build descriptive statistics for the diploma experimental section."""

from __future__ import annotations

import json
import os
import statistics
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CORPUS_PATH = Path(os.environ.get("CORPUS_PATH", ROOT / "results" / "benchmark" / "benchmark_corpus_119.json"))
BENCHMARK_DIR = Path(os.environ.get("BENCHMARK_DIR", ROOT / "results" / "benchmark"))
ANALYSIS_DIR = Path(os.environ.get("ANALYSIS_DIR", ROOT / "results" / "expert" / "analysis"))
COMPARISONS_DIR = Path(os.environ.get("COMPARISONS_DIR", ROOT / "results" / "expert" / "comparisons"))
OUT_JSON = Path(os.environ.get("OUT_JSON", ROOT / "results" / "expert" / "statistical_summary.json"))
OUT_MD = Path(os.environ.get("OUT_MD", ROOT / "results" / "expert" / "statistical_summary.md"))

MODELS = [
    "gemma-3-12b-it-iq2xs_v2",
    "gemma-3-12b-it-UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M",
]

MODEL_LABELS = {
    "gemma-3-12b-it-iq2xs_v2": "Gemma 3 IQ2_XS",
    "gemma-3-12b-it-UD-IQ2_M": "Gemma 3 UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M": "Qwen 2.5 7B",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "DeepSeek R1 7B",
    "gemma-4-E4B-it-UD-IQ2_M": "Gemma 4 E4B",
}

STRATEGIES = ["focused", "balanced", "exhaustive", "markers"]
STRATEGY_LABELS = {
    "focused": "сфокусированная",
    "balanced": "сбалансированная",
    "exhaustive": "исчерпывающая",
    "markers": "маркерная",
}


def mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def stdev(values: list[float]) -> float:
    return statistics.stdev(values) if len(values) > 1 else 0.0


def load_corpus_ids() -> list[str]:
    data = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    papers = data["papers"]
    ids = []
    for item in papers:
        if isinstance(item, dict):
            ids.append(item.get("id") or item.get("paper_id") or item.get("stem"))
        else:
            ids.append(str(item))
    return [paper_id for paper_id in ids if paper_id]


def read_score(path: Path) -> float | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    value = data.get("overall_score")
    return float(value) if isinstance(value, (int, float)) else None


def collect_scores(corpus_ids: set[str]) -> dict[str, object]:
    scores_by_key: dict[str, list[float]] = defaultdict(list)
    all_scores: list[float] = []

    for paper_id in corpus_ids:
        paper_dir = ANALYSIS_DIR / paper_id
        if not paper_dir.exists():
            continue
        for model in MODELS:
            for strategy in STRATEGIES:
                path = paper_dir / f"{model}__{strategy}.json"
                score = read_score(path)
                if score is None:
                    continue
                key = f"{model}/{strategy}"
                scores_by_key[key].append(score)
                all_scores.append(score)

    distribution = Counter(int(round(score)) for score in all_scores)
    by_key = {}
    for key, values in scores_by_key.items():
        by_key[key] = {
            "count": len(values),
            "mean": round(mean(values), 2),
            "median": round(median(values), 2),
            "sd": round(stdev(values), 2),
            "p_score_ge_7": round(sum(v >= 7 for v in values) / len(values), 3) if values else 0.0,
        }

    return {
        "count": len(all_scores),
        "mean": round(mean(all_scores), 2),
        "median": round(median(all_scores), 2),
        "sd": round(stdev(all_scores), 2),
        "distribution": {str(k): distribution[k] for k in sorted(distribution)},
        "by_model_strategy": by_key,
    }


def collect_success_rates(corpus_ids: set[str]) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    for model in MODELS:
        for strategy in STRATEGIES:
            present = 0
            success = 0
            for paper_id in corpus_ids:
                path = BENCHMARK_DIR / model / strategy / f"{paper_id}.json"
                if not path.exists():
                    continue
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    continue
                metrics = data.get("metrics", {})
                count = metrics.get("problem_count", len(data.get("problems", [])))
                present += 1
                if isinstance(count, (int, float)) and count > 0:
                    success += 1
            key = f"{model}/{strategy}"
            result[key] = {
                "count": present,
                "success_rate": round(success / present, 3) if present else 0.0,
            }
    return result


def collect_f1_probabilities(corpus_ids: set[str]) -> dict[str, dict[str, float]]:
    values_by_key: dict[str, list[float]] = defaultdict(list)
    for path in COMPARISONS_DIR.glob("*.json"):
        if path.stem not in corpus_ids:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for key, evaluation in data.get("evaluations", {}).items():
            f1 = evaluation.get("f1")
            if isinstance(f1, (int, float)):
                values_by_key[key].append(float(f1))

    return {
        key: {
            "count": len(values),
            "p_f1_ge_0_7": round(sum(v >= 0.7 for v in values) / len(values), 3) if values else 0.0,
        }
        for key, values in values_by_key.items()
    }


def row_for(summary: dict[str, object], model: str, strategy: str) -> dict[str, object]:
    key = f"{model}/{strategy}"
    scores = summary["scores"]["by_model_strategy"].get(key, {})
    success = summary["success_rates"].get(key, {})
    f1 = summary["f1_probabilities"].get(key, {})
    return {
        "model": MODEL_LABELS[model],
        "strategy": STRATEGY_LABELS[strategy],
        "mean": scores.get("mean", 0.0),
        "median": scores.get("median", 0.0),
        "sd": scores.get("sd", 0.0),
        "p_score_ge_7": scores.get("p_score_ge_7", 0.0),
        "success_rate": success.get("success_rate", 0.0),
        "p_f1_ge_0_7": f1.get("p_f1_ge_0_7", 0.0),
    }


def percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def build_markdown(summary: dict[str, object]) -> str:
    rows = [row_for(summary, model, "focused") for model in MODELS]
    rows += [row_for(summary, model, "exhaustive") for model in MODELS]

    lines = [
        "# Описательная статистика результатов оценки",
        "",
        f"Всего экспертных оценок: {summary['scores']['count']}.",
        f"Среднее значение: {summary['scores']['mean']}.",
        f"Медиана: {summary['scores']['median']}.",
        f"Стандартное отклонение: {summary['scores']['sd']}.",
        "",
        "Распределение оценок:",
        "",
        "| Оценка | Количество |",
        "|---:|---:|",
    ]
    for score, count in summary["scores"]["distribution"].items():
        lines.append(f"| {score} | {count} |")

    lines.extend(
        [
            "",
            "| Модель | Стратегия | Среднее | Медиана | СКО | P(оценка >= 7) | P(F1 >= 0,70) | Доля непустых ответов |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in rows:
        lines.append(
            "| {model} | {strategy} | {mean:.2f} | {median:.2f} | {sd:.2f} | {p_score} | {p_f1} | {success} |".format(
                model=row["model"],
                strategy=row["strategy"],
                mean=float(row["mean"]),
                median=float(row["median"]),
                sd=float(row["sd"]),
                p_score=percent(float(row["p_score_ge_7"])),
                p_f1=percent(float(row["p_f1_ge_0_7"])),
                success=percent(float(row["success_rate"])),
            )
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    corpus_ids = set(load_corpus_ids())
    summary = {
        "corpus_size": len(corpus_ids),
        "models": MODELS,
        "strategies": STRATEGIES,
        "scores": collect_scores(corpus_ids),
        "success_rates": collect_success_rates(corpus_ids),
        "f1_probabilities": collect_f1_probabilities(corpus_ids),
    }
    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_MD.write_text(build_markdown(summary), encoding="utf-8")
    print(OUT_JSON)
    print(OUT_MD)


if __name__ == "__main__":
    main()
