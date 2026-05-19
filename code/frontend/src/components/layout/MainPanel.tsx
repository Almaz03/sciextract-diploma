import { useEffect, useState } from "react";
import { Sparkles, MessageSquare } from "lucide-react";
import type { ExtractionResult, ExtractionStatus, LlmProgress } from "../../api/types";
import { useLocale } from "../../hooks/useLocale";
import { ThemeToggle } from "../ui/ThemeToggle";
import { LocaleToggle } from "../ui/LocaleToggle";
import { UploadZone } from "../upload/UploadZone";
import { StatusBar } from "../status/StatusBar";
import { ChatPanel } from "../chat/ChatPanel";
import { ProblemCard } from "../results/ProblemCard";
import { MetricsPanel } from "../results/MetricsPanel";
import { JsonView } from "../results/JsonView";
import { ResultTabs } from "../results/ResultTabs";
import { EmptyState } from "../results/EmptyState";
import { LoadingSkeleton } from "../results/LoadingSkeleton";

interface MainPanelProps {
  theme: "light" | "dark";
  onToggleTheme: () => void;
  file: File | null;
  onFileSelect: (file: File | null) => void;
  status: ExtractionStatus;
  result: ExtractionResult | null;
  error: string | null;
  elapsed: number;
  llmProgress: LlmProgress | null;
  onExtract: () => void;
  paperContext: string;
  serverUrl: string;
  temperature: number;
}

export function MainPanel({
  theme, onToggleTheme, file, onFileSelect,
  status, result, error, elapsed, llmProgress,
  onExtract, paperContext, serverUrl, temperature,
}: MainPanelProps) {
  const { t } = useLocale();
  const [activeTab, setActiveTab] = useState<"formatted" | "json">("formatted");
  const [chatActive, setChatActive] = useState(false);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);

  const isProcessing = status === "processing";
  const hasResults = status === "done" && result != null;
  const showEmpty = status !== "done" && status !== "processing" && status !== "error";

  useEffect(() => {
    if (!file) {
      setPdfUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPdfUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return (
    <main className="main">
      <div className="main-inner">
        <div className="top-bar">
          <LocaleToggle />
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
        </div>

        <h2 className="page-title">{t("main.title")}</h2>
        <p className="page-sub">{t("main.subtitle")}</p>

        <UploadZone file={file} onFileSelect={onFileSelect} />

        <div className="actions">
          <button
            className="btn-primary focus-ring"
            disabled={!file || isProcessing}
            onClick={onExtract}
          >
            <Sparkles size={15} strokeWidth={2} />
            {isProcessing ? t("action.extracting") : t("action.extract")}
          </button>
          <button
            className={`btn-secondary focus-ring ${chatActive ? "active" : ""}`}
            onClick={() => setChatActive((v) => !v)}
          >
            <MessageSquare size={15} /> {t("action.chat")}
          </button>
        </div>

        {chatActive && (
          <ChatPanel
            context={paperContext}
            serverUrl={serverUrl}
            temperature={temperature}
            onClose={() => setChatActive(false)}
            extracting={isProcessing}
          />
        )}

        <StatusBar
          status={status}
          result={result}
          error={error}
          elapsed={elapsed}
          llmProgress={llmProgress}
        />

        {hasResults && (
          <>
            <ResultTabs activeTab={activeTab} onTabChange={setActiveTab} />

            {activeTab === "formatted" ? (
              <>
                <div className="problem-list">
                  {result.problems.map((p, i) => (
                    <ProblemCard key={p.id} problem={p} index={i} pdfUrl={pdfUrl} />
                  ))}
                </div>
                <MetricsPanel metrics={result.metrics} />
              </>
            ) : (
              <JsonView data={result} />
            )}
          </>
        )}

        {showEmpty && <EmptyState />}
        {isProcessing && <LoadingSkeleton />}
      </div>
    </main>
  );
}
