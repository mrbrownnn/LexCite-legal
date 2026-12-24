"use client";

import { useEffect, useId, useRef, useState } from "react";
import { BookOpenText, ChevronDown, X } from "lucide-react";
import type { Source } from "@/lib/types";
import { SourceCard } from "./SourceCard";
import { useT } from "@/lib/i18n/I18nProvider";
import { splitCitedSources } from "@/lib/citations";

type Props = {
  sources: Source[];
  cited?: number[];
  /** Văn bản câu trả lời: nguồn có [n] trong đó là nguồn được trích. */
  answer?: string;
  focus: { n: number; key: number } | null;
  /** Câu trả lời đã hoàn tất: tự mở toàn văn nguồn đầu tiên của nhóm "Được trích". */
  autoOpenFirst?: boolean;
  /** Đổi khi chuyển sang câu trả lời khác để thẻ nguồn khởi tạo lại trạng thái mở/đóng. */
  listKey?: string;
  open: boolean;
  onClose: () => void;
  onWatch?: (s: Source) => void;
  loading?: boolean;
};

function List({ sources, cited, answer, focus, autoOpenFirst, listKey, onWatch, loading }: Omit<Props, "open" | "onClose">) {
  const t = useT();
  const relatedId = useId();
  const split = splitCitedSources(sources, answer ?? "", cited);
  // Không có [n] nào (đang viết, hoặc câu trả lời không trích): hiện tất cả như trước, không tách nhóm.
  const grouped = split.cited.length > 0;
  const focusInRelated = grouped && !!focus && split.related.some((s) => s.n === focus.n);
  const [relatedToggled, setRelatedOpen] = useState(false);
  // Bấm [n] trỏ tới nguồn liên quan (ví dụ câu trả lời cũ): mở nhóm để cuộn tới được.
  const relatedOpen = relatedToggled || focusInRelated;

  if (loading && sources.length === 0) {
    return (
      <div className="space-y-2" aria-busy="true">
        {[0, 1, 2].map((i) => (
          <div key={i} className="card h-24 animate-pulse bg-surface-2" />
        ))}
      </div>
    );
  }
  if (sources.length === 0) {
    return <p className="text-sm text-fg-muted">{t("sources.empty")}</p>;
  }
  const autoOpenN = autoOpenFirst ? (split.cited[0]?.n ?? null) : null;
  const card = (s: Source, isCited: boolean) => (
    <SourceCard
      key={`${listKey ?? ""}-${s.n}-${s.dieu_id}`}
      source={s}
      flashKey={focus?.n === s.n ? focus.key : undefined}
      autoOpen={autoOpenN === s.n}
      onWatch={onWatch}
      cited={isCited}
    />
  );
  if (!grouped) {
    return <div className="space-y-2">{sources.map((s) => card(s, true))}</div>;
  }
  return (
    <div className="space-y-4">
      <section aria-labelledby={`${relatedId}-cited`} className="space-y-2">
        <h3 id={`${relatedId}-cited`} className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
          {t("sources.citedGroup", { count: split.cited.length })}
        </h3>
        {split.cited.map((s) => card(s, true))}
      </section>
      {split.related.length > 0 && (
        <section className="space-y-2">
          <button
            type="button"
            className="flex w-full items-center justify-between gap-2 rounded-md px-1 py-1 text-left text-xs font-semibold uppercase tracking-wide text-fg-muted hover:text-fg"
            aria-expanded={relatedOpen}
            aria-controls={`${relatedId}-related`}
            onClick={() => setRelatedOpen(!relatedOpen)}
          >
            {t("sources.relatedGroup", { count: split.related.length })}
            <ChevronDown className={`h-4 w-4 transition-transform motion-reduce:transition-none ${relatedOpen ? "rotate-180" : ""}`} aria-hidden />
          </button>
          {relatedOpen && (
            <div id={`${relatedId}-related`} className="space-y-2">
              {split.related.map((s) => card(s, false))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

/** Bảng nguồn: cột phải trên màn hình lớn, bottom sheet trên di động. */
export function SourcesPanel(props: Props) {
  const { focus, open, onClose } = props;
  const t = useT();
  const desktopRef = useRef<HTMLDivElement>(null);
  const sheetRef = useRef<HTMLDivElement>(null);

  // Cuộn tới nguồn được chọn
  useEffect(() => {
    if (!focus || !open) return;
    const t = setTimeout(() => {
      for (const root of [desktopRef.current, sheetRef.current]) {
        const el = root?.querySelector<HTMLElement>(`#source-${focus.n}`);
        if (el && el.offsetParent !== null) el.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }, 50);
    return () => clearTimeout(t);
  }, [focus, open]);

  // Esc đóng bottom sheet
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && window.matchMedia("(max-width: 1023px)").matches) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const header = (
    <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
      <h2 className="flex items-center gap-2 text-sm font-semibold">
        <BookOpenText className="h-4 w-4 text-brand" aria-hidden />
        {t("sources.title")}
      </h2>
      <button className="btn-icon" onClick={onClose} aria-label={t("sources.close")}>
        <X className="h-4 w-4" />
      </button>
    </div>
  );

  if (!open) return null;
  return (
    <>
      {/* Màn hình lớn: cột bên phải */}
      <aside
        aria-label={t("sources.title")}
        className="hidden w-[380px] shrink-0 flex-col border-l border-line bg-surface lg:flex xl:w-[420px]"
      >
        {header}
        <div ref={desktopRef} className="flex-1 overflow-y-auto p-3">
          <List {...props} />
        </div>
      </aside>
      {/* Di động: bottom sheet */}
      <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label={t("sources.title")}>
        <div className="absolute inset-0 bg-black/40" onClick={onClose} aria-hidden />
        <div className="absolute inset-x-0 bottom-0 flex max-h-[80vh] flex-col rounded-t-2xl border-t border-line bg-surface shadow-2xl">
          <div className="mx-auto mt-2 h-1.5 w-10 rounded-full bg-surface-3" aria-hidden />
          {header}
          <div ref={sheetRef} className="flex-1 overflow-y-auto p-3 pb-[max(12px,env(safe-area-inset-bottom))]">
            <List {...props} />
          </div>
        </div>
      </div>
    </>
  );
}
