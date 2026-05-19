// Package llmclient provides HTTP clients for LLM and embedding servers.
package llmclient

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

// Client communicates with an OpenAI-compatible LLM server.
type Client struct {
	http *http.Client
}

// New creates a new LLM client.
func New() *Client {
	return &Client{
		http: &http.Client{Timeout: 300 * time.Second},
	}
}

// CheckHealth checks the LLM server health and returns (status, modelName).
func (c *Client) CheckHealth(serverURL string) (string, *string) {
	resp, err := c.http.Get(serverURL + "/health")
	if err != nil {
		return "unreachable", nil
	}
	defer func() { _ = resp.Body.Close() }()

	if !isOK(resp.StatusCode) {
		return "unreachable", nil
	}

	status := "reachable"
	var modelName *string

	modelsResp, err := c.http.Get(serverURL + "/v1/models")
	if err == nil {
		defer func() { _ = modelsResp.Body.Close() }()
		if isOK(modelsResp.StatusCode) {
			var body struct {
				Data []struct {
					ID string `json:"id"`
				} `json:"data"`
			}
			if json.NewDecoder(modelsResp.Body).Decode(&body) == nil && len(body.Data) > 0 {
				modelName = &body.Data[0].ID
			}
		}
	}

	return status, modelName
}

// FetchSlots returns the raw /slots response from the LLM server.
func (c *Client) FetchSlots(serverURL string) ([]map[string]any, error) {
	client := &http.Client{Timeout: 10 * time.Second}
	resp, err := client.Get(serverURL + "/slots")
	if err != nil {
		return nil, err
	}
	defer func() { _ = resp.Body.Close() }()

	if !isOK(resp.StatusCode) {
		return nil, fmt.Errorf("slots returned %d", resp.StatusCode)
	}

	var slots []map[string]any
	if err := json.NewDecoder(resp.Body).Decode(&slots); err != nil {
		return nil, err
	}
	return slots, nil
}

// ChatCompletion sends a chat completion request and returns the parsed response.
func (c *Client) ChatCompletion(serverURL string, payload map[string]any) (map[string]any, error) {
	body, err := json.Marshal(payload)
	if err != nil {
		return nil, err
	}

	resp, err := c.http.Post(serverURL+"/v1/chat/completions", "application/json", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	defer func() { _ = resp.Body.Close() }()

	respBody, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}

	if !isOK(resp.StatusCode) {
		return nil, fmt.Errorf("LLM returned %d: %s", resp.StatusCode, string(respBody))
	}

	var result map[string]any
	if err := json.Unmarshal(respBody, &result); err != nil {
		return nil, err
	}
	return result, nil
}

func isOK(code int) bool {
	return code >= 200 && code < 300
}
