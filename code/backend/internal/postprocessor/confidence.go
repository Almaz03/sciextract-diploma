// Package postprocessor handles deduplication, confidence scoring, and output
// structuring for extracted scientific problems.
package postprocessor

import (
	"math"
	"strings"

	"github.com/almaz03/sciextract-go/internal/model"
)

// markers used to detect problem-related language (English + Russian).
var markers = []string{
	"problem", "challenge", "gap", "limitation", "issue",
	"question", "задача", "проблема", "вызов", "ограничение",
	"address", "investigate", "tackle", "overcome",
}

// sectionBonus maps section names to confidence bonus values.
var sectionBonus = map[string]float64{
	"abstract":     0.15,
	"introduction": 0.10,
	"conclusion":   0.05,
}

// ComputeConfidence calculates a heuristic confidence score for an extracted
// problem based on evidence length, problem-marker presence, and section type.
//
// The logic is ported exactly from the Python postprocessor:
//   - base = 0.50
//   - evidence > 100 chars: +0.15; > 50 chars: +0.10
//   - each marker found: +0.05, capped at +0.20
//   - section bonus: abstract +0.15, introduction +0.10, conclusion +0.05
//   - final score capped at 1.0
func ComputeConfidence(p *model.Problem) float64 {
	score := 0.50

	// Evidence length bonus.
	if len(p.Evidence) > 100 {
		score += 0.15
	} else if len(p.Evidence) > 50 {
		score += 0.10
	}

	// Problem-marker bonus.
	text := strings.ToLower(p.Problem + " " + p.Evidence)
	markerCount := 0
	for _, m := range markers {
		if strings.Contains(text, m) {
			markerCount++
		}
	}
	score += math.Min(float64(markerCount)*0.05, 0.20)

	// Section bonus.
	sec := strings.ToLower(p.Section)
	if bonus, ok := sectionBonus[sec]; ok {
		score += bonus
	}

	// Cap and round to 2 decimal places.
	score = math.Min(score, 1.0)
	return math.Round(score*100) / 100
}
