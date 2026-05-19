package extractor

import (
	"encoding/json"
	"testing"
)

func TestParseJSONResponse_ValidArray(t *testing.T) {
	input := `[{"problem": "test problem", "evidence": "test evidence", "section": "intro", "type": "primary"}]`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "test problem" {
		t.Errorf("expected 'test problem', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_ObjectWithProblemsKey(t *testing.T) {
	input := `{"problems": [{"problem": "gap in NLP", "evidence": "quote", "section": "intro", "type": "primary"}]}`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "gap in NLP" {
		t.Errorf("expected 'gap in NLP', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_SingleObject(t *testing.T) {
	input := `{"problem": "single problem", "evidence": "quote", "section": "abstract", "type": "primary"}`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "single problem" {
		t.Errorf("expected 'single problem', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_MarkdownFenced(t *testing.T) {
	input := "```json\n[{\"problem\": \"fenced problem\", \"evidence\": \"q\", \"section\": \"s\", \"type\": \"primary\"}]\n```"
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "fenced problem" {
		t.Errorf("expected 'fenced problem', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_ThinkBlocks(t *testing.T) {
	input := `<think>Let me analyze this carefully...</think>[{"problem": "after think", "evidence": "e", "section": "s", "type": "primary"}]`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "after think" {
		t.Errorf("expected 'after think', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_TrailingCommas(t *testing.T) {
	input := `[{"problem": "trailing comma", "evidence": "e", "section": "s", "type": "primary",}]`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "trailing comma" {
		t.Errorf("expected 'trailing comma', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_SingleQuotes(t *testing.T) {
	input := `[{'problem': 'single quotes', 'evidence': 'e', 'section': 's', 'type': 'primary'}]`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "single quotes" {
		t.Errorf("expected 'single quotes', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_DoubledBraces(t *testing.T) {
	input := `{{"problem": "doubled braces", "evidence": "e", "section": "s", "type": "primary"}}`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "doubled braces" {
		t.Errorf("expected 'doubled braces', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_MissingClosingBracket(t *testing.T) {
	input := `[{"problem": "missing bracket", "evidence": "e", "section": "s", "type": "primary"}`
	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "missing bracket" {
		t.Errorf("expected 'missing bracket', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_MixedValidInvalid(t *testing.T) {
	input := `[{"problem": "valid one", "evidence": "e1", "section": "s1", "type": "primary"}, INVALID_GARBAGE]`
	// Should fall through to step 8 and extract individual objects.
	result := ParseJSONResponse(input)
	if len(result) < 1 {
		t.Fatalf("expected at least 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "valid one" {
		t.Errorf("expected 'valid one', got %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_CompletelyBroken(t *testing.T) {
	input := "This is completely broken text with no JSON at all."
	result := ParseJSONResponse(input)
	if result != nil {
		t.Errorf("expected nil for broken text, got %v", result)
	}
}

func TestParseJSONResponse_EmptyArray(t *testing.T) {
	input := `[]`
	result := ParseJSONResponse(input)
	if result == nil {
		t.Fatal("expected non-nil empty slice, got nil")
	}
	if len(result) != 0 {
		t.Errorf("expected 0 results, got %d", len(result))
	}
}

func TestParseJSONResponse_RealWorldLLMOutput(t *testing.T) {
	// Simulates a real LLM response with preamble text and markdown fence.
	input := `Here are the research problems I found:

` + "```json" + `
[
  {
    "problem": "Existing methods for named entity recognition in Russian texts show insufficient accuracy due to limited training data and morphological complexity of the language.",
    "evidence": "However, the accuracy of NER systems for Russian remains significantly lower compared to English, primarily due to the limited availability of annotated corpora.",
    "section": "Introduction",
    "type": "primary"
  },
  {
    "problem": "Current approaches fail to account for domain-specific terminology.",
    "evidence": "Despite recent advances, domain-specific NER remains an open challenge.",
    "section": "Related Work",
    "type": "secondary"
  }
]
` + "```"

	result := ParseJSONResponse(input)
	if len(result) != 2 {
		t.Fatalf("expected 2 results, got %d", len(result))
	}
	if result[0]["type"] != "primary" {
		t.Errorf("expected type 'primary', got %v", result[0]["type"])
	}
	if result[1]["type"] != "secondary" {
		t.Errorf("expected type 'secondary', got %v", result[1]["type"])
	}
}

func TestParseJSONResponse_ThinkBlockWithMarkdown(t *testing.T) {
	input := `<think>
I need to analyze the text and find the main research gap.
The key indicator is "however" in the introduction.
</think>

` + "```json" + `
[{"problem": "combined think+fence", "evidence": "however...", "section": "intro", "type": "primary"}]
` + "```"

	result := ParseJSONResponse(input)
	if len(result) != 1 {
		t.Fatalf("expected 1 result, got %d", len(result))
	}
	if result[0]["problem"] != "combined think+fence" {
		t.Errorf("unexpected problem: %v", result[0]["problem"])
	}
}

func TestParseJSONResponse_TrailingCommaInArray(t *testing.T) {
	input := `[
  {"problem": "first", "evidence": "e1", "section": "s1", "type": "primary"},
  {"problem": "second", "evidence": "e2", "section": "s2", "type": "secondary"},
]`
	result := ParseJSONResponse(input)
	if len(result) != 2 {
		t.Fatalf("expected 2 results, got %d", len(result))
	}
}

func TestRepairJSON_TrailingCommas(t *testing.T) {
	input := `{"a": "b",}`
	result := repairJSON(input)
	var obj map[string]interface{}
	if err := json.Unmarshal([]byte(result), &obj); err != nil {
		t.Fatalf("repaired JSON should be valid: %v", err)
	}
}

func TestRepairJSON_MissingBrackets(t *testing.T) {
	input := `[{"a": "b"}`
	result := repairJSON(input)
	if !containsChar(result, ']') {
		t.Error("expected closing bracket to be added")
	}
}

func TestRepairJSON_ControlCharacters(t *testing.T) {
	input := "{\"a\": \"hello\x00world\"}"
	result := repairJSON(input)
	var obj map[string]interface{}
	if err := json.Unmarshal([]byte(result), &obj); err != nil {
		t.Fatalf("repaired JSON should be valid after control char removal: %v", err)
	}
}

func containsChar(s string, c byte) bool {
	for i := 0; i < len(s); i++ {
		if s[i] == c {
			return true
		}
	}
	return false
}
