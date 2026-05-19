import { useState, useCallback } from "react";
import { ChevronLeft } from "lucide-react";
import type { ExtractionSettings } from "./api/types";
import { useTheme } from "./hooks/useTheme";
import { useExtraction } from "./hooks/useExtraction";
import { useLocaleProvider, LocaleContext } from "./hooks/useLocale";
import { parsePdf } from "./api/client";
import { DEFAULT_SETTINGS } from "./constants";
import { Sidebar } from "./components/layout/Sidebar";
import { MainPanel } from "./components/layout/MainPanel";

export default function App() {
  const { theme, toggleTheme } = useTheme();
  const extraction = useExtraction();
  const localeCtx = useLocaleProvider();
  const [paperContext, setPaperContext] = useState("");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [settings, setSettings] = useState<ExtractionSettings>(DEFAULT_SETTINGS);

  const handleSettingsChange = useCallback((patch: Partial<ExtractionSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  }, []);

  const handleFileSelect = useCallback(
    async (file: File | null) => {
      extraction.setFile(file);
      if (file) {
        try {
          const parsed = await parsePdf(file);
          setPaperContext(parsed.text);
        } catch {
          setPaperContext("");
        }
      } else {
        setPaperContext("");
      }
    },
    [extraction],
  );

  const handleExtract = useCallback(() => {
    extraction.extract(settings);
  }, [extraction, settings]);

  return (
    <LocaleContext.Provider value={localeCtx}>
      <div className={`app ${sidebarCollapsed ? "collapsed" : ""}`}>
        <Sidebar
          settings={settings}
          onSettingsChange={handleSettingsChange}
          result={extraction.result}
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        />
        <MainPanel
          theme={theme}
          onToggleTheme={toggleTheme}
          file={extraction.file}
          onFileSelect={handleFileSelect}
          status={extraction.status}
          result={extraction.result}
          error={extraction.error}
          elapsed={extraction.elapsed}
          llmProgress={extraction.llmProgress}
          onExtract={handleExtract}
          paperContext={paperContext}
          serverUrl={settings.serverUrl}
          temperature={settings.temperature}
        />
        <button
          className="reopen-btn"
          aria-label="Expand sidebar"
          onClick={() => setSidebarCollapsed(false)}
        >
          <ChevronLeft size={16} />
        </button>
      </div>
    </LocaleContext.Provider>
  );
}
