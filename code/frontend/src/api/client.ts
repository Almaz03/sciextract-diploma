import type {
  ExtractionResult,
  HealthResponse,
  ConfigDefaults,
  ExtractionSettings,
  ChatMessage,
  ParsedPdf,
  LlmProgress,
  SimilarityResponse,
} from "./types";

const API_BASE = "/api";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }

  return res.json();
}

export function extractProblems(
  file: File,
  settings: ExtractionSettings,
): Promise<ExtractionResult> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("server_url", settings.serverUrl);
  formData.append("temperature", settings.temperature.toString());
  formData.append("prompt_strategy", settings.promptStrategy);
  formData.append("use_verification", settings.useVerification.toString());
  formData.append("sections_only", settings.sectionsOnly.toString());

  return request(`${API_BASE}/extract`, { method: "POST", body: formData });
}

export function checkHealth(serverUrl: string): Promise<HealthResponse> {
  return request(`${API_BASE}/health?server_url=${encodeURIComponent(serverUrl)}`);
}

export function getConfigDefaults(): Promise<ConfigDefaults> {
  return request(`${API_BASE}/config/defaults`);
}

export function getLlmProgress(serverUrl: string): Promise<LlmProgress> {
  return request(`${API_BASE}/llm-progress?server_url=${encodeURIComponent(serverUrl)}`);
}

export function parsePdf(file: File): Promise<ParsedPdf> {
  const formData = new FormData();
  formData.append("file", file);
  return request(`${API_BASE}/parse-pdf`, { method: "POST", body: formData });
}

export function computeSimilarity(
  text: string,
  problems: string[],
): Promise<SimilarityResponse> {
  return request(`${API_BASE}/similarity`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, problems }),
  });
}

export function sendChat(
  messages: ChatMessage[],
  context: string,
  serverUrl: string,
  temperature: number,
): Promise<ChatMessage> {
  return request(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages, context, server_url: serverUrl, temperature }),
  });
}
