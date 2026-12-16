"use client";

import { useState } from "react";
import { BellPlus, ChevronDown, ExternalLink, ScanText } from "lucide-react";
import type { Source } from "@/lib/types";
import { ValidityBadge } from "./ValidityBadge";
import { HighlightedText } from "./HighlightedText";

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
  const [prevKey, setPrevKey] = useState(flashKey);
  // Khi được trỏ tới từ chip [n]: tự mở rộng
  if (flashKey !== prevKey) {
    setPrevKey(flashKey);
    if (flashKey !== undefined) setOpen(true);
  }
  const bodyId = `source-body-${source.n}`;
  return (
    <article
      id={`source-${source.n}`}
      className={`card relative scroll-mt-4 p-3 ${cited ? "" : "opacity-80"}`}
      aria-label={`Nguồn ${source.n}: ${source.citation}`}
    >
      {flashKey !== undefined && (
        <span key={flashKey} className="flash pointer-events-none absolute inset-0 rounded-xl" aria-hidden />
      )}
      <div className="flex items-start gap-2">
        <span className="mt-0.5 inline-flex h-6 min-w-6 shrink-0 items-center justify-center rounded-md bg-brand-soft px-1 text-xs font-semibold text-brand">
          {source.n}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold leading-snug">{source.citation}</h3>
          <p className="mt-0.5 line-clamp-2 text-xs text-fg-muted">{source.doc_title}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <ValidityBadge validity={source.validity} />
            {source.ocr && (
              <span
                className="badge bg-orange-100 text-orange-900 dark:bg-orange-900/50 dark:text-orange-200"
                title="Văn bản được nhận dạng từ bản scan (OCR), có thể sai chính tả. Bạn nên đối chiếu bản gốc."
              >
                <ScanText className="h-3 w-3" aria-hidden />
                Bản OCR – nên đối chiếu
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
          {open ? "Thu gọn" : "Xem toàn văn Điều"}
        </button>
        {source.url && (
          <a href={source.url} target="_blank" rel="noopener noreferrer" className="btn-ghost px-2 py-1 text-xs">
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
            Mở văn bản gốc
          </a>
        )}
        {onWatch && (
          <button type="button" className="btn-ghost px-2 py-1 text-xs" onClick={() => onWatch(source)}>
            <BellPlus className="h-3.5 w-3.5" aria-hidden />
            Theo dõi điều khoản
          </button>
        )}
      </div>
      {open && (
        <div
          id={bodyId}
          className="mt-2 max-h-80 overflow-y-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-3 text-[13px] leading-relaxed"
        >
          <HighlightedText text={source.article_text || "(Chưa có toàn văn)"} highlights={source.highlights || []} />
        </div>
      )}
    </article>
  );
}
