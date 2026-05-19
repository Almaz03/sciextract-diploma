#!/usr/bin/env python3
"""Rebuild benchmark aggregate summaries from per-paper JSON results."""

from __future__ import annotations

import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", ROOT / "results" / "benchmark"))
DATA_RU_DIR = Path(os.environ.get("DATA_RU_DIR", ROOT / "data" / "papers_ru"))

MODELS = [
    "gemma-3-12b-it-iq2xs_v2",
    "gemma-3-12b-it-UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M",
]
STRATEGIES = ["focused", "balanced", "exhaustive", "markers"]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def aggregate(model: str, strategy: str, paper_stems: list[str]) -> dict:
    metrics: list[dict] = []
    times: list[float] = []
    missing: list[str] = []

    for stem in paper_stems:
        path = RESULTS_DIR / model / strategy / f"{stem}.json"
        if not path.exists():
            missing.append(stem)
            continue
        data = load_json(path)
        metrics.append(data.get("metrics", {}))
        elapsed = data.get("metadata", {}).get("processing_time_sec")
        if elapsed is not None:
            times.append(elapsed)

    row: dict = {
        "model": model,
        "strategy": strategy,
        "total_papers": len(paper_stems),
        "processed": len(metrics),
        "skipped": 0,
        "errors": len(missing),
        "failed": missing,
    }

    for key in ["perplexity", "context_similarity", "avg_confidence", "problem_count"]:
        values = [m[key] for m in metrics if m.get(key) is not None]
        if values:
            row[f"avg_{key}"] = round(mean(values), 4)
            row[f"min_{key}"] = round(min(values), 4)
            row[f"max_{key}"] = round(max(values), 4)

    if times:
        row["avg_time_sec"] = round(mean(times), 2)
        row["total_time_sec"] = round(sum(times), 2)

    return row


def english_stems() -> list[str]:
    valid_path = RESULTS_DIR / "valid_papers.json"
    if valid_path.exists():
        names = json.loads(valid_path.read_text(encoding="utf-8"))
        return [Path(name).stem for name in names]

    stems = {
        path.stem
        for path in (RESULTS_DIR / MODELS[0] / "focused").glob("*.json")
        if not path.stem.startswith("ru_")
    }
    return sorted(stems)


def russian_stems() -> list[str]:
    if DATA_RU_DIR.exists():
        stems = [path.stem for path in sorted(DATA_RU_DIR.glob("*.pdf"))]
        if stems:
            return stems

    stems = {
        path.stem
        for path in (RESULTS_DIR / MODELS[0] / "focused").glob("ru_*.json")
    }
    return sorted(stems)


def rebuild(output_name: str, stems: list[str]) -> None:
    rows = [
        aggregate(model, strategy, stems)
        for model in MODELS
        for strategy in STRATEGIES
    ]
    output_path = RESULTS_DIR / output_name
    output_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{output_path}: {len(rows)} rows, papers={len(stems)}")


def main() -> None:
    rebuild("summary.json", english_stems())
    rebuild("summary_ru.json", russian_stems())


if __name__ == "__main__":
    main()
