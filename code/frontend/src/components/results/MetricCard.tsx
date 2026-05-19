import type { ReactNode } from "react";
import { Check } from "lucide-react";

interface MetricCardProps {
  icon: ReactNode;
  iconVariant: "a" | "b" | "c";
  label: string;
  value: string;
  percentage: number;
  qualityText: string;
}

export function MetricCard({ icon, iconVariant, label, value, percentage, qualityText }: MetricCardProps) {
  return (
    <div className="metric">
      <div className="metric-head">
        <div className={`metric-ico ${iconVariant}`}>{icon}</div>
        <div className="metric-label">{label}</div>
      </div>
      <div className="metric-value">{value}</div>
      <div className="metric-pb">
        <div className="fill" style={{ width: `${percentage}%` }} />
      </div>
      <div className="metric-qual">
        <Check size={12} /> {qualityText}
      </div>
    </div>
  );
}
