import { useState, useRef, useEffect, useCallback } from "react";
import { MessageSquare, Send, X } from "lucide-react";
import type { ChatMessage } from "../../api/types";
import { sendChat } from "../../api/client";
import { useLocale } from "../../hooks/useLocale";

interface ChatPanelProps {
  context: string;
  serverUrl: string;
  temperature: number;
  onClose: () => void;
  extracting?: boolean;
}

export function ChatPanel({ context, serverUrl, temperature, onClose, extracting }: ChatPanelProps) {
  const { t } = useLocale();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleSend = useCallback(async () => {
    const text = input.trim();
    if (!text || loading || extracting) return;

    const userMsg: ChatMessage = { role: "user", content: text };
    const updated = [...messages, userMsg];
    setMessages(updated);
    setInput("");
    setLoading(true);

    try {
      const reply = await sendChat(updated, context, serverUrl, temperature);
      setMessages((prev) => [...prev, reply]);
    } catch (e) {
      const errMsg = e instanceof Error ? e.message : "Error";
      setMessages((prev) => [...prev, { role: "assistant", content: `${t("status.error")}: ${errMsg}` }]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, messages, context, serverUrl, temperature, extracting, t]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const canSend = input.trim() && !loading && !extracting;

  return (
    <div className="chat-panel">
      <div className="chat-header">
        <div className="chat-header-left">
          <div className="chat-header-ico"><MessageSquare size={14} /></div>
          <span className="chat-header-title">{t("chat.title")}</span>
          {context && <span className="chat-header-badge">{t("chat.withContext")}</span>}
        </div>
        <button className="icon-btn focus-ring" onClick={onClose} aria-label={t("chat.close")}>
          <X size={16} />
        </button>
      </div>

      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <MessageSquare size={32} />
            <p>{t("chat.emptyHint")}</p>
          </div>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`chat-msg ${msg.role}`}>{msg.content}</div>
        ))}
        {loading && (
          <div className="chat-loading">
            <span className="spinner" />
            <span>{t("chat.thinking")}</span>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="chat-input-area">
        {extracting && (
          <div className="chat-busy">
            <span className="spinner" />
            {t("chat.busy")}
          </div>
        )}
        <div className="chat-input-row">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={extracting ? t("chat.placeholderBusy") : t("chat.placeholder")}
            rows={1}
            disabled={extracting}
          />
          <button
            className={`chat-send ${canSend ? "ready" : "disabled"}`}
            onClick={handleSend}
            disabled={!canSend}
          >
            <Send size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}
