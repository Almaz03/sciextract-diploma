import { List, Code } from "lucide-react";
import { useLocale } from "../../hooks/useLocale";

type TabId = "formatted" | "json";

interface ResultTabsProps {
  activeTab: TabId;
  onTabChange: (tab: TabId) => void;
}

export function ResultTabs({ activeTab, onTabChange }: ResultTabsProps) {
  const { t } = useLocale();

  return (
    <div className="tabs" role="tablist">
      <button
        className={`tab focus-ring ${activeTab === "formatted" ? "active" : ""}`}
        onClick={() => onTabChange("formatted")}
        role="tab"
      >
        <List size={14} /> {t("results.tab.formatted")}
      </button>
      <button
        className={`tab focus-ring ${activeTab === "json" ? "active" : ""}`}
        onClick={() => onTabChange("json")}
        role="tab"
      >
        <Code size={14} /> {t("results.tab.json")}
      </button>
    </div>
  );
}
