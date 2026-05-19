#!/usr/bin/env python3
"""Download scientific papers from arXiv for benchmarking.

Usage:
    python scripts/download_papers.py              # Download 100 papers
    python scripts/download_papers.py --count 10   # Download 10 papers
    python scripts/download_papers.py --resume      # Skip already downloaded
"""

import argparse
import json
import logging
import time
from pathlib import Path

import arxiv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
PAPERS_DIR = ROOT / "data" / "papers"
METADATA_FILE = ROOT / "data" / "papers_metadata.json"

# Search queries targeting NLP / text mining / information extraction
QUERIES = [
    "cat:cs.CL AND (information extraction OR problem identification)",
    "cat:cs.CL AND (text mining OR knowledge extraction)",
    "cat:cs.AI AND (scientific text analysis OR NLP pipeline)",
    "cat:cs.CL AND (research problem OR gap identification)",
    "cat:cs.IR AND (document analysis OR scholarly mining)",
]

MIN_YEAR = 2018


def load_existing_metadata() -> dict:
    """Load previously saved metadata (for resume support)."""
    if METADATA_FILE.exists():
        with open(METADATA_FILE, encoding="utf-8") as f:
            entries = json.load(f)
        return {e["arxiv_id"]: e for e in entries}
    return {}


def save_metadata(metadata: dict) -> None:
    """Save metadata dict to JSON."""
    METADATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    entries = list(metadata.values())
    with open(METADATA_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)


def fetch_papers(target_count: int, resume: bool = True) -> list[dict]:
    """Fetch papers from arXiv API.

    Args:
        target_count: Total number of papers to collect.
        resume: If True, skip already-downloaded papers.

    Returns:
        List of metadata dicts for downloaded papers.
    """
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    existing = load_existing_metadata() if resume else {}
    downloaded = len(existing)

    if downloaded >= target_count:
        logger.info(f"Already have {downloaded}/{target_count} papers — nothing to do.")
        return list(existing.values())

    remaining = target_count - downloaded
    per_query = remaining // len(QUERIES) + 1
    seen_ids: set[str] = set(existing.keys())

    client = arxiv.Client(
        page_size=50,
        delay_seconds=3.0,
        num_retries=3,
    )

    new_entries: list[dict] = []

    for query in QUERIES:
        if len(new_entries) >= remaining:
            break

        logger.info(f"Query: {query} (fetching up to {per_query})")
        search = arxiv.Search(
            query=query,
            max_results=per_query * 2,  # fetch extra to compensate for filters
            sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Descending,
        )

        for result in client.results(search):
            if len(new_entries) >= remaining:
                break

            arxiv_id = result.entry_id.split("/abs/")[-1]
            # Deduplicate
            if arxiv_id in seen_ids:
                continue

            # Year filter
            year = result.published.year
            if year < MIN_YEAR:
                continue

            # Download PDF
            pdf_filename = f"{arxiv_id.replace('/', '_')}.pdf"
            pdf_path = PAPERS_DIR / pdf_filename

            if pdf_path.exists() and resume:
                logger.info(f"  [skip] {pdf_filename} already exists")
            else:
                try:
                    result.download_pdf(dirpath=str(PAPERS_DIR), filename=pdf_filename)
                    logger.info(f"  [OK] {pdf_filename} ({result.title[:60]}...)")
                    time.sleep(1)  # be polite to arXiv
                except Exception as e:
                    logger.warning(f"  [FAIL] {arxiv_id}: {e}")
                    continue

            entry = {
                "arxiv_id": arxiv_id,
                "title": result.title,
                "authors": [a.name for a in result.authors[:5]],
                "year": year,
                "categories": result.categories,
                "pdf_file": pdf_filename,
            }
            new_entries.append(entry)
            seen_ids.add(arxiv_id)
            existing[arxiv_id] = entry

    save_metadata(existing)
    total = len(existing)
    logger.info(f"Done: {len(new_entries)} new + {downloaded} existing = {total} total papers")
    return list(existing.values())


def main():
    parser = argparse.ArgumentParser(description="Download papers from arXiv for benchmarking")
    parser.add_argument("--count", type=int, default=100, help="Number of papers to download (default: 100)")
    parser.add_argument("--no-resume", action="store_true", help="Re-download all papers from scratch")
    args = parser.parse_args()

    papers = fetch_papers(target_count=args.count, resume=not args.no_resume)
    print(f"\nTotal papers available: {len(papers)}")
    print(f"PDF directory: {PAPERS_DIR}")
    print(f"Metadata: {METADATA_FILE}")


if __name__ == "__main__":
    main()
