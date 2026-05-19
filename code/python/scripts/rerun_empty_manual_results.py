#!/usr/bin/env python3
"""Rerun empty local benchmark results for the 30-paper manual validation set."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import benchmark as bm
from src.config import Config


MANUAL_DIR = ROOT / "results" / "manual_validation"
SELECTED_PATH = MANUAL_DIR / "selected_papers.json"


def load_selected() -> list[dict]:
    data = json.loads(SELECTED_PATH.read_text(encoding="utf-8"))
    rows: list[dict] = []
    for key, lang in [("english", "en"), ("russian", "ru")]:
        for item in data.get(key, []):
            rows.append({**item, "language": lang})
    return rows


def has_problem(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    for problem in data.get("problems", []) or []:
        if str(problem.get("problem", "")).strip():
            return True
    return False


def result_path(model_name: str, strategy: str, paper_id: str) -> Path:
    return bm.RESULTS_DIR / model_name / strategy / f"{paper_id}.json"


def pending_by_model_strategy(
    model_filter: set[str] | None = None,
    strategy_filter: set[str] | None = None,
) -> dict[str, dict[str, list[dict]]]:
    selected = load_selected()
    pending: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for item in selected:
        paper_id = item["paper_id"]
        for model_info in bm.MODELS:
            model_name = bm._model_name(model_info)
            if model_filter and model_name not in model_filter:
                continue
            for strategy in bm.STRATEGIES:
                if strategy_filter and strategy not in strategy_filter:
                    continue
                if not has_problem(result_path(model_name, strategy, paper_id)):
                    pending[model_name][strategy].append(item)
    return pending


def run_pass(
    port: int,
    full_text: bool,
    model_filter: set[str] | None = None,
    strategy_filter: set[str] | None = None,
) -> None:
    pending = pending_by_model_strategy(model_filter, strategy_filter)
    if not pending:
        print("No empty manual-validation results to rerun.")
        return

    bm.SERVER_PORT = port
    sections_only = not full_text
    ctx = bm.SERVER_CTX_SECTIONS if sections_only else bm.SERVER_CTX_FULL

    for model_info in bm.MODELS:
        model_name = bm._model_name(model_info)
        if model_name not in pending:
            continue

        model_path = bm.MODELS_DIR / model_info["file"]
        if not model_path.exists():
            print(f"SKIP missing model: {model_path}")
            continue

        print(f"MODEL {model_name}: {sum(len(v) for v in pending[model_name].values())} rerun(s)")
        proc = bm.start_server(str(model_path), port=port, ctx=ctx)
        try:
            for strategy, items in pending[model_name].items():
                if not items:
                    continue
                config = Config(
                    server_url=f"http://127.0.0.1:{port}",
                    model_name=model_name,
                    temperature=0.1,
                    prompt_strategy=strategy,
                    use_verification=True,
                    no_chunking=True,
                    sections_only=sections_only,
                    supports_system_role=model_info.get("system_role", False),
                )
                out_dir = bm.RESULTS_DIR / model_name / strategy
                out_dir.mkdir(parents=True, exist_ok=True)
                print(f"  {strategy}: {len(items)} paper(s)")
                for item in items:
                    pdf_path = ROOT / item["pdf"]
                    print(f"    rerun {item['paper_id']}")
                    result = bm.process_single_paper(pdf_path, config)
                    if result is None:
                        print(f"    failed {item['paper_id']}")
                        continue
                    out_path = result_path(model_name, strategy, item["paper_id"])
                    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        finally:
            bm.stop_server(proc)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--full-text", action="store_true", help="Use full paper text instead of sections_only")
    parser.add_argument("--models", nargs="+", help="Optional exact model names to rerun")
    parser.add_argument("--strategies", nargs="+", choices=bm.STRATEGIES, help="Optional strategies to rerun")
    args = parser.parse_args()

    run_pass(
        args.port,
        args.full_text,
        set(args.models) if args.models else None,
        set(args.strategies) if args.strategies else None,
    )


if __name__ == "__main__":
    main()
