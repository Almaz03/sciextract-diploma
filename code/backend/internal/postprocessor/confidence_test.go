package postprocessor

import (
	"math"
	"strings"
	"testing"

	"github.com/almaz03/sciextract-go/internal/model"
)

func TestComputeConfidence_BaseScore(t *testing.T) {
	p := &model.Problem{
		Problem:  "Some generic text",
		Evidence: "short",
		Section:  "methods",
		Type:     "primary",
	}
	score := ComputeConfidence(p)
	if score != 0.50 {
		t.Errorf("base score: want 0.50, got %f", score)
	}
}

func TestComputeConfidence_EvidenceLong(t *testing.T) {
	// >100 chars evidence -> +0.15
	p := &model.Problem{
		Problem:  "generic",
		Evidence: strings.Repeat("x", 101),
		Section:  "methods",
	}
	score := ComputeConfidence(p)
	if score != 0.65 {
		t.Errorf("long evidence: want 0.65, got %f", score)
	}
}

func TestComputeConfidence_EvidenceMedium(t *testing.T) {
	// >50 but <=100 chars -> +0.10
	p := &model.Problem{
		Problem:  "generic",
		Evidence: strings.Repeat("x", 51),
		Section:  "methods",
	}
	score := ComputeConfidence(p)
	if score != 0.60 {
		t.Errorf("medium evidence: want 0.60, got %f", score)
	}
}

func TestComputeConfidence_MarkersEnglish(t *testing.T) {
	p := &model.Problem{
		Problem:  "This is a problem and a challenge",
		Evidence: "short",
		Section:  "methods",
	}
	// 2 markers: "problem" + "challenge" -> +0.10
	score := ComputeConfidence(p)
	if score != 0.60 {
		t.Errorf("english markers: want 0.60, got %f", score)
	}
}

func TestComputeConfidence_MarkersRussian(t *testing.T) {
	p := &model.Problem{
		Problem:  "Это научная проблема и задача",
		Evidence: "short",
		Section:  "methods",
	}
	// 2 markers: "проблема" + "задача" -> +0.10
	score := ComputeConfidence(p)
	if score != 0.60 {
		t.Errorf("russian markers: want 0.60, got %f", score)
	}
}

func TestComputeConfidence_MarkersCapped(t *testing.T) {
	// Stuff many markers, cap at +0.20
	p := &model.Problem{
		Problem:  "problem challenge gap limitation issue question",
		Evidence: "short",
		Section:  "methods",
	}
	score := ComputeConfidence(p)
	// 6 markers * 0.05 = 0.30, capped at 0.20 -> 0.50 + 0.20 = 0.70
	if score != 0.70 {
		t.Errorf("markers capped: want 0.70, got %f", score)
	}
}

func TestComputeConfidence_SectionAbstract(t *testing.T) {
	p := &model.Problem{
		Problem:  "generic",
		Evidence: "short",
		Section:  "Abstract",
	}
	score := ComputeConfidence(p)
	if score != 0.65 {
		t.Errorf("abstract section: want 0.65, got %f", score)
	}
}

func TestComputeConfidence_SectionIntroduction(t *testing.T) {
	p := &model.Problem{
		Problem:  "generic",
		Evidence: "short",
		Section:  "Introduction",
	}
	score := ComputeConfidence(p)
	if score != 0.60 {
		t.Errorf("introduction section: want 0.60, got %f", score)
	}
}

func TestComputeConfidence_SectionConclusion(t *testing.T) {
	p := &model.Problem{
		Problem:  "generic",
		Evidence: "short",
		Section:  "Conclusion",
	}
	score := ComputeConfidence(p)
	if score != 0.55 {
		t.Errorf("conclusion section: want 0.55, got %f", score)
	}
}

func TestComputeConfidence_CappedAtOne(t *testing.T) {
	// Max everything: base 0.50 + evidence 0.15 + markers 0.20 + abstract 0.15 = 1.00
	p := &model.Problem{
		Problem:  "problem challenge gap limitation issue question address",
		Evidence: strings.Repeat("problem challenge gap limitation ", 10),
		Section:  "Abstract",
	}
	score := ComputeConfidence(p)
	if score > 1.0 {
		t.Errorf("should be capped at 1.0, got %f", score)
	}
	if math.Abs(score-1.0) > 1e-9 {
		t.Errorf("max score: want 1.0, got %f", score)
	}
}

func TestComputeConfidence_CombinedBonuses(t *testing.T) {
	// Evidence >100 (+0.15) + 1 marker "problem" (+0.05) + introduction (+0.10) = 0.80
	p := &model.Problem{
		Problem:  "The main problem is...",
		Evidence: strings.Repeat("y", 120),
		Section:  "Introduction",
	}
	score := ComputeConfidence(p)
	if score != 0.80 {
		t.Errorf("combined: want 0.80, got %f", score)
	}
}
