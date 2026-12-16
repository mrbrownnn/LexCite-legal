"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ArrowUp, CalendarDays, Square, X } from "lucide-react";

type Props = {
  onSend: (text: string, asOfDate: string | null) => Promise<boolean>;
  onStop: () => void;
  streaming: boolean;
  disabledReason?: string | null;
  autoFocus?: boolean;
};

export function Composer({ onSend, onStop, streaming, disabledReason, autoFocus }: Props) {
  const [text, setText] = useState("");
  const [asOf, setAsOf] = useState<string>("");
  const [showDate, setShowDate] = useState(false);
  const [sending, setSending] = useState(false);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const dateId = useId();
  const hintId = useId();

  // Tự giãn chiều cao
  useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 220) + "px";
  }, [text]);

  useEffect(() => {
    if (autoFocus) taRef.current?.focus();
  }, [autoFocus]);

  const blocked = !!disabledReason;
  const canSend = !streaming && !sending && !blocked && text.trim().length > 0;

  async function submit() {
    if (!canSend) return;
    setSending(true);
    const value = text;
    const ok = await onSend(value, asOf || null);
    setSending(false);
    if (ok) setText((t) => (t === value ? "" : t));
    taRef.current?.focus();
  }

  return (
    <form
      className="mx-auto w-full max-w-3xl"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      {(showDate || asOf) && (
        <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
          <label htmlFor={dateId} className="text-fg-muted">
            Ngày áp dụng pháp luật:
          </label>
          <input
            id={dateId}
            type="date"
            className="input w-auto py-1"
            value={asOf}
            max="2100-12-31"
            onChange={(e) => setAsOf(e.target.value)}
          />
          <button
            type="button"
            className="btn-ghost px-2 py-1 text-xs"
            onClick={() => {
              setAsOf("");
              setShowDate(false);
            }}
          >
            <X className="h-3.5 w-3.5" aria-hidden /> Bỏ chọn
          </button>
        </div>
      )}
      <div className="flex items-end gap-2 rounded-2xl border border-line bg-surface p-2 shadow-sm focus-within:border-brand">
        <button
          type="button"
          className={`btn-icon shrink-0 ${asOf ? "text-brand" : ""}`}
          aria-label="Chọn ngày áp dụng (hỏi theo pháp luật tại một thời điểm)"
          title="Ngày áp dụng"
          aria-pressed={showDate || !!asOf}
          onClick={() => setShowDate((v) => !v)}
        >
          <CalendarDays className="h-4 w-4" />
        </button>
        <label className="sr-only" htmlFor="composer-input">
          Câu hỏi pháp luật của bạn
        </label>
        <textarea
          id="composer-input"
          ref={taRef}
          rows={1}
          value={text}
          aria-describedby={hintId}
          placeholder={disabledReason || "Hỏi mình về pháp luật Việt Nam… (Enter để gửi, Shift+Enter xuống dòng)"}
          className="max-h-[220px] min-h-[36px] flex-1 resize-none bg-transparent px-1 py-1.5 text-[15px] text-fg placeholder:text-fg-muted/80 focus:outline-none"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void submit();
            }
          }}
          maxLength={4000}
        />
        {streaming ? (
          <button type="button" className="btn-secondary h-9 w-9 shrink-0 rounded-full p-0" onClick={onStop} aria-label="Dừng tạo câu trả lời">
            <Square className="h-3.5 w-3.5 fill-current" />
          </button>
        ) : (
          <button type="submit" className="btn-primary h-9 w-9 shrink-0 rounded-full p-0" disabled={!canSend} aria-label="Gửi câu hỏi">
            <ArrowUp className="h-4 w-4" />
          </button>
        )}
      </div>
      <p id={hintId} className="mt-1.5 text-center text-xs text-fg-muted">
        {disabledReason ? disabledReason : "Thông tin tham khảo, không thay thế tư vấn pháp lý. Hãy kiểm tra nguồn trước khi sử dụng."}
      </p>
    </form>
  );
}
