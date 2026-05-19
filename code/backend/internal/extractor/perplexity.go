package extractor

import "math"

// ComputePerplexity calculates perplexity from a slice of log-probabilities.
//
// PPL = exp(-1/N * sum(logprobs))
//
// Returns 0 if logprobs is empty.
func ComputePerplexity(logprobs []float64) float64 {
	n := len(logprobs)
	if n == 0 {
		return 0
	}

	var sum float64
	for _, lp := range logprobs {
		sum += lp
	}

	avgLogprob := sum / float64(n)
	return math.Exp(-avgLogprob)
}
