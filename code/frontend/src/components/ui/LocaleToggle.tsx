import { useLocale } from "../../hooks/useLocale";

export function LocaleToggle() {
  const { locale, setLocale } = useLocale();

  return (
    <button
      className="theme-btn focus-ring"
      aria-label="Switch language"
      onClick={() => setLocale(locale === "ru" ? "en" : "ru")}
    >
      <span style={{ fontSize: 13, fontWeight: 600, letterSpacing: "-0.02em" }}>
        {locale === "ru" ? "EN" : "RU"}
      </span>
    </button>
  );
}
