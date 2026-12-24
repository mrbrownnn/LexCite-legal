"use client";

import { useState } from "react";
import {
  AlertTriangle,
  BookOpenText,
  FileDown,
  FileText,
  Info,
  Pencil,
  RefreshCw,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import type { ChatMessage } from "./useChat";
import { AnswerMarkdown } from "./AnswerMarkdown";
import { tidyAnswer } from "@/lib/answerText";
import { CopyButton } from "@/components/ui/CopyButton";
import { useT } from "@/lib/i18n/I18nProvider";
import { splitCitedSources } from "@/lib/citations";

const PHASE_LABEL = {
  thinking: "chat.phase.thinking",
  searching: "chat.phase.searching",
  writing: "chat.phase.writing",
} as const;

export function UserMessage({
  message,
  canEdit,
  onEdit,
}: {
  message: ChatMessage;
  canEdit?: boolean;
  onEdit?: (text: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);
  const t = useT();
  if (editing) {
    return (
      <form
        className="ml-auto w-full max-w-[85%] space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim()) {
            onEdit?.(draft.trim());
            setEditing(false);
          }
        }}
      >
        <label className="sr-only" htmlFor={`edit-${message.key}`}>
          {t("chat.editQuestion")}
        </label>
        <textarea
          id={`edit-${message.key}`}
          className="input min-h-24"
          value={draft}
          autoFocus
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setEditing(false);
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={() => setEditing(false)}>
            {t("common.cancel")}
          </button>
          <button type="submit" className="btn-primary">
            {t("chat.resend")}
          </button>
        </div>
      </form>
    );
  }
  return (
    <div className="group ml-auto flex max-w-[85%] items-start gap-1">
      {canEdit && message.id && (
        <button
          className="btn-icon mt-1 opacity-100 md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100"
          aria-label={t("chat.editQuestion")}
          title={t("chat.editQuestion")}
          onClick={() => {
            setDraft(message.content);
            setEditing(true);
          }}
        >
          <Pencil className="h-3.5 w-3.5" />
        </button>
      )}
      <div className="whitespace-pre-wrap rounded-2xl rounded-tr-md bg-surface-3 px-4 py-2.5 text-[15px] leading-relaxed">
        {message.content}
      </div>
    </div>
  );
}

type AssistantProps = {
  message: ChatMessage;
  isLast: boolean;
  busy: boolean;
  readOnly?: boolean;
  onCite: (n: number) => void;
  onShowSources: () => void;
  onAsk?: (text: string) => void;
  onRegenerate?: () => void;
  onFeedback?: (value: 1 | -1, note?: string) => Promise<void>;
  onExport?: (format: "pdf" | "docx") => void;
};

export function AssistantMessage({
  message,
  isLast,
  busy,
  readOnly,
  onCite,
  onShowSources,
  onAsk,
  onRegenerate,
  onFeedback,
  onExport,
}: AssistantProps) {
  const [noteOpen, setNoteOpen] = useState(false);
  const [note, setNote] = useState("");
  const [thanks, setThanks] = useState(false);
  const t = useT();
  const p = message.payload;
  const validNumbers = message.sources.map((s) => s.n);
  const citedCount = splitCitedSources(message.sources, message.content, p?.cited).cited.length;
  const final = !message.streaming && !!p;

  return (
    // Lưu ý pháp lý không lặp lại dưới từng câu trả lời: chỉ một dòng dưới ô nhập (Composer); file xuất vẫn có.
    <div className="space-y-3" lang={p?.lang ?? message.understanding?.lang} data-answer-final={final ? "" : undefined}>
      {message.streaming && message.understanding?.standalone_question && (
        <p className="text-xs text-fg-muted">
          {t("chat.understood")} <em>{message.understanding.standalone_question}</em>
          {message.understanding.as_of_date && <> · {t("chat.asOf", { date: message.understanding.as_of_date })}</>}
        </p>
      )}

      {message.content ? (
        <AnswerMarkdown content={message.content} validNumbers={validNumbers} onCite={onCite} streaming={message.streaming} />
      ) : message.streaming ? (
        <p className="flex items-center gap-2 text-sm text-fg-muted" role="status">
          <span className="inline-flex gap-1" aria-hidden>
            <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand [animation-delay:-0.3s]" />
            <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand [animation-delay:-0.15s]" />
            <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand" />
          </span>
          {t(PHASE_LABEL[message.phase ?? "thinking"])}
        </p>
      ) : null}

      {message.stopped && <p className="text-xs text-fg-muted">{t("chat.stopped")}</p>}
      {message.error && (
        <p className="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-200" role="alert">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {message.error}
        </p>
      )}

      {/* Ghi chú trạng thái */}
      {final && p.status === "partially_verified" && (
        <div className="rounded-lg border border-amber-300/70 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
          <p className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            {t("chat.status.partial")}
          </p>
          {p.verification?.failed?.length ? (
            <details className="mt-1 pl-6 text-xs">
              <summary className="cursor-pointer">{t("chat.details")}</summary>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {p.verification.failed.map((f, i) => (
                  <li key={i}>
                    “{f.text}” — {f.reasons.join("; ")}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </div>
      )}
      {final && p.status === "no_basis" && (
        <p className="flex items-start gap-2 rounded-lg bg-surface-2 px-3 py-2 text-sm text-fg-muted">
          <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {t("chat.status.noBasis")}
        </p>
      )}
      {final && p.status === "llm_unavailable" && (
        <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {t("chat.status.llmUnavailable")}
        </p>
      )}
      {final && p.status === "retrieval_only" && (
        <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {t("chat.status.retrievalOnly")}
        </p>
      )}
      {final && p.status === "refused" && (
        <p className="flex items-start gap-2 rounded-lg bg-surface-2 px-3 py-2 text-sm text-fg-muted">
          <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {t("chat.status.refused")}
        </p>
      )}
      {final && p.status === "out_of_scope" && (
        <p className="flex items-start gap-2 rounded-lg bg-surface-2 px-3 py-2 text-sm text-fg-muted">
          <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          {t("chat.status.outOfScope")}
        </p>
      )}
      {final && p.status === "regenerated" && (
        <p className="text-xs text-fg-muted">{t("chat.status.regenerated")}</p>
      )}

      {/* Câu hỏi làm rõ */}
      {final && p.clarify && (
        <div className="rounded-xl border border-line bg-surface-2 p-3">
          <p className="mb-2 text-sm font-medium">{p.clarify.question}</p>
          <div className="flex flex-wrap gap-2">
            {p.clarify.options.map((o) => (
              <button key={o} className="chip" disabled={!isLast || busy || readOnly} onClick={() => onAsk?.(o)}>
                {o}
              </button>
            ))}
          </div>
        </div>
      )}

      {message.sources.length > 0 && (
        <button className="btn-secondary px-3 py-1.5 text-xs" onClick={onShowSources}>
          <BookOpenText className="h-3.5 w-3.5" aria-hidden />
          {citedCount > 0
            ? t("chat.showSources", { count: citedCount })
            : t("chat.showRelatedSources", { count: message.sources.length })}
        </button>
      )}

      {/* Thao tác */}
      {final && !readOnly && (
        <div className="flex flex-wrap items-center gap-0.5 text-fg-muted">
          <CopyButton text={tidyAnswer(message.content)} label={t("chat.copyAnswer")} />
          {onFeedback && (
          <>
          <button
            className={`btn-icon ${message.feedback === 1 ? "text-brand" : ""}`}
            aria-label={t("chat.helpful")}
            aria-pressed={message.feedback === 1}
            title={t("chat.helpfulShort")}
            onClick={async () => {
              await onFeedback?.(1);
              setNoteOpen(false);
              setThanks(true);
            }}
          >
            <ThumbsUp className="h-4 w-4" />
          </button>
          <button
            className={`btn-icon ${message.feedback === -1 ? "text-red-600" : ""}`}
            aria-label={t("chat.notHelpful")}
            aria-pressed={message.feedback === -1}
            aria-expanded={noteOpen}
            title={t("chat.notHelpfulShort")}
            onClick={() => setNoteOpen((v) => !v)}
          >
            <ThumbsDown className="h-4 w-4" />
          </button>
          </>
          )}
          {isLast && onRegenerate && (
            <button className="btn-icon" aria-label={t("chat.regenerate")} title={t("chat.regenerateShort")} disabled={busy} onClick={onRegenerate}>
              <RefreshCw className="h-4 w-4" />
            </button>
          )}
          {onExport && (
            <>
              <button className="btn-ghost px-2 py-1 text-xs" onClick={() => onExport("pdf")} aria-label={t("chat.exportPdf")}>
                <FileDown className="h-3.5 w-3.5" aria-hidden /> PDF
              </button>
              <button className="btn-ghost px-2 py-1 text-xs" onClick={() => onExport("docx")} aria-label={t("chat.exportDocx")}>
                <FileText className="h-3.5 w-3.5" aria-hidden /> DOCX
              </button>
            </>
          )}
          {thanks && <span className="ml-2 text-xs">{t("chat.thanks")}</span>}
        </div>
      )}
      {noteOpen && (
        <form
          className="space-y-2 rounded-xl border border-line p-3"
          onSubmit={async (e) => {
            e.preventDefault();
            await onFeedback?.(-1, note.trim() || undefined);
            setNoteOpen(false);
            setThanks(true);
          }}
        >
          <label htmlFor={`fb-${message.key}`} className="label">
            {t("chat.feedbackLabel")}
          </label>
          <textarea
            id={`fb-${message.key}`}
            className="input min-h-20"
            value={note}
            maxLength={2000}
            placeholder={t("chat.feedbackPlaceholder")}
            onChange={(e) => setNote(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <button type="button" className="btn-ghost" onClick={() => setNoteOpen(false)}>
              {t("common.cancel")}
            </button>
            <button type="submit" className="btn-primary">
              {t("chat.sendFeedback")}
            </button>
          </div>
        </form>
      )}

      {/* Gợi ý câu hỏi tiếp theo */}
      {final && isLast && !readOnly && p.suggestions?.length > 0 && (
        <div className="flex flex-col items-start gap-2 pt-1">
          <p className="flex items-center gap-1 text-xs font-medium text-fg-muted">
            <Sparkles className="h-3.5 w-3.5" aria-hidden /> {t("chat.followUps")}
          </p>
          <div className="flex flex-wrap gap-2">
            {p.suggestions.slice(0, 3).map((s) => (
              <button key={s} className="chip text-left" disabled={busy} onClick={() => onAsk?.(s)}>
                {s}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
