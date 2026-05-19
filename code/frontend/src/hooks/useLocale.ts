import { useState, useEffect, useCallback, createContext, useContext } from "react";

export type Locale = "ru" | "en";

const translations = {
  // Layout
  "sidebar.collapse": { ru: "Свернуть", en: "Collapse" },
  "sidebar.expand": { ru: "Развернуть", en: "Expand" },
  "sidebar.footer": { ru: "МАИ (НИУ) каф. 304 · 2026", en: "MAI (NRU) dept. 304 · 2026" },

  // Connection
  "conn.connected": { ru: "LLM подключена", en: "LLM connected" },
  "conn.offline": { ru: "LLM не подключена", en: "LLM offline" },

  // Parameters
  "params.title": { ru: "Параметры", en: "Parameters" },
  "params.temperature": { ru: "Температура", en: "Temperature" },
  "params.strategy": { ru: "Стратегия", en: "Strategy" },
  "params.sectionsOnly": { ru: "ТОЛЬКО СЕКЦИИ", en: "SECTIONS ONLY" },
  "params.verification": { ru: "ВЕРИФИКАЦИЯ", en: "VERIFICATION" },
  "params.analysisMode": { ru: "Режим анализа", en: "Analysis Mode" },

  // Strategy titles
  "strategyTitle.focused": { ru: "Фокусная", en: "Focused" },
  "strategyTitle.balanced": { ru: "Сбалансированная", en: "Balanced" },
  "strategyTitle.exhaustive": { ru: "Исчерпывающая", en: "Exhaustive" },
  "strategyTitle.markers": { ru: "Маркеры", en: "Markers" },

  // Strategy descriptions
  "strategy.focused": { ru: "Одна главная проблема", en: "One main problem" },
  "strategy.balanced": { ru: "Главная + до 2 подпроблем", en: "Main + up to 2 sub-problems" },
  "strategy.exhaustive": { ru: "Все проблемы", en: "All problems" },
  "strategy.markers": { ru: "Поиск по GAP-маркерам (however, limitation...)", en: "GAP-marker search (however, limitation...)" },

  // Document
  "doc.title": { ru: "Документ", en: "Document" },

  // Main panel
  "main.title": { ru: "Анализ научных статей", en: "Scientific Paper Analysis" },
  "main.subtitle": { ru: "Загрузите PDF и извлеките ключевые исследовательские проблемы с помощью Gemma 3 12B.", en: "Upload a PDF and extract key research problems using Gemma 3 12B." },

  // Upload
  "upload.dropText": { ru: "Перетащите PDF или нажмите для выбора", en: "Drag PDF or click to select" },
  "upload.hint": { ru: "Поддерживаются файлы PDF до 50 MB", en: "PDF files up to 50 MB supported" },
  "upload.remove": { ru: "Удалить файл", en: "Remove file" },

  // Actions
  "action.extract": { ru: "Извлечь проблемы", en: "Extract Problems" },
  "action.extracting": { ru: "Идёт анализ...", en: "Analyzing..." },
  "action.chat": { ru: "Чат", en: "Chat" },

  // Status
  "status.done": { ru: "Анализ завершён", en: "Analysis complete" },
  "status.error": { ru: "Ошибка", en: "Error" },
  "status.promptPhase": { ru: "Обработка промпта", en: "Processing prompt" },
  "status.genPhase": { ru: "Генерация ответа", en: "Generating response" },
  "status.verifyPhase": { ru: "Верификация результата", en: "Verifying result" },
  "status.processing": { ru: "Обработка...", en: "Processing..." },
  "status.chunks": { ru: "чанков", en: "chunks" },
  "status.tokens": { ru: "токенов", en: "tokens" },
  "status.problems": { ru: "проблем", en: "problems" },

  // Results
  "results.tab.formatted": { ru: "Результаты", en: "Results" },
  "results.tab.json": { ru: "JSON", en: "JSON" },
  "results.metricsTitle": { ru: "Метрики качества", en: "Quality Metrics" },

  // Problem types
  "problem.primary": { ru: "Главная проблема", en: "Primary Problem" },
  "problem.secondary": { ru: "Подпроблема", en: "Sub-problem" },
  "problem.background": { ru: "Фоновая проблема", en: "Background Problem" },

  // Metrics
  "metric.perplexity": { ru: "Перплексия", en: "Perplexity" },
  "metric.similarity": { ru: "Сходство с текстом", en: "Text Similarity" },
  "metric.confidence": { ru: "Уверенность", en: "Confidence" },
  "metric.pplHigh": { ru: "Высокая уверенность", en: "High confidence" },
  "metric.pplMed": { ru: "Средняя", en: "Medium" },
  "metric.pplLow": { ru: "Низкая", en: "Low" },
  "metric.simFull": { ru: "Полная связь", en: "Full relevance" },
  "metric.simPartial": { ru: "Частичная связь", en: "Partial relevance" },
  "metric.simWeak": { ru: "Слабая связь", en: "Weak relevance" },
  "metric.confHigh": { ru: "Высокое качество", en: "High quality" },
  "metric.confMed": { ru: "Среднее", en: "Medium" },
  "metric.confLow": { ru: "Низкое", en: "Low" },

  // Empty
  "empty.title": { ru: "Нет результатов", en: "No Results" },
  "empty.hint": { ru: "Загрузите PDF научной статьи и нажмите «Извлечь проблемы» для анализа.", en: "Upload a scientific paper PDF and click \"Extract Problems\" to analyze." },

  // Chat
  "chat.title": { ru: "Чат с нейросетью", en: "Chat with AI" },
  "chat.withContext": { ru: "с контекстом", en: "with context" },
  "chat.close": { ru: "Закрыть чат", en: "Close chat" },
  "chat.emptyHint": { ru: "Задайте вопрос по документу", en: "Ask a question about the document" },
  "chat.thinking": { ru: "Думаю...", en: "Thinking..." },
  "chat.busy": { ru: "LLM занят — чат временно недоступен", en: "LLM is busy — chat temporarily unavailable" },
  "chat.placeholderBusy": { ru: "Дождитесь завершения...", en: "Wait for completion..." },
  "chat.placeholder": { ru: "Введите вопрос...", en: "Enter a question..." },

  // Theme
  "theme.toggle": { ru: "Переключить тему", en: "Toggle theme" },
} as const;

export type TranslationKey = keyof typeof translations;

function getTranslation(key: TranslationKey, locale: Locale): string {
  return translations[key][locale];
}

interface LocaleContextValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: TranslationKey) => string;
}

export const LocaleContext = createContext<LocaleContextValue>({
  locale: "ru",
  setLocale: () => {},
  t: (key) => translations[key].ru,
});

export function useLocaleProvider() {
  const [locale, setLocaleState] = useState<Locale>(() => {
    if (typeof window !== "undefined") {
      const stored = localStorage.getItem("locale");
      if (stored === "ru" || stored === "en") return stored;
    }
    return "ru";
  });

  useEffect(() => {
    localStorage.setItem("locale", locale);
    document.documentElement.setAttribute("lang", locale);
  }, [locale]);

  const setLocale = useCallback((l: Locale) => setLocaleState(l), []);
  const t = useCallback((key: TranslationKey) => getTranslation(key, locale), [locale]);

  return { locale, setLocale, t };
}

export function useLocale() {
  return useContext(LocaleContext);
}
