package extractor

import (
	"context"
	"testing"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// mockLLMClient returns canned responses for testing.
type mockLLMClient struct {
	responses []string
	callIndex int
	calls     []mockCall
}

type mockCall struct {
	System string
	User   string
}

func (m *mockLLMClient) ChatCompletion(_ context.Context, system, user string, _ config.Config) (string, *float64, error) {
	m.calls = append(m.calls, mockCall{System: system, User: user})
	if m.callIndex >= len(m.responses) {
		return "[]", nil, nil
	}
	resp := m.responses[m.callIndex]
	m.callIndex++
	return resp, nil, nil
}

func newMockClient(responses ...string) *mockLLMClient {
	return &mockLLMClient{responses: responses}
}

func makeProblem(text string) model.Problem {
	return model.Problem{
		Problem:  text,
		Evidence: "evidence",
		Section:  "intro",
		Type:     "primary",
	}
}

func TestExtractProblems_FocusedStrategy(t *testing.T) {
	cannedResponse := `[{"problem": "NLP gap", "evidence": "however...", "section": "intro", "type": "primary"}]`
	mock := newMockClient(cannedResponse)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "focused"
	cfg.UseVerification = false

	problems, _, err := ExtractProblems(context.Background(), "some text about NLP", "introduction", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(problems) != 1 {
		t.Fatalf("expected 1 problem, got %d", len(problems))
	}
	if problems[0].Problem != "NLP gap" {
		t.Errorf("expected 'NLP gap', got %q", problems[0].Problem)
	}
	if len(mock.calls) != 1 {
		t.Fatalf("expected 1 call, got %d", len(mock.calls))
	}
	if mock.calls[0].System != PromptFocused {
		t.Error("expected focused prompt to be used")
	}
}

func TestExtractProblems_BalancedStrategy(t *testing.T) {
	cannedResponse := `[
		{"problem": "main gap", "evidence": "e1", "section": "intro", "type": "primary"},
		{"problem": "sub gap", "evidence": "e2", "section": "methods", "type": "secondary"}
	]`
	mock := newMockClient(cannedResponse)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "balanced"
	cfg.UseVerification = false

	problems, _, err := ExtractProblems(context.Background(), "text", "introduction", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(problems) != 2 {
		t.Fatalf("expected 2 problems, got %d", len(problems))
	}
	if mock.calls[0].System != PromptBalanced {
		t.Error("expected balanced prompt to be used")
	}
}

func TestExtractProblems_ExhaustiveStrategy(t *testing.T) {
	cannedResponse := `[{"problem": "p1", "evidence": "e1", "section": "s", "type": "primary"}]`
	mock := newMockClient(cannedResponse)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "exhaustive"
	cfg.UseVerification = false

	_, _, err := ExtractProblems(context.Background(), "text", "section", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if mock.calls[0].System != PromptExhaustive {
		t.Error("expected exhaustive prompt to be used")
	}
}

func TestExtractProblems_MarkersStrategy(t *testing.T) {
	cannedResponse := `[{"problem": "gap", "evidence": "however...", "section": "intro", "type": "primary", "marker": "however"}]`
	mock := newMockClient(cannedResponse)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "markers"
	cfg.UseVerification = false

	problems, _, err := ExtractProblems(context.Background(), "text", "introduction", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(problems) != 1 {
		t.Fatalf("expected 1 problem, got %d", len(problems))
	}
	if problems[0].Marker != "however" {
		t.Errorf("expected marker 'however', got %q", problems[0].Marker)
	}
	if mock.calls[0].System != PromptMarkers {
		t.Error("expected markers prompt to be used")
	}
}

func TestExtractProblems_WithVerification(t *testing.T) {
	extractionResp := `[{"problem": "original", "evidence": "e", "section": "intro", "type": "primary"}]`
	verificationResp := `[{"problem": "verified and refined", "evidence": "e", "section": "intro", "type": "primary"}]`
	mock := newMockClient(extractionResp, verificationResp)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "focused"
	cfg.UseVerification = true

	problems, _, err := ExtractProblems(context.Background(), "some paper text", "introduction", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(mock.calls) != 2 {
		t.Fatalf("expected 2 calls (extraction + verification), got %d", len(mock.calls))
	}
	if len(problems) != 1 {
		t.Fatalf("expected 1 problem, got %d", len(problems))
	}
	if problems[0].Problem != "verified and refined" {
		t.Errorf("expected verified problem, got %q", problems[0].Problem)
	}
}

func TestExtractProblems_SetsDefaultSection(t *testing.T) {
	cannedResponse := `[{"problem": "p", "evidence": "e", "type": "primary"}]`
	mock := newMockClient(cannedResponse)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "focused"
	cfg.UseVerification = false

	problems, _, err := ExtractProblems(context.Background(), "text", "abstract", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if problems[0].Section != "abstract" {
		t.Errorf("expected section 'abstract', got %q", problems[0].Section)
	}
}

func TestConsolidateFocused_SingleProblem(t *testing.T) {
	mock := newMockClient()
	cfg := config.DefaultConfig()

	problems := []model.Problem{makeProblem("one problem")}
	result, ppl, err := ConsolidateFocused(context.Background(), problems, mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if ppl != nil {
		t.Error("expected nil perplexity for single problem")
	}
	if len(result) != 1 {
		t.Fatalf("expected 1 problem, got %d", len(result))
	}
	if len(mock.calls) != 0 {
		t.Error("expected no LLM calls for single problem")
	}
}

func TestConsolidateFocused_MultipleProblems(t *testing.T) {
	consolidatedResp := `[{"problem": "the best one", "evidence": "e", "section": "intro", "type": "primary"}]`
	mock := newMockClient(consolidatedResp)
	cfg := config.DefaultConfig()

	problems := []model.Problem{makeProblem("first"), makeProblem("second")}
	result, _, err := ConsolidateFocused(context.Background(), problems, mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 1 {
		t.Fatalf("expected 1 consolidated problem, got %d", len(result))
	}
	if result[0].Problem != "the best one" {
		t.Errorf("expected 'the best one', got %q", result[0].Problem)
	}
	if len(mock.calls) != 1 {
		t.Error("expected 1 LLM call for consolidation")
	}
}

func TestConsolidateFocused_FallbackOnFailure(t *testing.T) {
	mock := newMockClient("completely broken response with no JSON")
	cfg := config.DefaultConfig()

	problems := []model.Problem{makeProblem("first"), makeProblem("second")}
	result, _, err := ConsolidateFocused(context.Background(), problems, mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(result) != 1 {
		t.Fatalf("expected 1 fallback problem, got %d", len(result))
	}
	if result[0].Problem != "first" {
		t.Errorf("expected fallback to first problem, got %q", result[0].Problem)
	}
}

func TestExtractProblems_UnknownStrategyFallsBackToFocused(t *testing.T) {
	cannedResponse := `[{"problem": "p", "evidence": "e", "section": "s", "type": "primary"}]`
	mock := newMockClient(cannedResponse)

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "nonexistent"
	cfg.UseVerification = false

	_, _, err := ExtractProblems(context.Background(), "text", "section", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if mock.calls[0].System != PromptFocused {
		t.Error("expected fallback to focused prompt for unknown strategy")
	}
}

func TestExtractProblems_EmptyResponse(t *testing.T) {
	mock := newMockClient("[]")

	cfg := config.DefaultConfig()
	cfg.PromptStrategy = "focused"
	cfg.UseVerification = false

	problems, _, err := ExtractProblems(context.Background(), "text", "section", mock, cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(problems) != 0 {
		t.Errorf("expected 0 problems, got %d", len(problems))
	}
}
