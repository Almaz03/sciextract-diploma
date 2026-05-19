import type { ExtractionSettings } from "./api/types";

export const STRATEGIES = [
  { id: "focused", title: "Focused", desc: "Одна главная проблема" },
  { id: "balanced", title: "Balanced", desc: "Главная + до 2 подпроблем" },
  { id: "exhaustive", title: "Exhaustive", desc: "Все проблемы" },
  { id: "markers", title: "Markers", desc: "Поиск по GAP-маркерам (however, limitation...)" },
] as const;

export const DEFAULT_SETTINGS: ExtractionSettings = {
  serverUrl: "http://localhost:8080",
  temperature: 0.1,
  promptStrategy: "focused",
  useVerification: true,
  sectionsOnly: true,
};

export const HEALTH_POLL_INTERVAL = 30_000;
export const PROGRESS_POLL_INTERVAL = 1_500;
export const ELAPSED_TICK_INTERVAL = 1_000;
