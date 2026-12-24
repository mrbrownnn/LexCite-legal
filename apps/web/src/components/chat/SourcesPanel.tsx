"use client";

import { useEffect, useRef } from "react";
import { BookOpenText, X } from "lucide-react";
import type { Source } from "@/lib/types";
import { SourceCard } from "./SourceCard";
import { useT } from "@/lib/i18n/I18nProvider";

type Props = {
  sources: Source[];
  cited?: number[];
  focus: { n: number; key: number } | null;
  /** Nguồn tự mở toàn văn (nguồn được trích đầu tiên của câu trả lời đã hoàn tất). */
  autoOpenN?: number | null;
  /** Đổi khi chuyển sang câu trả lời khác để thẻ nguồn khởi tạo lại trạng thái mở/đóng. */
  listKey?: string;
  open: boolean;
  onClose: () => void;
  onWatch?: (s: Source) => void;
  loading?: boolean;
};

function List({ sources, cited, focus, autoOpenN, listKey, onWatch, loading }: Omit<Props, "open" | "onClose">) {
  const t = useT();
  const citedSet = cited && cited.length ? new Set(cited) : null;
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
  return (
    <div className="space-y-2">
      {sources.map((s) => (
        <SourceCard
          key={`${listKey ?? ""}-${s.n}-${s.dieu_id}`}
          source={s}
          flashKey={focus?.n === s.n ? focus.key : undefined}
          autoOpen={autoOpenN === s.n}
          onWatch={onWatch}
          cited={!citedSet || citedSet.has(s.n)}
        />
      ))}
    </div>
  );
}

/** Bảng nguồn: cột phải trên màn hình lớn, bottom sheet trên di động. */
export function SourcesPanel(props: Props) {
  const { sources, focus, open, onClose } = props;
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
        {t("sources.title")} {sources.length > 0 && <span className="text-fg-muted">({sources.length})</span>}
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
