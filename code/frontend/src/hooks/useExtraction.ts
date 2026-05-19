import { useState, useCallback, useRef, useEffect } from "react";
import type { ExtractionResult, ExtractionSettings, ExtractionStatus, LlmProgress } from "../api/types";
import { extractProblems, getLlmProgress } from "../api/client";
import { ELAPSED_TICK_INTERVAL, PROGRESS_POLL_INTERVAL } from "../constants";

interface ExtractionState {
  status: ExtractionStatus;
  file: File | null;
  result: ExtractionResult | null;
  error: string | null;
  elapsed: number;
  llmProgress: LlmProgress | null;
}

const INITIAL_STATE: ExtractionState = {
  status: "idle",
  file: null,
  result: null,
  error: null,
  elapsed: 0,
  llmProgress: null,
};

export function useExtraction() {
  const [state, setState] = useState<ExtractionState>(INITIAL_STATE);

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const progressRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startRef = useRef(0);
  const serverUrlRef = useRef("http://localhost:8080");

  useEffect(() => {
    if (state.status === "processing") {
      startRef.current = Date.now();
      setState((s) => ({ ...s, elapsed: 0, llmProgress: null }));

      timerRef.current = setInterval(() => {
        setState((s) => ({
          ...s,
          elapsed: Math.floor((Date.now() - startRef.current) / 1000),
        }));
      }, ELAPSED_TICK_INTERVAL);

      progressRef.current = setInterval(async () => {
        try {
          const progress = await getLlmProgress(serverUrlRef.current);
          setState((s) => ({ ...s, llmProgress: progress }));
        } catch {
          /* ignore polling errors */
        }
      }, PROGRESS_POLL_INTERVAL);
    } else {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      if (progressRef.current) {
        clearInterval(progressRef.current);
        progressRef.current = null;
      }
    }

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (progressRef.current) clearInterval(progressRef.current);
    };
  }, [state.status]);

  const setFile = useCallback((file: File | null) => {
    setState({
      ...INITIAL_STATE,
      status: file ? "ready" : "idle",
      file,
    });
  }, []);

  const extract = useCallback(
    async (settings: ExtractionSettings) => {
      if (!state.file) return;

      serverUrlRef.current = settings.serverUrl;
      setState((s) => ({ ...s, status: "processing", error: null, elapsed: 0, llmProgress: null }));

      try {
        const result = await extractProblems(state.file, settings);
        setState((s) => ({ ...s, status: "done", result, llmProgress: null }));
      } catch (e) {
        const message = e instanceof Error ? e.message : "Unknown error";
        setState((s) => ({ ...s, status: "error", error: message, llmProgress: null }));
      }
    },
    [state.file],
  );

  const reset = useCallback(() => {
    setState(INITIAL_STATE);
  }, []);

  return { ...state, setFile, extract, reset };
}
