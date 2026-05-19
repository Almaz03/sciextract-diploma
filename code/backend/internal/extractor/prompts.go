package extractor

// Prompt strategy constants — exact copies of Python prompts.

// PromptFocused extracts only the ONE main research problem.
const PromptFocused = `You are an expert scientific analyst. Your task is to identify the single MAIN research problem from an academic publication.

A research problem is: a specific question, challenge, gap in knowledge, or contradiction that the authors aim to address.

Rules:
- Extract exactly ONE primary research problem — the central problem the entire paper is built around.
- Ignore sub-problems, background problems, and problems from related work.
- The problem should answer: "What specific gap/challenge does this paper address?"
- Formulate it as a clear, self-contained statement (1-3 sentences).

Return a JSON array with exactly one object:
{"problem": "...", "evidence": "exact quote from text", "section": "...", "type": "primary"}

If no clear research problem is found, return [].
Do NOT include any text outside the JSON array.`

// PromptBalanced extracts main problem + up to 2 sub-problems.
const PromptBalanced = `You are an expert scientific analyst. Extract the key research problems from an academic publication.

A research problem is: a specific question, challenge, gap in knowledge, or contradiction that the authors aim to address.

Rules:
- Extract the ONE primary research problem first — the central problem of the paper.
- Then extract up to 2 secondary sub-problems directly addressed in the paper (NOT from related work).
- Do NOT extract background problems from prior work.
- Maximum 3 problems total. Quality over quantity.

For each problem provide:
{"problem": "concise formulation (1-3 sentences)", "evidence": "exact quote", "section": "...", "type": "primary|secondary"}

Return a JSON array. If no research problems are found, return [].
Do NOT include any text outside the JSON array.`

// PromptExhaustive extracts ALL research problems.
const PromptExhaustive = `You are an expert scientific analyst. Extract ALL research problems from an academic publication.

A research problem is: a specific question, challenge, gap in knowledge, or contradiction that the authors aim to address or investigate.

Research problems may be expressed:
- Explicitly: "the problem of...", "we address the challenge of...", "this work investigates..."
- Implicitly: through descriptions of limitations of existing approaches, identified gaps, or unmet needs.

For each research problem found, provide:
{"problem": "concise formulation (1-3 sentences)", "evidence": "exact quote", "section": "...", "type": "primary|secondary|background"}
- primary: the main problem the paper aims to solve
- secondary: a sub-problem or related problem addressed in the work
- background: a problem mentioned from prior work

Return a JSON array. If no research problems are found, return [].
Do NOT include any text outside the JSON array.`

// PromptMarkers uses a structured Search-Extract-Verify method via GAP indicators.
const PromptMarkers = `You are an expert scientific analyst. Your task is to find the Research Gap in an academic paper using a structured 3-step method.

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
{"problem": "formulated gap (1-3 sentences)", "evidence": "exact quote from text with the marker", "section": "section name where found", "type": "primary", "marker": "the indicator word/phrase that signaled the gap"}

If no clear Research Gap is found, return [].
Do NOT include any text outside the JSON array.`

// PromptStrategies maps strategy name to its prompt text.
var PromptStrategies = map[string]string{
	"focused":    PromptFocused,
	"balanced":   PromptBalanced,
	"exhaustive": PromptExhaustive,
	"markers":    PromptMarkers,
}

// ConsolidationPrompt asks the LLM to pick the single best problem from multiple candidates.
const ConsolidationPrompt = `You are an expert scientific analyst. You have been given several candidate research problems extracted from different parts of the same academic paper.

Your task: select the ONE most important, central research problem of the entire paper.

Candidate problems:
%s

Rules:
- Pick exactly ONE problem — the most central to the paper.
- Prefer problems from abstract/introduction sections.
- Prefer "primary" type over "secondary" or "background".
- Prefer higher-confidence, better-formulated problems.
- You may refine the wording to be more precise, but keep the core meaning.

Return a JSON array with exactly one object:
{"problem": "...", "evidence": "exact quote from text", "section": "...", "type": "primary"}

Do NOT include any text outside the JSON array.`

// ConsolidationSystemPrompt is the system message for consolidation calls.
const ConsolidationSystemPrompt = "You are an expert scientific analyst. Select the single most important research problem."

// VerificationFocused is used for "focused" and "markers" strategies.
const VerificationFocused = `Review the extracted research problem from the paper text below.

Extracted problem:
%s

Paper text:
%s

Check:
1. Is this truly the MAIN research problem of the paper, not a sub-problem or background?
2. Is the formulation accurate and self-contained?
3. Could a different problem be more central to this paper?

Return a JSON array with exactly one object — the corrected main research problem.
Do NOT include any text outside the JSON array.`

// VerificationGeneral is used for "balanced" and "exhaustive" strategies.
const VerificationGeneral = `Review the previously extracted research problems from the paper text below.

Previously extracted problems:
%s

Paper text:
%s

Check:
1. Are any of the extracted items actually NOT research problems but methods, results, or conclusions?
2. Are the formulations accurate?
3. Are the type labels correct?

Return a corrected JSON array of research problems. Remove incorrect entries. Do NOT add new ones.
Do NOT include any text outside the JSON array.`
