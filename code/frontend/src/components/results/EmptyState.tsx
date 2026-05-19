import { FileSearch } from "lucide-react";
import { useLocale } from "../../hooks/useLocale";

export function EmptyState() {
  const { t } = useLocale();

  return (
    <div className="empty">
      <FileSearch size={52} strokeWidth={1.3} />
      <h3>{t("empty.title")}</h3>
      <p>{t("empty.hint")}</p>
    </div>
  );
}
