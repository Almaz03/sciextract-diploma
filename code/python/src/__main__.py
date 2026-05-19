"""CLI entry point: python -m src <command> [args]"""

import argparse
import json
import logging
import sys

from .config import Config
from .pipeline import evaluate, process_batch, process_paper


def main():
    parser = argparse.ArgumentParser(
        prog="research-problem-extractor",
        description="Extract research problems from scientific publications using a local LLM.",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable verbose logging"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- extract ---
    extract_parser = subparsers.add_parser("extract", help="Extract problems from PDF(s)")
    extract_parser.add_argument("input", help="PDF file or directory of PDFs")
    extract_parser.add_argument("-o", "--output", required=True, help="Output JSON file or directory")
    extract_parser.add_argument("--batch", action="store_true", help="Process directory of PDFs")
    extract_parser.add_argument("--server", default="http://localhost:8080", help="LLM server URL")
    extract_parser.add_argument("--model", default="gemma-3-12b", help="Model name")
    extract_parser.add_argument("--temperature", type=float, default=0.1)
    extract_parser.add_argument("--no-verify", action="store_true", help="Disable verification pass")
    extract_parser.add_argument(
        "--strategy", choices=["focused", "balanced", "exhaustive"],
        default="focused", help="Prompt strategy (default: focused — 1 main problem)"
    )
    extract_parser.add_argument("--format", choices=["json", "csv"], default="json")

    # --- evaluate ---
    eval_parser = subparsers.add_parser("evaluate", help="Evaluate against ground truth")
    eval_parser.add_argument("results", help="Results JSON file")
    eval_parser.add_argument("--ground-truth", required=True, help="Ground truth JSON file")
    eval_parser.add_argument("--threshold", type=float, default=0.75, help="Similarity threshold")

    args = parser.parse_args()

    # Setup logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.command == "extract":
        config = Config(
            server_url=args.server,
            model_name=args.model,
            temperature=args.temperature,
            use_verification=not args.no_verify,
            prompt_strategy=args.strategy,
        )

        if args.batch:
            results = process_batch(args.input, args.output, config)
            print(f"\nProcessed {len(results)} file(s). Results saved to {args.output}/")
        else:
            result = process_paper(args.input, config)

            if args.format == "csv":
                _save_csv(result, args.output)
            else:
                with open(args.output, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)

            n = len(result["problems"])
            t = result["metadata"]["processing_time_sec"]
            print(f"\nExtracted {n} problem(s) in {t:.1f}s → {args.output}")

    elif args.command == "evaluate":
        metrics = evaluate(args.results, args.ground_truth, args.threshold)
        print("\n=== Evaluation Results ===")
        print(f"Precision: {metrics['precision']:.4f}")
        print(f"Recall:    {metrics['recall']:.4f}")
        print(f"F1:        {metrics['f1']:.4f}")
        print(f"TP: {metrics['true_positives']}, "
              f"FP: {metrics['false_positives']}, "
              f"FN: {metrics['false_negatives']}")


def _save_csv(result: dict, output_path: str):
    """Save results as CSV."""
    import csv

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "type", "problem", "evidence", "section", "confidence"])
        for p in result["problems"]:
            writer.writerow([
                p.get("id", ""),
                p.get("type", ""),
                p.get("problem", ""),
                p.get("evidence", ""),
                p.get("section", ""),
                p.get("confidence", ""),
            ])


if __name__ == "__main__":
    main()
