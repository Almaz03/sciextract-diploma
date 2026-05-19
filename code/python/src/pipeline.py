"""Main pipeline: orchestrates PDF parsing → chunking → extraction → postprocessing."""

import json
import logging
import time
from pathlib import Path

import numpy as np

from .chunker import chunk_document_sections
from .config import Config
from .extractor import extract_problems, consolidate_focused
from .pdf_parser import ParsedDocument, parse_pdf
from .postprocessor import deduplicate, structure_output, _get_embedding_model

logger = logging.getLogger(__name__)


def _compute_context_similarity(
    chunks: list, problems: list[dict], config: Config,
) -> float | None:
    """Compute cosine similarity between source text and extracted problems.

    Strategy: compare each problem formulation against:
    1. Its own evidence quote (if present) — direct grounding check
    2. Individual sentences from source chunks — fine-grained matching

    This avoids the "needle vs haystack" problem of comparing short problem
    statements against entire multi-page chunks.
    """
    if not problems or not chunks:
        return None

    problem_texts = [p.get("problem", "") for p in problems if p.get("problem")]
    if not problem_texts:
        return None

    # Build reference sentences: evidence quotes + source text sentences
    reference_texts: list[str] = []

    # 1. Evidence quotes — strongest grounding signal
    for p in problems:
        ev = p.get("evidence", "").strip()
        if ev and len(ev) > 20:
            reference_texts.append(ev)

    # 2. Split chunks into sentences for fine-grained matching
    import re
    for chunk in chunks:
        text = chunk.text.strip()
        if not text:
            continue
        sentences = re.split(r'(?<=[.!?])\s+', text)
        for s in sentences:
            s = s.strip()
            if 30 < len(s) < 500:  # skip too short/long fragments
                reference_texts.append(s)

    if not reference_texts:
        return None

    # Cap at 200 sentences to keep computation fast
    if len(reference_texts) > 200:
        reference_texts = reference_texts[:200]

    try:
        model = _get_embedding_model(config.embedding_model)
        ref_embeddings = model.encode(reference_texts, normalize_embeddings=True)
        problem_embeddings = model.encode(problem_texts, normalize_embeddings=True)

        # Similarity matrix: [n_problems x n_references]
        sim_matrix = problem_embeddings @ ref_embeddings.T

        # Max similarity per problem (best matching sentence), then average
        max_per_problem = np.max(sim_matrix, axis=1)
        return float(np.mean(max_per_problem))
    except Exception as e:
        logger.warning(f"Failed to compute context similarity: {e}")
        return None


def process_paper(filepath: str, config: Config | None = None) -> dict:
    """Process a single PDF paper and extract research problems.

    Args:
        filepath: Path to the PDF file.
        config: Pipeline configuration (uses defaults if None).

    Returns:
        Structured output dictionary with extracted problems.
    """
    if config is None:
        config = Config()

    start_time = time.time()
    logger.info(f"Processing: {filepath}")

    # Step 1: Parse PDF
    doc = parse_pdf(filepath)
    logger.info(
        f"Parsed: {doc.num_pages} pages, {len(doc.sections)} sections, "
        f"title='{doc.title[:60]}...'"
    )

    # Step 2a: Filter sections if sections_only mode
    if config.sections_only:
        target = {t.lower() for t in config.target_sections}
        # Keep only first occurrence of each target section (avoid duplicates)
        seen: set[str] = set()
        sections = []
        for s in doc.sections:
            name = s.name.lower()
            if name in target and name not in seen:
                sections.append(s)
                seen.add(name)
        if sections:
            logger.info(
                f"sections_only: kept {len(sections)}/{len(doc.sections)} sections "
                f"({[s.name for s in sections]})"
            )
        else:
            # Fallback: no target sections found (e.g. parser returned "full_text")
            sections = doc.sections
            logger.warning(
                f"sections_only: no target sections found among "
                f"{[s.name for s in doc.sections]}, using all sections"
            )
    else:
        sections = doc.sections

    # Step 2b: Chunk sections (or merge all into one)
    if config.no_chunking:
        from .chunker import Chunk
        full_text = "\n\n".join(s.text for s in sections if s.text.strip())
        chunks = [Chunk(text=full_text, section="full_document", index=0, total=1)]
    else:
        chunks = chunk_document_sections(sections, config)
    logger.info(f"Created {len(chunks)} chunk(s)")

    # Step 3: Extract problems from each chunk
    all_problems = []
    all_perplexities: list[float] = []
    for chunk in chunks:
        problems, perplexities = extract_problems(chunk.text, chunk.section, config)
        all_problems.extend(problems)
        all_perplexities.extend(perplexities)
        logger.info(
            f"Chunk {chunk.index + 1}/{chunk.total} ({chunk.section}): "
            f"found {len(problems)} problem(s)"
        )

    # Step 4: Postprocess — deduplicate
    deduped = deduplicate(all_problems, config)
    logger.info(
        f"Total: {len(all_problems)} raw → {len(deduped)} after dedup"
    )

    # Step 4b: For single-problem strategies — consolidate to exactly 1 problem
    if config.prompt_strategy in ("focused", "markers") and len(deduped) > 1:
        deduped, cons_ppl = consolidate_focused(deduped, config)
        if cons_ppl is not None:
            all_perplexities.append(cons_ppl)
        logger.info(f"Consolidated to {len(deduped)} problem (focused)")

    # Step 4c: Compute quality metrics
    avg_perplexity = (
        sum(all_perplexities) / len(all_perplexities)
        if all_perplexities
        else None
    )

    context_similarity = _compute_context_similarity(chunks, deduped, config)

    # Step 5: Structure output
    elapsed = time.time() - start_time
    result = structure_output(
        problems=deduped,
        filename=str(filepath),
        title=doc.title,
        authors=doc.authors,
        model_name=config.model_name,
        processing_time=elapsed,
        chunks_processed=len(chunks),
        perplexity=avg_perplexity,
        context_similarity=context_similarity,
    )

    logger.info(f"Done in {elapsed:.1f}s: {len(deduped)} problem(s) extracted")
    return result


def process_batch(
    input_path: str, output_path: str, config: Config | None = None
) -> list[dict]:
    """Process multiple PDFs from a directory.

    Args:
        input_path: Directory containing PDF files.
        output_path: Directory for output JSON files.
        config: Pipeline configuration.

    Returns:
        List of structured output dictionaries.
    """
    if config is None:
        config = Config()

    input_dir = Path(input_path)
    output_dir = Path(output_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    pdf_files = sorted(input_dir.glob("*.pdf"))
    if not pdf_files:
        logger.warning(f"No PDF files found in {input_dir}")
        return []

    logger.info(f"Found {len(pdf_files)} PDF file(s)")
    results = []

    for pdf_file in pdf_files:
        try:
            result = process_paper(str(pdf_file), config)
            results.append(result)

            # Save individual result
            out_file = output_dir / f"{pdf_file.stem}.json"
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved: {out_file}")

        except Exception as e:
            logger.error(f"Error processing {pdf_file}: {e}")
            continue

    return results


def evaluate(
    results_path: str, ground_truth_path: str, threshold: float = 0.75
) -> dict:
    """Evaluate extraction results against ground truth.

    Args:
        results_path: Path to results JSON file.
        ground_truth_path: Path to ground truth JSON file.
        threshold: Cosine similarity threshold for matching.

    Returns:
        Dictionary with Precision, Recall, F1 metrics.
    """
    from sentence_transformers import SentenceTransformer
    import numpy as np

    with open(results_path, encoding="utf-8") as f:
        results = json.load(f)
    with open(ground_truth_path, encoding="utf-8") as f:
        ground_truth = json.load(f)

    model = SentenceTransformer("all-MiniLM-L6-v2")

    # Handle both single result and batch
    if isinstance(results, dict):
        results = [results]
    if isinstance(ground_truth, dict):
        ground_truth = [ground_truth]

    total_tp = 0
    total_fp = 0
    total_fn = 0

    for res, gt in zip(results, ground_truth):
        pred_texts = [p["problem"] for p in res.get("problems", [])]
        gt_texts = [p["problem"] for p in gt.get("problems", [])]

        if not pred_texts and not gt_texts:
            continue
        if not pred_texts:
            total_fn += len(gt_texts)
            continue
        if not gt_texts:
            total_fp += len(pred_texts)
            continue

        pred_emb = model.encode(pred_texts, normalize_embeddings=True)
        gt_emb = model.encode(gt_texts, normalize_embeddings=True)
        sim_matrix = pred_emb @ gt_emb.T

        # Match predictions to ground truth (greedy)
        matched_gt = set()
        tp = 0
        for i in range(len(pred_texts)):
            best_j = int(np.argmax(sim_matrix[i]))
            if sim_matrix[i][best_j] >= threshold and best_j not in matched_gt:
                tp += 1
                matched_gt.add(best_j)

        total_tp += tp
        total_fp += len(pred_texts) - tp
        total_fn += len(gt_texts) - len(matched_gt)

    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "true_positives": total_tp,
        "false_positives": total_fp,
        "false_negatives": total_fn,
    }
