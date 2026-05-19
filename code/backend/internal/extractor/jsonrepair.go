package extractor

import (
	"encoding/json"
	"log/slog"
	"regexp"
	"strings"
)

// ParseJSONResponse parses a JSON array of problem objects from raw LLM output.
// Uses an 8-step recovery pipeline to handle common LLM output issues.
func ParseJSONResponse(text string) []map[string]interface{} {
	// Step 1: Strip <think>...</think> blocks (DeepSeek R1 chain-of-thought).
	text = reThink.ReplaceAllString(text, "")
	text = strings.TrimSpace(text)

	// Step 2: Strip markdown code fences (```json ... ``` or ``` ... ```).
	text = reCodeFenceStart.ReplaceAllString(text, "")
	text = reCodeFenceEnd.ReplaceAllString(text, "")
	text = strings.TrimSpace(text)

	// Step 3: Fix doubled braces: {{ ... }} -> { ... }
	if strings.HasPrefix(text, "{{") && strings.HasSuffix(text, "}}") {
		text = strings.TrimSpace(text[1 : len(text)-1])
	}

	// Step 4: Try direct parse.
	if result := tryParseJSON(text); result != nil {
		return result
	}

	// Step 5: Repair common errors and retry.
	repaired := repairJSON(text)
	if result := tryParseJSON(repaired); result != nil {
		return result
	}

	// Step 6: Try to extract JSON array with regex.
	if loc := reJSONArray.FindStringIndex(repaired); loc != nil {
		fragment := repaired[loc[0]:loc[1]]
		if result := tryParseJSON(fragment); result != nil {
			return result
		}
		if result := tryParseJSON(repairJSON(fragment)); result != nil {
			return result
		}
	}

	// Step 7: Try to extract JSON object.
	if loc := reJSONObject.FindStringIndex(repaired); loc != nil {
		fragment := repaired[loc[0]:loc[1]]
		if result := tryParseJSONObject(fragment); result != nil {
			return result
		}
		if result := tryParseJSONObject(repairJSON(fragment)); result != nil {
			return result
		}
	}

	// Step 8: Extract individual {"problem": ...} objects (last resort).
	var objects []map[string]interface{}
	for _, match := range reProblemObject.FindAllString(repaired, -1) {
		var obj map[string]interface{}
		if err := json.Unmarshal([]byte(match), &obj); err == nil {
			objects = append(objects, obj)
		} else if err := json.Unmarshal([]byte(repairJSON(match)), &obj); err == nil {
			objects = append(objects, obj)
		}
	}
	if len(objects) > 0 {
		return objects
	}

	if len(text) > 0 {
		preview := text
		if len(preview) > 200 {
			preview = preview[:200] + "..."
		}
		slog.Warn("failed to parse JSON from LLM response", "preview", preview)
	}
	return nil
}

// tryParseJSON attempts to unmarshal text as a JSON array, an object with "problems" key,
// or a single object.
func tryParseJSON(text string) []map[string]interface{} {
	// Try as array.
	var arr []map[string]interface{}
	if err := json.Unmarshal([]byte(text), &arr); err == nil {
		return arr
	}

	// Try as object.
	var obj map[string]interface{}
	if err := json.Unmarshal([]byte(text), &obj); err == nil {
		if problems, ok := obj["problems"]; ok {
			if problemsJSON, err := json.Marshal(problems); err == nil {
				var arr2 []map[string]interface{}
				if err := json.Unmarshal(problemsJSON, &arr2); err == nil {
					return arr2
				}
			}
		}
		return []map[string]interface{}{obj}
	}

	return nil
}

// tryParseJSONObject attempts to unmarshal text as a JSON object and wraps it in a slice.
func tryParseJSONObject(text string) []map[string]interface{} {
	var obj map[string]interface{}
	if err := json.Unmarshal([]byte(text), &obj); err == nil {
		return []map[string]interface{}{obj}
	}
	return nil
}

// repairJSON fixes common JSON errors from LLM output.
func repairJSON(text string) string {
	// Trailing commas: ,] -> ] and ,} -> }
	text = reTrailingComma.ReplaceAllString(text, "$1")

	// Single quotes -> double quotes (only if text appears to use single quotes for keys).
	if strings.Contains(text, "'") {
		prefix := text
		if len(prefix) > 50 {
			prefix = prefix[:50]
		}
		if !strings.Contains(prefix, `"`) {
			text = strings.ReplaceAll(text, "'", `"`)
		}
	}

	// Unescaped newlines inside string values.
	text = reUnescapedNewline.ReplaceAllString(text, `$1 $2`)

	// Missing closing brackets — count { vs } and [ vs ].
	openBraces := strings.Count(text, "{") - strings.Count(text, "}")
	openBrackets := strings.Count(text, "[") - strings.Count(text, "]")
	if openBraces > 0 {
		text += strings.Repeat("}", openBraces)
	}
	if openBrackets > 0 {
		text += strings.Repeat("]", openBrackets)
	}

	// Control characters that break JSON.
	text = reControlChars.ReplaceAllString(text, " ")

	return text
}

// Pre-compiled regexps.
var (
	reThink           = regexp.MustCompile(`(?s)<think>.*?</think>`)
	reCodeFenceStart  = regexp.MustCompile("(?m)^```(?:json)?\\s*\n?")
	reCodeFenceEnd    = regexp.MustCompile("(?m)\n?```\\s*$")
	reJSONArray       = regexp.MustCompile(`(?s)\[.*\]`)
	reJSONObject      = regexp.MustCompile(`(?s)\{.*\}`)
	reProblemObject   = regexp.MustCompile(`\{[^{}]*"problem"[^{}]*\}`)
	reTrailingComma   = regexp.MustCompile(`(?m),\s*([}\]])`)
	reUnescapedNewline = regexp.MustCompile(`(?s)(": "[^"]*)\n([^"]*")`)
	reControlChars    = regexp.MustCompile("[\x00-\x08\x0b\x0c\x0e-\x1f]")
)
