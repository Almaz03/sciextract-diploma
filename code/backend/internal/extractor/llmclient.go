package extractor

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"sync"
	"time"

	"github.com/almaz03/sciextract-go/internal/config"
)

// LLMClient is the interface for LLM chat completions.
type LLMClient interface {
	ChatCompletion(ctx context.Context, system, user string, cfg config.Config) (string, *float64, error)
}

// HTTPLLMClient calls a /v1/chat/completions endpoint over HTTP.
type HTTPLLMClient struct {
	client *http.Client

	mu                sync.Mutex
	logprobsSupported *bool // nil = unknown, true/false = cached
}

// NewHTTPLLMClient creates a new HTTP-based LLM client.
func NewHTTPLLMClient(httpClient *http.Client) *HTTPLLMClient {
	if httpClient == nil {
		httpClient = &http.Client{Timeout: 300 * time.Second}
	}
	return &HTTPLLMClient{client: httpClient}
}

// chatMessage is a single message in the chat completions request.
type chatMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

// chatRequest is the JSON payload for /v1/chat/completions.
type chatRequest struct {
	Model       string        `json:"model"`
	Messages    []chatMessage `json:"messages"`
	Temperature float64       `json:"temperature"`
	MaxTokens   int           `json:"max_tokens"`
	TopP        float64       `json:"top_p"`
	Logprobs    *bool         `json:"logprobs,omitempty"`
	TopLogprobs *int          `json:"top_logprobs,omitempty"`
}

// chatResponse is the JSON response from /v1/chat/completions.
type chatResponse struct {
	Choices []struct {
		Message struct {
			Content json.RawMessage `json:"content"`
		} `json:"message"`
		Logprobs *struct {
			Content []struct {
				Logprob float64 `json:"logprob"`
			} `json:"content"`
		} `json:"logprobs"`
	} `json:"choices"`
}

// ChatCompletion sends a chat completion request and returns the content text
// and optional perplexity.
func (c *HTTPLLMClient) ChatCompletion(ctx context.Context, system, user string, cfg config.Config) (string, *float64, error) {
	url := cfg.ServerURL + "/v1/chat/completions"

	// Build messages based on system role support.
	var messages []chatMessage
	if cfg.SupportsSystemRole {
		messages = []chatMessage{
			{Role: "system", Content: system},
			{Role: "user", Content: user},
		}
	} else {
		messages = []chatMessage{
			{Role: "user", Content: system + "\n\n" + user},
		}
	}

	payload := chatRequest{
		Model:       cfg.ModelName,
		Messages:    messages,
		Temperature: cfg.Temperature,
		MaxTokens:   cfg.MaxTokens,
		TopP:        cfg.TopP,
	}

	// Request logprobs if supported (auto-detect on first call).
	wantLogprobs := c.getLogprobsSupported()
	if wantLogprobs == nil || *wantLogprobs {
		t := true
		one := 1
		payload.Logprobs = &t
		payload.TopLogprobs = &one
	}

	start := time.Now()

	content, ppl, err := c.doRequest(ctx, url, &payload)
	if err != nil {
		// If server rejects logprobs (400), retry without them.
		if isLogprobsRejection(err) && wantLogprobs == nil {
			slog.Info("server rejected logprobs request, retrying without logprobs")
			c.setLogprobsSupported(false)
			payload.Logprobs = nil
			payload.TopLogprobs = nil
			content, ppl, err = c.doRequest(ctx, url, &payload)
			if err != nil {
				return "", nil, err
			}
		} else {
			return "", nil, err
		}
	}

	// Mark logprobs as supported on first successful response with them.
	if wantLogprobs == nil {
		c.setLogprobsSupported(true)
	}

	elapsed := time.Since(start)
	slog.Debug("LLM call completed", "elapsed", elapsed.Round(time.Millisecond))

	return content, ppl, nil
}

// doRequest marshals the payload, sends the HTTP request, and parses the response.
func (c *HTTPLLMClient) doRequest(ctx context.Context, url string, payload *chatRequest) (string, *float64, error) {
	body, err := json.Marshal(payload)
	if err != nil {
		return "", nil, fmt.Errorf("marshal request: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		return "", nil, fmt.Errorf("create request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return "", nil, fmt.Errorf("LLM request failed: %w", err)
	}
	defer func() { _ = resp.Body.Close() }()

	respBody, err := io.ReadAll(resp.Body)
	if err != nil {
		return "", nil, fmt.Errorf("read response: %w", err)
	}

	if resp.StatusCode == http.StatusBadRequest {
		return "", nil, &llmBadRequestError{body: string(respBody)}
	}

	if resp.StatusCode != http.StatusOK {
		return "", nil, fmt.Errorf("LLM server returned status %d: %s", resp.StatusCode, truncate(string(respBody), 300))
	}

	var data chatResponse
	if err := json.Unmarshal(respBody, &data); err != nil {
		return "", nil, fmt.Errorf("unmarshal response: %w", err)
	}

	if len(data.Choices) == 0 {
		return "", nil, fmt.Errorf("LLM returned no choices")
	}

	// Extract content — may be a string or a JSON value.
	content, err := extractContent(data.Choices[0].Message.Content)
	if err != nil {
		return "", nil, err
	}

	// Compute perplexity from logprobs.
	var ppl *float64
	if data.Choices[0].Logprobs != nil && len(data.Choices[0].Logprobs.Content) > 0 {
		logprobs := make([]float64, 0, len(data.Choices[0].Logprobs.Content))
		for _, tok := range data.Choices[0].Logprobs.Content {
			logprobs = append(logprobs, tok.Logprob)
		}
		if len(logprobs) > 0 {
			v := ComputePerplexity(logprobs)
			ppl = &v
		}
	}

	return content, ppl, nil
}

// extractContent handles the case where content may be a string or a JSON value.
func extractContent(raw json.RawMessage) (string, error) {
	var s string
	if err := json.Unmarshal(raw, &s); err == nil {
		return s, nil
	}
	// Fallback: content is dict/list — marshal back to JSON string.
	return string(raw), nil
}

// getLogprobsSupported returns the cached logprobs support state.
func (c *HTTPLLMClient) getLogprobsSupported() *bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.logprobsSupported
}

// setLogprobsSupported caches the logprobs support state.
func (c *HTTPLLMClient) setLogprobsSupported(v bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.logprobsSupported = &v
}

// llmBadRequestError is returned on HTTP 400 responses.
type llmBadRequestError struct {
	body string
}

func (e *llmBadRequestError) Error() string {
	return fmt.Sprintf("LLM server returned 400: %s", truncate(e.body, 300))
}

func isLogprobsRejection(err error) bool {
	_, ok := err.(*llmBadRequestError)
	return ok
}

func truncate(s string, maxLen int) string {
	if len(s) <= maxLen {
		return s
	}
	return s[:maxLen]
}
