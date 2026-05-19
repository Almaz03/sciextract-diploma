import { Sun, Moon } from "lucide-react";
import { useLocale } from "../../hooks/useLocale";

interface ThemeToggleProps {
  theme: "light" | "dark";
  onToggle: () => void;
}

export function ThemeToggle({ theme, onToggle }: ThemeToggleProps) {
  const { t } = useLocale();

  return (
    <button className="theme-btn focus-ring" aria-label={t("theme.toggle")} onClick={onToggle}>
      {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  );
}
