export type ProblemType = "primary" | "secondary" | "background";

export type ExtractionStatus = "idle" | "ready" | "processing" | "done" | "error";

export interface Problem {
  id: number;
  type: ProblemType;
  problem: string;
  evidence: string;
  section: string;
  page_start?: number;
  page_end?: number;
  confidence: number;
}

export interface Source {
  filename: string;
  title: string;
  authors: string[];
}

export interface Metadata {
  model: string;
  processing_time_sec: number;
  tokens_input: number;
  tokens_output: number;
  chunks_processed: number;
}

export interface Metrics {
  perplexity: number | null;
  context_similarity: number | null;
  avg_confidence: number | null;
  problem_count: number;
}

export interface ExtractionResult {
  source: Source;
  problems: Problem[];
  metadata: Metadata;
  metrics: Metrics;
}

export interface SimilarityResponse {
  overall_similarity: number;
  per_problem: { problem: string; similarity: number }[];
}

export interface HealthResponse {
  status: string;
  llm_server: "reachable" | "unreachable";
  model_name: string | null;
}

export interface StrategyOption {
  value: string;
  label: string;
  description: string;
}

export interface ConfigDefaults {
  server_url: string;
  temperature: number;
  prompt_strategy: string;
  use_verification: boolean;
  strategies: StrategyOption[];
}

export interface ExtractionSettings {
  serverUrl: string;
  temperature: number;
  promptStrategy: string;
  useVerification: boolean;
  sectionsOnly: boolean;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface LlmProgress {
  active: boolean;
  phase?: "prompt" | "generation";
  progress?: number;
  tokens_processed?: number;
  tokens_total?: number;
  tokens_generated?: number;
  tokens_remaining?: number;
  prompt_speed?: number | null;
  gen_speed?: number | null;
}

export interface ParsedPdf {
  text: string;
  title: string;
  authors: string[];
}
