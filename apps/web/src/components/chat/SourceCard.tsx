"use client";

import { useState } from "react";
import { BellPlus, ChevronDown, ExternalLink, History, ScanText } from "lucide-react";
import type { Source } from "@/lib/types";
import { ValidityBadge } from "./ValidityBadge";
import { HighlightedText } from "./HighlightedText";
import { AmendmentHistory } from "./AmendmentHistory";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { displayCitation } from "@/lib/citations";

export function SourceCard({
  source,
  flashKey,
  defaultOpen = false,
  onWatch,
  cited = true,
}: {
  source: Source;
  /** Thay đổi giá trị để nhấp nháy + mở rộng thẻ (khi bấm chip [n]). */
  flashKey?: number;
  defaultOpen?: boolean;
  onWatch?: (s: Source) => void;
  cited?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [history, setHistory] = useState(false);
  const { t, locale } = useI18n();
  const citation = displayCitation(source, locale);
  const [prevKey, setPrevKey] = useState(flashKey);
  // Khi được trỏ tới từ chip [n]: tự mở rộng
  if (flashKey !== prevKey) {
    setPrevKey(flashKey);
    if (flashKey !== undefined) setOpen(true);
  }
  const bodyId = `source-body-${source.n}`;
  const historyId = `source-history-${source.n}`;
  return (
    <article
      id={`source-${source.n}`}
      className={`card relative scroll-mt-4 p-3 ${cited ? "" : "opacity-80"}`}
      aria-label={t("sources.cardLabel", { n: source.n, citation })}
    >
      {flashKey !== undefined && (
        <span key={flashKey} className="flash pointer-events-none absolute inset-0 rounded-xl" aria-hidden />
      )}
      <div className="flex items-start gap-2">
        <span className="mt-0.5 inline-flex h-6 min-w-6 shrink-0 items-center justify-center rounded-md bg-brand-soft px-1 text-xs font-semibold text-brand">
          {source.n}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold leading-snug">{citation}</h3>
          <p className="mt-0.5 line-clamp-2 text-xs text-fg-muted">{source.doc_title}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <ValidityBadge source={source} />
            {source.ocr && (
              <span
                className="badge bg-orange-100 text-orange-900 dark:bg-orange-900/50 dark:text-orange-200"
                title={t("sources.ocrHint")}
              >
                <ScanText className="h-3 w-3" aria-hidden />
                {t("sources.ocrBadge")}
              </span>
            )}
          </div>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1">
        <button
          type="button"
          className="btn-ghost px-2 py-1 text-xs"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={() => setOpen((v) => !v)}
        >
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
          {open ? t("sources.collapse") : t("sources.expand")}
        </button>
        {source.url && (
          <a href={source.url} target="_blank" rel="noopener noreferrer" className="btn-ghost px-2 py-1 text-xs">
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
            {t("sources.openOriginal")}
          </a>
        )}
        <button
          type="button"
          className="btn-ghost px-2 py-1 text-xs"
          aria-expanded={history}
          aria-controls={historyId}
          onClick={() => setHistory((v) => !v)}
        >
          <History className="h-3.5 w-3.5" aria-hidden />
          {t("sources.amendments.title")}
        </button>
        {onWatch && (
          <button type="button" className="btn-ghost px-2 py-1 text-xs" onClick={() => onWatch(source)}>
            <BellPlus className="h-3.5 w-3.5" aria-hidden />
            {t("sources.watch")}
          </button>
        )}
      </div>
      {history && (
        <div id={historyId} className="mt-2 rounded-lg bg-surface-2 p-3">
          <AmendmentHistory provisionId={source.dieu_id} />
        </div>
      )}
      {open && (
        <div
          id={bodyId}
          className="mt-2 max-h-80 overflow-y-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-3 text-[13px] leading-relaxed"
        >
          <HighlightedText text={source.article_text || t("sources.noFullText")} highlights={source.highlights || []} />
        </div>
      )}
    </article>
  );
}
