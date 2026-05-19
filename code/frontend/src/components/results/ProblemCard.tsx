import { ExternalLink, FileText, Star, Circle, Dot } from "lucide-react";
import type { Problem, ProblemType } from "../../api/types";
import { useLocale } from "../../hooks/useLocale";
import type { TranslationKey } from "../../hooks/useLocale";

function confidenceColor(value: number): string {
  if (value >= 0.7) return "var(--success)";
  if (value >= 0.5) return "var(--warn)";
  return "var(--error)";
}

const TYPE_LABEL_KEYS: Record<ProblemType, TranslationKey> = {
  primary: "problem.primary",
  secondary: "problem.secondary",
  background: "problem.background",
};

const TYPE_ICONS: Record<ProblemType, typeof Star> = {
  primary: Star,
  secondary: Circle,
  background: Dot,
};

interface ProblemCardProps {
  problem: Problem;
  index: number;
  pdfUrl?: string | null;
}

export function ProblemCard({ problem, index, pdfUrl }: ProblemCardProps) {
  const { t } = useLocale();
  const color = confidenceColor(problem.confidence);
  const TypeIcon = TYPE_ICONS[problem.type];
  const page = problem.page_start && problem.page_start > 0 ? problem.page_start : null;
  const pageLabel = page && problem.page_end && problem.page_end > page
    ? `pp. ${page}-${problem.page_end}`
    : page
      ? `p. ${page}`
      : null;
  const pdfHref = pdfUrl && page ? `${pdfUrl}#page=${page}` : pdfUrl;

  return (
    <article className={`problem ${problem.type}`} style={{ animationDelay: `${index * 70}ms` }}>
      <header className="problem-head">
        <span className="id-badge">#{problem.id}</span>
        <span className="type-pill">
          <TypeIcon size={11} />
          {t(TYPE_LABEL_KEYS[problem.type])}
        </span>
        <div className="confidence">
          <div className="conf-bar">
            <div className="fill" style={{ width: `${problem.confidence * 100}%`, background: color }} />
          </div>
          <span className="conf-val" style={{ color }}>
            {Math.round(problem.confidence * 100)}%
          </span>
        </div>
      </header>
      <p className="problem-text">{problem.problem}</p>
      {problem.evidence && <blockquote className="evidence">«{problem.evidence}»</blockquote>}
      <div className="evidence-meta">
        {problem.section && <span className="section-tag">{problem.section}</span>}
        {pageLabel && (
          pdfHref ? (
            <a className="pdf-link" href={pdfHref} target="_blank" rel="noreferrer">
              <FileText size={12} />
              {pageLabel}
              <ExternalLink size={11} />
            </a>
          ) : (
            <span className="section-tag">{pageLabel}</span>
          )
        )}
      </div>
    </article>
  );
}
