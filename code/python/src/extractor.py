"""Module 3: LLM-based extraction of research problems."""

import json
import logging
import math
import re
import time

import requests

from .config import Config

logger = logging.getLogger(__name__)

## --- Prompt strategies --- ##

# Strategy 1: FOCUSED — extract only the ONE main research problem
PROMPT_FOCUSED = """You are an expert scientific analyst. Your task is to identify the single MAIN research problem from an academic publication.

A research problem is: a specific question, challenge, gap in knowledge, or contradiction that the authors aim to address.

Rules:
- Extract exactly ONE primary research problem — the central problem the entire paper is built around.
- Ignore sub-problems, background problems, and problems from related work.
- The problem should answer: "What specific gap/challenge does this paper address?"
- Formulate it as a clear, self-contained statement (1-3 sentences).

Return a JSON array with exactly one object:
{{"problem": "...", "evidence": "exact quote from text", "section": "...", "type": "primary"}}

If no clear research problem is found, return [].
Do NOT include any text outside the JSON array."""

# Strategy 2: BALANCED — main problem + up to 2 sub-problems
PROMPT_BALANCED = """You are an expert scientific analyst. Extract the key research problems from an academic publication.

A research problem is: a specific question, challenge, gap in knowledge, or contradiction that the authors aim to address.

Rules:
- Extract the ONE primary research problem first — the central problem of the paper.
- Then extract up to 2 secondary sub-problems directly addressed in the paper (NOT from related work).
- Do NOT extract background problems from prior work.
- Maximum 3 problems total. Quality over quantity.

For each problem provide:
{{"problem": "concise formulation (1-3 sentences)", "evidence": "exact quote", "section": "...", "type": "primary|secondary"}}

Return a JSON array. If no research problems are found, return [].
Do NOT include any text outside the JSON array."""

# Strategy 3: EXHAUSTIVE — extract all problems (original behavior)
PROMPT_EXHAUSTIVE = """You are an expert scientific analyst. Extract ALL research problems from an academic publication.

A research problem is: a specific question, challenge, gap in knowledge, or contradiction that the authors aim to address or investigate.

Research problems may be expressed:
- Explicitly: "the problem of...", "we address the challenge of...", "this work investigates..."
- Implicitly: through descriptions of limitations of existing approaches, identified gaps, or unmet needs.

For each research problem found, provide:
{{"problem": "concise formulation (1-3 sentences)", "evidence": "exact quote", "section": "...", "type": "primary|secondary|background"}}
- primary: the main problem the paper aims to solve
- secondary: a sub-problem or related problem addressed in the work
- background: a problem mentioned from prior work

Return a JSON array. If no research problems are found, return [].
Do NOT include any text outside the JSON array."""

# Strategy 4: MARKERS — Search → Extract → Verify via GAP indicators
PROMPT_MARKERS = """You are an expert scientific analyst. Your task is to find the Research Gap in an academic paper using a structured 3-step method.

## Step 1 — SEARCH
Scan the text for GAP indicator phrases. These signal that the author is pointing to a knowledge gap, limitation, or unresolved issue:
- Contrast markers: "however", "but", "although", "despite", "nevertheless", "yet", "while", "whereas"
- Limitation markers: "limitation", "limited", "insufficient", "inadequate", "fails to", "unable to"
- Uncertainty markers: "remains unclear", "poorly understood", "not well understood", "unknown", "uncertain"
- Gap markers: "gap", "lack of", "no prior work", "overlooked", "underexplored", "has not been"
- Need markers: "need for", "calls for", "required", "essential", "necessary"
- Russian equivalents: "однако", "тем не менее", "ограничение", "остаётся неясным", "пробел", "недостаточно изучен"

Find the sentence(s) containing these markers — they point to the Research Gap.

## Step 2 — EXTRACT
From the marker sentence and its surrounding context, formulate the Research Gap:
- What specific knowledge is missing or incomplete?
- What limitation of existing methods/theories does the author highlight?
- State the gap as a clear, self-contained statement (1-3 sentences).

## Step 3 — VERIFY
Select exactly ONE sentence from the original text that most directly states the gap. This is your evidence quote.

## What is NOT a research problem
- A description of what the paper DOES (method, approach, contribution) — this is a solution, not a problem.
- A general background statement ("Deep learning has been widely adopted...").
- Results or conclusions ("Our method achieves 95% accuracy...").
- Related work summaries without an explicit gap indication.

## Output
Return a JSON array with exactly one object — the single MAIN Research Gap:
{{"problem": "formulated gap (1-3 sentences)", "evidence": "exact quote from text with the marker", "section": "section name where found", "type": "primary", "marker": "the indicator word/phrase that signaled the gap"}}

If no clear Research Gap is found, return [].
Do NOT include any text outside the JSON array."""

PROMPT_STRATEGIES = {
    "focused": PROMPT_FOCUSED,
    "balanced": PROMPT_BALANCED,
    "exhaustive": PROMPT_EXHAUSTIVE,
    "markers": PROMPT_MARKERS,
}

# Consolidation prompt: pick the single best problem from multiple candidates
CONSOLIDATION_FOCUSED = """You are an expert scientific analyst. You have been given several candidate research problems extracted from different parts of the same academic paper.

Your task: select the ONE most important, central research problem of the entire paper.

Candidate problems:
{candidates}

Rules:
- Pick exactly ONE problem — the most central to the paper.
- Prefer problems from abstract/introduction sections.
- Prefer "primary" type over "secondary" or "background".
- Prefer higher-confidence, better-formulated problems.
- You may refine the wording to be more precise, but keep the core meaning.

Return a JSON array with exactly one object:
{{"problem": "...", "evidence": "exact quote from text", "section": "...", "type": "primary"}}

Do NOT include any text outside the JSON array."""

VERIFICATION_FOCUSED = """Review the extracted research problem from the paper text below.

Extracted problem:
{previous_results}

Paper text:
{text}

Check:
1. Is this truly the MAIN research problem of the paper, not a sub-problem or background?
2. Is the formulation accurate and self-contained?
3. Could a different problem be more central to this paper?

Return a JSON array with exactly one object — the corrected main research problem.
Do NOT include any text outside the JSON array."""

VERIFICATION_GENERAL = """Review the previously extracted research problems from the paper text below.

Previously extracted problems:
{previous_results}

Paper text:
{text}

Check:
1. Are any of the extracted items actually NOT research problems but methods, results, or conclusions?
2. Are the formulations accurate?
3. Are the type labels correct?

Return a corrected JSON array of research problems. Remove incorrect entries. Do NOT add new ones.
Do NOT include any text outside the JSON array."""


def extract_problems(
    text: str, section: str, config: Config,
) -> tuple[list[dict], list[float]]:
    """Extract research problems from a text chunk.

    Args:
        text: Input text chunk.
        section: Name of the source section.
        config: Pipeline configuration.

    Returns:
        Tuple of (list of extracted problem dicts, list of perplexity values).
    """
    system_prompt = PROMPT_STRATEGIES.get(config.prompt_strategy, PROMPT_FOCUSED)
    perplexities: list[float] = []

    # First pass: extraction
    raw_result, ppl = _call_llm(
        system=system_prompt,
        user=f"Extract research problems from this {section} section:\n\n{text}",
        config=config,
    )
    if ppl is not None:
        perplexities.append(ppl)

    problems = _parse_json_response(raw_result)

    # Set section for each problem
    for p in problems:
        if "section" not in p or not p["section"]:
            p["section"] = section

    # Optional verification pass
    if config.use_verification and problems:
        verified, ver_ppl = _verify_extraction(text, section, problems, config)
        if verified is not None:
            problems = verified
        if ver_ppl is not None:
            perplexities.append(ver_ppl)

    return problems, perplexities


def _verify_extraction(
    text: str, section: str, problems: list[dict], config: Config,
) -> tuple[list[dict] | None, float | None]:
    """Run verification pass to check completeness and correctness."""
    system_prompt = PROMPT_STRATEGIES.get(config.prompt_strategy, PROMPT_FOCUSED)

    verification_tmpl = (
        VERIFICATION_FOCUSED if config.prompt_strategy in ("focused", "markers")
        else VERIFICATION_GENERAL
    )

    prompt = verification_tmpl.format(
        previous_results=json.dumps(problems, ensure_ascii=False, indent=2),
        text=text[:3000],
    )

    raw_result, ppl = _call_llm(
        system=system_prompt,
        user=prompt,
        config=config,
    )

    verified = _parse_json_response(raw_result)
    return (verified if verified else None), ppl


def consolidate_focused(
    problems: list[dict], config: Config,
) -> tuple[list[dict], float | None]:
    """For 'focused' strategy: if multiple problems found across chunks, ask LLM to pick one.

    Args:
        problems: All extracted problems from all chunks.
        config: Pipeline configuration.

    Returns:
        Tuple of (list with one problem, perplexity or None).
    """
    if len(problems) <= 1:
        return problems, None

    candidates_json = json.dumps(problems, ensure_ascii=False, indent=2)
    prompt = CONSOLIDATION_FOCUSED.format(candidates=candidates_json)

    logger.info(f"Consolidating {len(problems)} problems into 1 (focused strategy)")

    raw, ppl = _call_llm(
        system="You are an expert scientific analyst. Select the single most important research problem.",
        user=prompt,
        config=config,
    )

    result = _parse_json_response(raw)
    if result:
        return result[:1], ppl

    # Fallback: return highest-confidence problem or first one
    logger.warning("Consolidation failed, falling back to first problem")
    return problems[:1], ppl


_logprobs_supported: bool | None = None  # cached after first attempt


def _call_llm(system: str, user: str, config: Config) -> tuple[str, float | None]:
    """Call the LLM server API.

    Args:
        system: System prompt.
        user: User message.
        config: Pipeline configuration.

    Returns:
        Tuple of (raw response text, perplexity or None).
    """
    global _logprobs_supported

    url = f"{config.server_url}/v1/chat/completions"

    # Build messages based on model's system role support
    if config.supports_system_role:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
    else:
        # Gemma 3 does not support "system" role — prepend to user message
        messages = [{"role": "user", "content": system + "\n\n" + user}]

    payload = {
        "model": config.model_name,
        "messages": messages,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "top_p": config.top_p,
    }

    # Request logprobs if supported (auto-detect on first call)
    if _logprobs_supported is not False:
        payload["logprobs"] = True
        payload["top_logprobs"] = 1

    start = time.time()
    try:
        resp = requests.post(url, json=payload, timeout=300)

        # If server rejects logprobs, retry without them
        if resp.status_code == 400 and _logprobs_supported is None:
            logger.info("Server rejected logprobs request, retrying without logprobs")
            _logprobs_supported = False
            payload.pop("logprobs", None)
            payload.pop("top_logprobs", None)
            resp = requests.post(url, json=payload, timeout=300)

        if resp.status_code == 400:
            body = resp.text[:300]
            logger.error(f"LLM 400 error: {body}")

        resp.raise_for_status()
    except requests.ConnectionError:
        raise ConnectionError(
            f"Cannot connect to LLM server at {config.server_url}. "
            "Make sure llama-server is running."
        )
    except requests.Timeout:
        raise TimeoutError("LLM server request timed out (300s).")

    elapsed = time.time() - start
    logger.debug(f"LLM call took {elapsed:.1f}s")

    # Mark logprobs as supported on first successful response with them
    if _logprobs_supported is None:
        _logprobs_supported = True

    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    # Guard: llama-server may return content as dict/list in edge cases
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False)

    # Compute perplexity from logprobs
    perplexity = _compute_perplexity(data)

    return content, perplexity


def _compute_perplexity(data: dict) -> float | None:
    """Compute perplexity from logprobs in LLM response.

    PPL = exp(-mean(logprobs))
    """
    try:
        logprobs_content = data["choices"][0].get("logprobs", {}).get("content", [])
        if not logprobs_content:
            return None

        log_probs = [
            token_info["logprob"]
            for token_info in logprobs_content
            if "logprob" in token_info
        ]

        if not log_probs:
            return None

        avg_logprob = sum(log_probs) / len(log_probs)
        return math.exp(-avg_logprob)
    except (KeyError, TypeError, IndexError):
        return None


def _repair_json(text: str) -> str:
    """Attempt to repair common JSON errors from LLM output.

    Handles:
    - Trailing commas before ] or }
    - Unescaped newlines inside strings
    - Single quotes instead of double quotes
    - Missing closing brackets
    - Unescaped control characters
    """
    # Trailing commas: ,] → ] and ,} → }
    text = re.sub(r",\s*([}\]])", r"\1", text)

    # Single quotes → double quotes (careful with apostrophes)
    # Only if the text doesn't parse and uses single quotes for keys
    if "'" in text and '"' not in text[:50]:
        text = text.replace("'", '"')

    # Unescaped newlines inside string values
    text = re.sub(r'(?<=": ")([^"]*)\n([^"]*")', r'\1 \2', text)

    # Missing closing bracket — count { vs } and [ vs ]
    open_braces = text.count("{") - text.count("}")
    open_brackets = text.count("[") - text.count("]")
    if open_braces > 0:
        text += "}" * open_braces
    if open_brackets > 0:
        text += "]" * open_brackets

    # Control characters that break JSON
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ', text)

    return text


def _parse_json_response(text: str) -> list[dict]:
    """Parse JSON array from LLM response with 8-step recovery.

    Steps:
    1. Strip <think> blocks (DeepSeek R1)
    2. Strip markdown code fences
    3. Fix doubled braces
    4. Direct JSON parse
    5. Repair common errors and retry
    6. Extract JSON array via regex
    7. Extract JSON object via regex
    8. Extract individual objects via regex
    """
    # Step 1: Strip DeepSeek R1 chain-of-thought blocks
    text = re.sub(r"<think>[\s\S]*?</think>", "", text).strip()

    # Step 2: Strip markdown code fences (```json ... ``` or ``` ... ```)
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    text = text.strip()

    # Step 3: Fix doubled braces: {{ ... }} → { ... }
    if text.startswith("{{") and text.endswith("}}"):
        text = text[1:-1].strip()

    # Step 4: Try direct parse
    try:
        result = json.loads(text)
        if isinstance(result, list):
            return result
        if isinstance(result, dict) and "problems" in result:
            return result["problems"]
        return [result] if isinstance(result, dict) else []
    except json.JSONDecodeError:
        pass

    # Step 5: Repair common errors and retry
    repaired = _repair_json(text)
    try:
        result = json.loads(repaired)
        if isinstance(result, list):
            return result
        if isinstance(result, dict) and "problems" in result:
            return result["problems"]
        return [result] if isinstance(result, dict) else []
    except json.JSONDecodeError:
        pass

    # Step 6: Try to extract JSON array with regex
    match = re.search(r"\[[\s\S]*\]", repaired)
    if match:
        try:
            result = json.loads(match.group())
            if isinstance(result, list):
                return result
        except json.JSONDecodeError:
            # Try repair on extracted fragment
            try:
                result = json.loads(_repair_json(match.group()))
                if isinstance(result, list):
                    return result
            except json.JSONDecodeError:
                pass

    # Step 7: Try to extract JSON object
    match = re.search(r"\{[\s\S]*\}", repaired)
    if match:
        try:
            result = json.loads(match.group())
            if isinstance(result, dict):
                return [result]
        except json.JSONDecodeError:
            try:
                result = json.loads(_repair_json(match.group()))
                if isinstance(result, dict):
                    return [result]
            except json.JSONDecodeError:
                pass

    # Step 8: Extract individual JSON objects (last resort)
    objects = []
    for m in re.finditer(r'\{[^{}]*"problem"[^{}]*\}', repaired):
        try:
            obj = json.loads(m.group())
            objects.append(obj)
        except json.JSONDecodeError:
            try:
                obj = json.loads(_repair_json(m.group()))
                objects.append(obj)
            except json.JSONDecodeError:
                pass
    if objects:
        return objects

    logger.warning(f"Failed to parse JSON from LLM response: {text[:200]}...")
    return []
