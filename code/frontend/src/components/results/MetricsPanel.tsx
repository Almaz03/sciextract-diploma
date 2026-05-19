import { Brain, GitCompareArrows, ShieldCheck } from "lucide-react";
import type { Metrics } from "../../api/types";
import { useLocale } from "../../hooks/useLocale";
import { MetricCard } from "./MetricCard";

interface MetricsPanelProps {
  metrics: Metrics;
}

export function MetricsPanel({ metrics }: MetricsPanelProps) {
  const { t } = useLocale();
  const { perplexity, context_similarity, avg_confidence } = metrics;

  if (perplexity == null && context_similarity == null && avg_confidence == null) {
    return null;
  }

  const pplQual = (v: number) => v < 5 ? t("metric.pplHigh") : v < 15 ? t("metric.pplMed") : t("metric.pplLow");
  const simQual = (v: number) => v > 0.7 ? t("metric.simFull") : v > 0.5 ? t("metric.simPartial") : t("metric.simWeak");
  const confQual = (v: number) => v > 0.7 ? t("metric.confHigh") : v > 0.5 ? t("metric.confMed") : t("metric.confLow");

  return (
    <div className="metrics">
      <div className="label">{t("results.metricsTitle")}</div>
      <div className="metric-grid">
        {perplexity != null && (
          <MetricCard
            icon={<Brain size={15} />}
            iconVariant="a"
            label={t("metric.perplexity")}
            value={perplexity.toFixed(2)}
            percentage={Math.min(100, Math.max(0, 100 - (perplexity - 1) * 5))}
            qualityText={pplQual(perplexity)}
          />
        )}
        {context_similarity != null && (
          <MetricCard
            icon={<GitCompareArrows size={15} />}
            iconVariant="b"
            label={t("metric.similarity")}
            value={`${Math.round(context_similarity * 100)}%`}
            percentage={context_similarity * 100}
            qualityText={simQual(context_similarity)}
          />
        )}
        {avg_confidence != null && (
          <MetricCard
            icon={<ShieldCheck size={15} />}
            iconVariant="c"
            label={t("metric.confidence")}
            value={avg_confidence.toFixed(2)}
            percentage={avg_confidence * 100}
            qualityText={confQual(avg_confidence)}
          />
        )}
      </div>
    </div>
  );
}
