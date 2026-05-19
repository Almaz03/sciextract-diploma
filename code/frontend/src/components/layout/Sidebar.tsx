import { useState, useEffect, useCallback } from "react";
import { Microscope, ChevronLeft, Wifi, WifiOff, Settings, FileText, ShieldCheck } from "lucide-react";
import type { ExtractionSettings, ExtractionResult } from "../../api/types";
import { checkHealth } from "../../api/client";
import { STRATEGIES, HEALTH_POLL_INTERVAL } from "../../constants";
import { useLocale } from "../../hooks/useLocale";
import type { TranslationKey } from "../../hooks/useLocale";
import { Toggle } from "../ui/Toggle";

const STRATEGY_TITLE_KEYS: Record<string, TranslationKey> = {
  focused: "strategyTitle.focused",
  balanced: "strategyTitle.balanced",
  exhaustive: "strategyTitle.exhaustive",
  markers: "strategyTitle.markers",
};

const STRATEGY_DESC_KEYS: Record<string, TranslationKey> = {
  focused: "strategy.focused",
  balanced: "strategy.balanced",
  exhaustive: "strategy.exhaustive",
  markers: "strategy.markers",
};

interface SidebarProps {
  settings: ExtractionSettings;
  onSettingsChange: (patch: Partial<ExtractionSettings>) => void;
  result: ExtractionResult | null;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

export function Sidebar({ settings, onSettingsChange, result, collapsed, onToggleCollapse }: SidebarProps) {
  const { t } = useLocale();
  const [connected, setConnected] = useState(false);
  const [modelName, setModelName] = useState<string | null>(null);

  const poll = useCallback(async () => {
    try {
      const health = await checkHealth(settings.serverUrl);
      setConnected(health.llm_server === "reachable");
      setModelName(health.model_name ?? null);
    } catch {
      setConnected(false);
      setModelName(null);
    }
  }, [settings.serverUrl]);

  useEffect(() => {
    poll();
    const id = setInterval(poll, HEALTH_POLL_INTERVAL);
    return () => clearInterval(id);
  }, [poll]);

  const tempPercent = settings.temperature * 100;

  return (
    <aside className={`sidebar ${collapsed ? "collapsed" : ""}`}>
      {/* Brand */}
      <div className="brand">
        <div className="brand-mark"><Microscope size={18} strokeWidth={2} /></div>
        <div className="brand-text">
          <div className="brand-title">SciExtract</div>
          <div className="brand-sub">{modelName ?? "—"}</div>
        </div>
        <button
          className="icon-btn focus-ring"
          aria-label={collapsed ? t("sidebar.expand") : t("sidebar.collapse")}
          onClick={onToggleCollapse}
        >
          <ChevronLeft size={16} />
        </button>
      </div>

      {/* Connection Status */}
      <div className="section">
        <div className="conn-status">
          <span className={`dot ${connected ? "ok" : "err"}`} />
          {connected
            ? <Wifi size={14} style={{ color: "var(--success)" }} />
            : <WifiOff size={14} style={{ color: "var(--error)" }} />
          }
          <span className={connected ? "conn-ok" : "conn-err"}>
            {connected ? t("conn.connected") : t("conn.offline")}
          </span>
        </div>
        {modelName && <div className="model-name">{modelName}</div>}
      </div>

      {/* Parameters */}
      <div className="section">
        <div className="label">{t("params.title")}</div>
        <div className="slider-row">
          <span className="slider-label">{t("params.temperature")}</span>
          <span className="slider-value">{settings.temperature.toFixed(2)}</span>
        </div>
        <input
          type="range"
          min="0"
          max="1"
          step="0.05"
          value={settings.temperature}
          style={{ "--p": `${tempPercent}%` } as React.CSSProperties}
          onChange={(e) => onSettingsChange({ temperature: parseFloat(e.target.value) })}
        />

        <div className="label" style={{ marginTop: 16 }}>
          <Settings size={12} /> {t("params.strategy")}
        </div>
        <div className="strategy-list">
          {STRATEGIES.map((st) => (
            <button
              key={st.id}
              className={`strategy-item focus-ring ${settings.promptStrategy === st.id ? "active" : ""}`}
              onClick={() => onSettingsChange({ promptStrategy: st.id })}
            >
              <div className="s-title">{t(STRATEGY_TITLE_KEYS[st.id])}</div>
              <div className="s-desc">{t(STRATEGY_DESC_KEYS[st.id])}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Analysis mode */}
      <div className="section">
        <div className="label">{t("params.analysisMode")}</div>
        <Toggle
          icon={<FileText size={15} />}
          label={t("params.sectionsOnly")}
          checked={settings.sectionsOnly}
          onChange={() => onSettingsChange({ sectionsOnly: !settings.sectionsOnly })}
        />
        <Toggle
          icon={<ShieldCheck size={15} />}
          label={t("params.verification")}
          checked={settings.useVerification}
          onChange={() => onSettingsChange({ useVerification: !settings.useVerification })}
        />
      </div>

      {/* Doc info */}
      {result && (
        <div className="section">
          <div className="label">{t("doc.title")}</div>
          <div className="doc-info">
            <div className="doc-title">{result.source.title || result.source.filename}</div>
            {result.source.authors.length > 0 && (
              <div className="doc-authors">{result.source.authors.join(", ")}</div>
            )}
            <div className="doc-stats">
              {result.metadata.processing_time_sec.toFixed(1)}s · {result.metadata.model}
            </div>
          </div>
        </div>
      )}

      <div className="side-footer">{t("sidebar.footer")}</div>
    </aside>
  );
}
