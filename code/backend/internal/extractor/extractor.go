package extractor

import (
	"context"
	"encoding/json"
	"fmt"
	"log/slog"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// ExtractProblems extracts research problems from a text chunk using the
// configured prompt strategy.
//
// Returns the extracted problems, an optional perplexity value, and any error.
func ExtractProblems(ctx context.Context, text, section string, llm LLMClient, cfg config.Config) ([]model.Problem, *float64, error) {
	systemPrompt, ok := PromptStrategies[cfg.PromptStrategy]
	if !ok {
		systemPrompt = PromptFocused
	}

	userMsg := fmt.Sprintf("Extract research problems from this %s section:\n\n%s", section, text)

	raw, ppl, err := llm.ChatCompletion(ctx, systemPrompt, userMsg, cfg)
	if err != nil {
		return nil, nil, fmt.Errorf("extraction LLM call: %w", err)
	}

	parsed := ParseJSONResponse(raw)
	problems := mapToProblems(parsed, section)

	// Collect perplexities for metadata.
	var perplexities []*float64
	if ppl != nil {
		perplexities = append(perplexities, ppl)
	}

	// Optional verification pass.
	if cfg.UseVerification && len(problems) > 0 {
		verified, verPPL, verErr := verifyExtraction(ctx, problems, text, llm, cfg)
		if verErr != nil {
			slog.Warn("verification failed, using unverified results", "error", verErr)
		} else if verified != nil {
			problems = verified
		}
		if verPPL != nil {
			perplexities = append(perplexities, verPPL)
		}
	}

	// Return the first perplexity (extraction pass) as the representative value.
	var resultPPL *float64
	if len(perplexities) > 0 {
		resultPPL = perplexities[0]
	}

	return problems, resultPPL, nil
}

// verifyExtraction runs a verification pass to check extracted problems.
func verifyExtraction(ctx context.Context, problems []model.Problem, text string, llm LLMClient, cfg config.Config) ([]model.Problem, *float64, error) {
	systemPrompt, ok := PromptStrategies[cfg.PromptStrategy]
	if !ok {
		systemPrompt = PromptFocused
	}

	// Choose verification template based on strategy.
	var verificationTmpl string
	if cfg.PromptStrategy == "focused" || cfg.PromptStrategy == "markers" {
		verificationTmpl = VerificationFocused
	} else {
		verificationTmpl = VerificationGeneral
	}

	previousJSON, _ := json.MarshalIndent(problemsToMaps(problems), "", "  ")

	// Truncate text for verification to avoid token limits.
	truncatedText := text
	if len(truncatedText) > 3000 {
		truncatedText = truncatedText[:3000]
	}

	userMsg := fmt.Sprintf(verificationTmpl, string(previousJSON), truncatedText)

	raw, ppl, err := llm.ChatCompletion(ctx, systemPrompt, userMsg, cfg)
	if err != nil {
		return nil, nil, fmt.Errorf("verification LLM call: %w", err)
	}

	parsed := ParseJSONResponse(raw)
	if len(parsed) == 0 {
		return nil, ppl, nil
	}

	verified := mapToProblems(parsed, "")
	return verified, ppl, nil
}

// ConsolidateFocused picks the single best problem from multiple candidates.
// Used for the "focused" strategy when multiple chunks yield problems.
func ConsolidateFocused(ctx context.Context, problems []model.Problem, llm LLMClient, cfg config.Config) ([]model.Problem, *float64, error) {
	if len(problems) <= 1 {
		return problems, nil, nil
	}

	candidatesJSON, _ := json.MarshalIndent(problemsToMaps(problems), "", "  ")
	userMsg := fmt.Sprintf(ConsolidationPrompt, string(candidatesJSON))

	slog.Info("consolidating problems", "count", len(problems))

	raw, ppl, err := llm.ChatCompletion(ctx, ConsolidationSystemPrompt, userMsg, cfg)
	if err != nil {
		return nil, nil, fmt.Errorf("consolidation LLM call: %w", err)
	}

	parsed := ParseJSONResponse(raw)
	if len(parsed) > 0 {
		result := mapToProblems(parsed, "")
		if len(result) > 1 {
			result = result[:1]
		}
		return result, ppl, nil
	}

	slog.Warn("consolidation failed, falling back to first problem")
	return problems[:1], ppl, nil
}

// mapToProblems converts parsed JSON maps to model.Problem structs.
func mapToProblems(maps []map[string]interface{}, defaultSection string) []model.Problem {
	problems := make([]model.Problem, 0, len(maps))
	for _, m := range maps {
		p := model.Problem{
			Problem:  getString(m, "problem"),
			Evidence: getString(m, "evidence"),
			Section:  getString(m, "section"),
			Type:     getString(m, "type"),
			Marker:   getString(m, "marker"),
		}
		if p.Section == "" && defaultSection != "" {
			p.Section = defaultSection
		}
		if conf, ok := m["confidence"].(float64); ok {
			p.Confidence = conf
		}
		problems = append(problems, p)
	}
	return problems
}

// problemsToMaps converts model.Problem structs to generic maps for JSON serialization.
func problemsToMaps(problems []model.Problem) []map[string]interface{} {
	maps := make([]map[string]interface{}, 0, len(problems))
	for _, p := range problems {
		m := map[string]interface{}{
			"problem":  p.Problem,
			"evidence": p.Evidence,
			"section":  p.Section,
			"type":     p.Type,
		}
		if p.Marker != "" {
			m["marker"] = p.Marker
		}
		if p.Confidence > 0 {
			m["confidence"] = p.Confidence
		}
		maps = append(maps, m)
	}
	return maps
}

// getString safely extracts a string from a map.
func getString(m map[string]interface{}, key string) string {
	if v, ok := m[key]; ok {
		if s, ok := v.(string); ok {
			return s
		}
	}
	return ""
}
