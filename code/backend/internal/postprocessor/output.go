package postprocessor

import (
	"math"

	"github.com/almaz03/sciextract-go/internal/config"
	"github.com/almaz03/sciextract-go/internal/model"
)

// StructureOutput builds the final JSON-serializable result matching the
// Python pipeline output format.
//
// It assigns sequential IDs, computes confidence for each problem, and
// assembles the source/problems/metadata/metrics structure.
func StructureOutput(
	doc *model.ParsedDocument,
	problems []model.Problem,
	perplexity *float64,
	ctxSim *float64,
	cfg *config.Config,
	processingTime float64,
) map[string]interface{} {
	// Assign IDs and confidence; ensure required field defaults.
	for i := range problems {
		problems[i].ID = i + 1
		problems[i].Confidence = ComputeConfidence(&problems[i])
		if problems[i].Section == "" {
			problems[i].Section = "unknown"
		}
		if problems[i].Type == "" {
			problems[i].Type = "primary"
		}
	}

	// Average confidence.
	var avgConfidence *float64
	if len(problems) > 0 {
		sum := 0.0
		for _, p := range problems {
			sum += p.Confidence
		}
		avg := math.Round(sum/float64(len(problems))*10000) / 10000
		avgConfidence = &avg
	}

	// Perplexity — round if present.
	var pplVal interface{}
	if perplexity != nil {
		pplVal = math.Round(*perplexity*10000) / 10000
	}

	// Context similarity — round if present.
	var csVal interface{}
	if ctxSim != nil {
		csVal = math.Round(*ctxSim*10000) / 10000
	}

	// Average confidence as interface{}.
	var avgConfVal interface{}
	if avgConfidence != nil {
		avgConfVal = *avgConfidence
	}

	return map[string]interface{}{
		"source": map[string]interface{}{
			"filename": doc.Filename,
			"title":    doc.Title,
			"authors":  doc.Authors,
		},
		"problems": problems,
		"metadata": map[string]interface{}{
			"model":                cfg.ModelName,
			"processing_time_sec":  math.Round(processingTime*100) / 100,
			"tokens_input":        0,
			"tokens_output":       0,
			"chunks_processed":    0,
		},
		"metrics": map[string]interface{}{
			"perplexity":         pplVal,
			"context_similarity": csVal,
			"avg_confidence":     avgConfVal,
			"problem_count":      len(problems),
		},
	}
}
