import { Clock, CheckCircle, AlertCircle } from "lucide-react";
import type { ExtractionResult, ExtractionStatus, LlmProgress } from "../../api/types";
import { useLocale } from "../../hooks/useLocale";

interface StatusBarProps {
  status: ExtractionStatus;
  result: ExtractionResult | null;
  error: string | null;
  elapsed: number;
  llmProgress: LlmProgress | null;
}

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = String(seconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

export function StatusBar({ status, result, error, elapsed, llmProgress }: StatusBarProps) {
  const { t } = useLocale();

  if (status === "processing") {
    const progressRaw = llmProgress?.progress ?? 0;
    const progressPct = Math.round(progressRaw * 100);
    const tokensGen = llmProgress?.tokens_generated ?? 0;

    const phaseText = llmProgress?.phase === "prompt"
      ? t("status.promptPhase")
      : llmProgress?.phase === "generation"
        ? t("status.genPhase")
        : t("status.processing");

    return (
      <div className="status-card processing">
        <div className="progress-bar">
          <div className="fill" style={{ width: `${progressPct}%` }} />
        </div>
        <div className="status-body">
          <div className="status-row1">
            <div className="phase">
              <span className="spinner" />
              <span>{phaseText}</span>
            </div>
            <div className="elapsed">
              <Clock size={13} />
              <span>{formatTime(elapsed)}</span>
            </div>
          </div>
          <div className="stat-pills">
            <span className="pill"><b>{progressPct}%</b></span>
            <span className="pill">{t("status.tokens")} <b>{tokensGen}</b></span>
          </div>
        </div>
      </div>
    );
  }

  if (status === "done" && result) {
    const { metadata, problems } = result;
    const speed = metadata.tokens_output > 0 && metadata.processing_time_sec > 0
      ? metadata.tokens_output / metadata.processing_time_sec
      : null;

    return (
      <div className="status-card done">
        <div className="status-body">
          <div className="done-row">
            <CheckCircle size={18} />
            <span>{t("status.done")}</span>
          </div>
          <div className="stat-pills" style={{ marginTop: 12 }}>
            <span className="pill"><Clock size={11} /> ≈ {metadata.processing_time_sec.toFixed(1)} сек</span>
            <span className="pill">{t("status.chunks")} <b>{metadata.chunks_processed}</b></span>
            <span className="pill">{t("status.tokens")} <b>{metadata.tokens_output}</b></span>
            {speed !== null && (
              <span className="pill">≈ <b>{speed.toFixed(2)}</b> t/s</span>
            )}
            <span className="pill ok">{t("status.problems")} <b>{problems.length}</b></span>
          </div>
        </div>
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="status-card error">
        <div className="status-body">
          <div className="error-row">
            <AlertCircle size={18} />
            <span>{t("status.error")}</span>
          </div>
          <div className="error-msg">{error}</div>
        </div>
      </div>
    );
  }

  return null;
}
