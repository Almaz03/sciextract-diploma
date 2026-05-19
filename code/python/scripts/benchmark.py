#!/usr/bin/env python3
"""Benchmark LLM models (Gemma, Qwen, DeepSeek) × 3 prompt strategies.

For each model, starts llama-server, then runs every paper through all 3
prompt strategies (focused, balanced, exhaustive), collecting metrics per
combination. By default uses sections_only mode (abstract+introduction+conclusion).

Usage:
    python scripts/benchmark.py                          # All models × strategies, sections_only
    python scripts/benchmark.py --full-text              # Send entire paper text
    python scripts/benchmark.py --models Gemma-IQ2_XS Qwen2.5-IQ2_XS
    python scripts/benchmark.py --strategies focused balanced
    python scripts/benchmark.py --limit 5                # Process only 5 papers
    python scripts/benchmark.py --no-resume              # Re-process all papers
"""

import argparse
import json
import logging
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

# Bypass proxy for local llama-server connections
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"

import requests
from tqdm import tqdm

# Add project root to path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import Config
from src.pipeline import process_paper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

# --- Configuration ---

MODELS_DIR = Path(os.environ.get("MODELS_DIR", ROOT / "models"))
PAPERS_DIR = Path(os.environ.get("PAPERS_DIR", ROOT / "data" / "papers"))
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", ROOT / "results" / "benchmark"))
LOG_FILE = RESULTS_DIR / "benchmark_log.txt"
VALID_PAPERS_FILE = RESULTS_DIR / "valid_papers.json"
ERRORS_FILE = RESULTS_DIR / "errors.json"

MODELS = [
    # {"file": "gemma-3-12b-it-Q4_K_M.gguf",              "system_role": False},  # Excluded from benchmark scope
    {"file": "gemma-3-12b-it-iq2xs_v2.gguf",            "system_role": False},
    {"file": "gemma-3-12b-it-UD-IQ2_M.gguf",            "system_role": False},
    {"file": "Qwen2.5-7B-Instruct-IQ2_M.gguf",          "system_role": True},
    {"file": "DeepSeek-R1-Distill-Qwen-7B-IQ2_M.gguf",  "system_role": True},
    {"file": "gemma-4-E4B-it-UD-IQ2_M.gguf",            "system_role": False},
]

def _model_name(info: dict) -> str:
    """Derive display name from GGUF filename (strip extension)."""
    return info["file"].removesuffix(".gguf")

STRATEGIES = ["focused", "balanced", "exhaustive", "markers"]

SERVER_PORT = 8080
SERVER_CTX_FULL = 32768      # full paper without chunking
SERVER_CTX_SECTIONS = 16384  # sections_only: abstract+intro+conclusion + prompt overhead
PAPER_TIMEOUT = 600  # 10 min per paper


# --- Server management ---

def start_server(model_path: str, port: int = SERVER_PORT, ctx: int = SERVER_CTX_FULL) -> subprocess.Popen:
    """Start llama-server with the given model."""
    cmd = [
        "llama-server",
        "-m", str(model_path),
        "-c", str(ctx),
        "--port", str(port),
        "-ngl", "99",
        "-t", "10",
    ]
    logger.info(f"Starting server: {' '.join(cmd)}")
    server_log = RESULTS_DIR / "server.log"
    log_fh = open(server_log, "w")
    proc = subprocess.Popen(cmd, stdout=log_fh, stderr=log_fh)

    # Bypass proxy for local health checks
    no_proxy_session = requests.Session()
    no_proxy_session.trust_env = False

    for i in range(180):
        try:
            r = no_proxy_session.get(f"http://127.0.0.1:{port}/health", timeout=2)
            if r.status_code == 200:
                logger.info(f"Server ready after {i + 1}s")
                return proc
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(1)

    proc.kill()
    raise RuntimeError(f"Server failed to start within 180s: {model_path}")


def stop_server(proc: subprocess.Popen) -> None:
    """Gracefully stop llama-server."""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    # Close log file handle if attached to stdout
    if proc.stdout and not isinstance(proc.stdout, int) and hasattr(proc.stdout, 'close'):
        try:
            proc.stdout.close()
        except Exception:
            pass
    logger.info("Server stopped")


# --- Paper list management ---

def load_valid_papers() -> list[str] | None:
    """Load the fixed list of valid papers (set by first model run)."""
    if VALID_PAPERS_FILE.exists():
        with open(VALID_PAPERS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return None


def save_valid_papers(pdf_names: list[str]) -> None:
    """Save the list of papers that were successfully processed by all strategies."""
    with open(VALID_PAPERS_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(pdf_names), f, ensure_ascii=False, indent=2)
    logger.info(f"Saved {len(pdf_names)} valid papers to {VALID_PAPERS_FILE}")


def _save_errors(model_name: str, failed: dict[str, list[str]]) -> None:
    """Append error info to errors.json."""
    existing: dict = {}
    if ERRORS_FILE.exists():
        try:
            with open(ERRORS_FILE, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = {}

    existing[model_name] = failed
    with open(ERRORS_FILE, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    # Print error summary
    total_failed = set()
    for strat, names in failed.items():
        total_failed.update(names)
    if total_failed:
        logger.warning(f"Model {model_name}: {len(total_failed)} paper(s) failed: {sorted(total_failed)}")
    else:
        logger.info(f"Model {model_name}: all papers processed successfully!")


# --- Benchmark logic ---

def get_pdf_list(limit: int = 0) -> list[Path]:
    """Get sorted list of PDF files for benchmarking."""
    pdfs = sorted(PAPERS_DIR.glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"No PDF files in {PAPERS_DIR}. Run download_papers.py first.")
    if limit > 0:
        pdfs = pdfs[:limit]
    logger.info(f"Using {len(pdfs)} PDF file(s)")
    return pdfs


def result_path(model_name: str, strategy: str, pdf_path: Path) -> Path:
    """Path to individual result JSON: results/benchmark/{model}/{strategy}/{paper}.json"""
    return RESULTS_DIR / model_name / strategy / f"{pdf_path.stem}.json"


def is_already_processed(model_name: str, strategy: str, pdf_path: Path) -> bool:
    """Check if result already exists for this model+strategy+paper."""
    return result_path(model_name, strategy, pdf_path).exists()


def process_single_paper(
    pdf_path: Path, config: Config, timeout: int = PAPER_TIMEOUT, max_retries: int = 3,
) -> dict | None:
    """Process a single paper with timeout protection and retries."""
    for attempt in range(1, max_retries + 1):
        try:
            if hasattr(signal, "SIGALRM"):
                def timeout_handler(signum, frame):
                    raise TimeoutError(f"Processing exceeded {timeout}s")
                old_handler = signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(timeout)

            result = process_paper(str(pdf_path), config)

            if hasattr(signal, "SIGALRM"):
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

            return result
        except TimeoutError as e:
            logger.error(f"Timeout: {pdf_path.name} — {e}")
            return None
        except Exception as e:
            import traceback
            logger.error(
                f"Error processing {pdf_path.name} (attempt {attempt}/{max_retries}): {e}"
                f"\n{traceback.format_exc()}"
            )
            if attempt < max_retries:
                logger.info(f"Retrying {pdf_path.name} in 5s...")
                time.sleep(5)
            else:
                logger.error(f"Failed {pdf_path.name} after {max_retries} attempts")
    return None


def run_model_benchmark(
    model_info: dict,
    pdfs: list[Path],
    strategies: list[str],
    resume: bool = True,
    sections_only: bool = True,
) -> list[dict]:
    """Run benchmark for one model across all papers × all strategies.

    Server is started once per model. Strategies are iterated inside.

    Returns:
        List of aggregated metric dicts, one per strategy.
    """
    model_name = _model_name(model_info)
    model_path = MODELS_DIR / model_info["file"]

    if not model_path.exists():
        logger.error(f"Model file not found: {model_path}")
        return [{"model": model_name, "strategy": s, "error": "model file not found"} for s in strategies]

    # Start server once for this model (smaller context for sections_only = faster)
    ctx = SERVER_CTX_SECTIONS if sections_only else SERVER_CTX_FULL
    proc = start_server(str(model_path), port=SERVER_PORT, ctx=ctx)

    strategy_results = []
    failed_papers: dict[str, list[str]] = {}  # strategy -> [pdf_name, ...]

    try:
        for strategy in strategies:
            logger.info(f"\n--- {model_name} / {strategy} ---")
            strat_dir = RESULTS_DIR / model_name / strategy
            strat_dir.mkdir(parents=True, exist_ok=True)

            config = Config(
                server_url=f"http://127.0.0.1:{SERVER_PORT}",
                model_name=model_name,
                temperature=0.1,
                prompt_strategy=strategy,
                use_verification=True,
                no_chunking=True,  # entire paper as one piece
                sections_only=sections_only,
                supports_system_role=model_info.get("system_role", False),
            )

            metrics_list = []
            skipped = 0
            errors = 0
            strat_failed = []

            desc = f"[{model_name}/{strategy}]"
            pbar = tqdm(pdfs, desc=desc, unit="paper")

            for pdf_path in pbar:
                # Resume support
                if resume and is_already_processed(model_name, strategy, pdf_path):
                    rp = result_path(model_name, strategy, pdf_path)
                    try:
                        with open(rp, encoding="utf-8") as f:
                            existing = json.load(f)
                        metrics_list.append(existing.get("metrics", {}))
                    except Exception:
                        pass
                    skipped += 1
                    pbar.set_postfix(skip=skipped, err=errors)
                    continue

                pbar.set_postfix(current=pdf_path.stem[:25])
                result = process_single_paper(pdf_path, config)

                if result is None:
                    errors += 1
                    strat_failed.append(pdf_path.name)
                    pbar.set_postfix(skip=skipped, err=errors)
                    continue

                # Save individual result
                rp = result_path(model_name, strategy, pdf_path)
                with open(rp, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)

                metrics_list.append(result.get("metrics", {}))
                pbar.set_postfix(skip=skipped, err=errors)

            failed_papers[strategy] = strat_failed

            # Aggregate for this model+strategy
            agg = aggregate_metrics(model_name, strategy, metrics_list)
            agg["total_papers"] = len(pdfs)
            agg["processed"] = len(metrics_list)
            agg["skipped"] = skipped
            agg["errors"] = errors
            agg["failed"] = strat_failed
            strategy_results.append(agg)

    finally:
        stop_server(proc)

    # Save errors for this model
    _save_errors(model_name, failed_papers)

    return strategy_results


def aggregate_metrics(model_name: str, strategy: str, metrics_list: list[dict]) -> dict:
    """Compute average metrics for a model+strategy combination."""
    agg = {"model": model_name, "strategy": strategy}

    if not metrics_list:
        return agg

    keys = ["perplexity", "context_similarity", "avg_confidence", "problem_count"]
    for key in keys:
        values = [m[key] for m in metrics_list if m.get(key) is not None]
        if values:
            agg[f"avg_{key}"] = round(sum(values) / len(values), 4)
            agg[f"min_{key}"] = round(min(values), 4)
            agg[f"max_{key}"] = round(max(values), 4)

    # Collect processing times from saved results
    strat_dir = RESULTS_DIR / model_name / strategy
    times = []
    for f in sorted(strat_dir.glob("*.json")):
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
            t = data.get("metadata", {}).get("processing_time_sec")
            if t is not None:
                times.append(t)
        except Exception:
            pass
    if times:
        agg["avg_time_sec"] = round(sum(times) / len(times), 2)
        agg["total_time_sec"] = round(sum(times), 2)

    return agg


def save_summary(all_results: list[dict]) -> None:
    """Merge new results into summary.json (supports incremental runs)."""
    summary_path = RESULTS_DIR / "summary.json"

    # Load existing summary
    existing: list[dict] = []
    if summary_path.exists():
        try:
            with open(summary_path, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    # Build lookup of existing entries: (model, strategy) -> entry
    merged = {(r["model"], r["strategy"]): r for r in existing if "model" in r and "strategy" in r}

    # Upsert new results
    for r in all_results:
        key = (r.get("model"), r.get("strategy"))
        merged[key] = r

    final = list(merged.values())
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(final, f, ensure_ascii=False, indent=2)
    logger.info(f"Summary saved: {summary_path} ({len(final)} entries, {len(all_results)} updated)")

    # Print table
    W = 45  # model name column width
    total_w = W + 65
    print("\n" + "=" * total_w)
    print("BENCHMARK SUMMARY")
    print("=" * total_w)
    header = (
        f"{'Model':<{W}} {'Strategy':<12} {'PPL':>8} {'Sim':>8} "
        f"{'Probs':>7} {'Time':>8} {'Papers':>7}"
    )
    print(header)
    print("-" * total_w)
    for r in all_results:
        ppl = r.get("avg_perplexity")
        sim = r.get("avg_context_similarity")
        probs = r.get("avg_problem_count")
        time_s = r.get("avg_time_sec")
        print(
            f"{r.get('model', '?'):<{W}} "
            f"{r.get('strategy', '?'):<12} "
            f"{f'{ppl:.2f}' if ppl is not None else '-':>8} "
            f"{f'{sim:.3f}' if sim is not None else '-':>8} "
            f"{f'{probs:.1f}' if probs is not None else '-':>7} "
            f"{f'{time_s:.1f}s' if time_s is not None else '-':>8} "
            f"{r.get('processed', '?'):>7}"
        )
    print("=" * total_w)


def main():
    global PAPERS_DIR, SERVER_PORT

    parser = argparse.ArgumentParser(description="Benchmark LLM models × prompt strategies for problem extraction")
    parser.add_argument("--limit", type=int, default=0, help="Number of papers to process (0 = all)")
    parser.add_argument("--models", nargs="+", help="Filter models by substring (e.g. gemma Qwen2.5)")
    parser.add_argument("--strategies", nargs="+", choices=STRATEGIES, help="Specific strategies (default: all)")
    parser.add_argument("--no-resume", action="store_true", help="Re-process all papers")
    parser.add_argument("--full-text", action="store_true", help="Send full paper text (default: sections_only)")
    parser.add_argument("--papers-dir", type=str, default=None, help="Custom papers directory (default: data/papers)")
    parser.add_argument("--port", type=int, default=SERVER_PORT, help=f"llama-server port (default: {SERVER_PORT})")
    args = parser.parse_args()

    sections_only = not args.full_text

    SERVER_PORT = args.port

    # Override papers directory if specified
    if args.papers_dir:
        PAPERS_DIR = Path(args.papers_dir)
        logger.info(f"Using custom papers dir: {PAPERS_DIR}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # File logging
    file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logging.getLogger().addHandler(file_handler)

    logger.info("=" * 60)
    logger.info("BENCHMARK START")
    logger.info(f"Limit: {args.limit or 'all'}, Resume: {not args.no_resume}, sections_only: {sections_only}")

    all_pdfs = get_pdf_list(limit=args.limit)

    # Filter by valid_papers.json if it exists (ensures same papers across models)
    # Skip filter when using custom papers dir (e.g. Russian papers)
    if args.papers_dir:
        pdfs = all_pdfs
        logger.info(f"Custom papers dir — skipping valid_papers filter, using all {len(pdfs)} papers")
    else:
        valid = load_valid_papers()
        if valid:
            valid_set = set(valid)
            pdfs = [p for p in all_pdfs if p.name in valid_set]
            logger.info(f"Using {len(pdfs)} valid papers from {VALID_PAPERS_FILE} (out of {len(all_pdfs)} total)")
        else:
            pdfs = all_pdfs
            logger.info("No valid_papers.json yet — first model will create it")

    # Select models (match by substring in filename)
    if args.models:
        models_to_run = [
            m for m in MODELS
            if any(q.lower() in _model_name(m).lower() for q in args.models)
        ]
        if not models_to_run:
            print(f"No matching models. Available: {[_model_name(m) for m in MODELS]}")
            sys.exit(1)
    else:
        models_to_run = MODELS

    strategies_to_run = args.strategies or STRATEGIES

    logger.info(f"Models: {[_model_name(m) for m in models_to_run]}")
    logger.info(f"Strategies: {strategies_to_run}")
    logger.info(f"Papers: {len(pdfs)}")
    total_runs = len(models_to_run) * len(strategies_to_run) * len(pdfs)
    logger.info(f"Total runs: {total_runs} (models × strategies × papers)")

    all_results = []
    total_start = time.time()
    is_first_model = not args.papers_dir and not load_valid_papers()
    update_main_summary = not args.papers_dir

    for model_info in models_to_run:
        logger.info(f"\n{'=' * 50}")
        logger.info(f"MODEL: {_model_name(model_info)}")
        logger.info(f"{'=' * 50}")
        model_start = time.time()

        strategy_results = run_model_benchmark(
            model_info=model_info,
            pdfs=pdfs,
            strategies=strategies_to_run,
            resume=not args.no_resume,
            sections_only=sections_only,
        )

        model_elapsed = time.time() - model_start
        for r in strategy_results:
            r["model_time_sec"] = round(model_elapsed, 2)
        all_results.extend(strategy_results)

        # Save summary after each model for the main benchmark only. Custom
        # paper directories are used for targeted backfills and must not
        # overwrite aggregate statistics for the fixed benchmark corpus.
        if update_main_summary:
            save_summary(strategy_results)

        # After first model: save valid papers (processed by ALL strategies)
        if is_first_model:
            # Papers that failed in ANY strategy should be excluded
            all_failed = set()
            for r in strategy_results:
                all_failed.update(r.get("failed", []))
            valid_names = [p.name for p in pdfs if p.name not in all_failed]
            save_valid_papers(valid_names)
            # Filter pdfs for subsequent models
            valid_set = set(valid_names)
            pdfs = [p for p in pdfs if p.name in valid_set]
            is_first_model = False
            logger.info(f"Fixed paper set: {len(pdfs)} papers for remaining models")

    total_elapsed = time.time() - total_start
    logger.info(f"\nTotal benchmark time: {total_elapsed:.0f}s ({total_elapsed / 60:.1f}min)")

    if update_main_summary:
        save_summary(all_results)
    else:
        logger.info("Custom papers dir used; main summary.json was not updated")
    print(f"\nResults directory: {RESULTS_DIR}")


if __name__ == "__main__":
    main()
