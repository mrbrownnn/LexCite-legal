"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { BellPlus, ChevronDown, ExternalLink, History, MoreHorizontal, ScanText } from "lucide-react";
import type { Source } from "@/lib/types";
import { ValidityBadge } from "./ValidityBadge";
import { HighlightedText } from "./HighlightedText";
import { AmendmentHistory } from "./AmendmentHistory";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { sourceLabel } from "@/lib/sourceLabel";

function menuItems(menu: HTMLElement | null): HTMLElement[] {
  return [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])];
}

/** Menu "…" của thẻ nguồn: mở bằng chuột hoặc bàn phím, mũi tên lên/xuống để chọn, Esc để đóng. */
function ActionsMenu({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  const close = (focusTrigger = true) => {
    setOpen(false);
    if (focusTrigger) btnRef.current?.focus();
  };

  useEffect(() => {
    if (!open) return;
    menuItems(menuRef.current)[0]?.focus();
    const onDown = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node) && !btnRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  function onMenuKey(e: KeyboardEvent) {
    const list = menuItems(menuRef.current);
    const i = list.indexOf(document.activeElement as HTMLElement);
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation(); // không đóng luôn bottom sheet
      close();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      list[(i + 1) % list.length]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      list[(i - 1 + list.length) % list.length]?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      list[0]?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      list[list.length - 1]?.focus();
    } else if (e.key === "Tab") {
      setOpen(false);
    }
  }

  return (
    <div className="relative">
      <button
        ref={btnRef}
        type="button"
        className="btn-icon h-7 w-7"
        aria-label={label}
        title={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" && !open) {
            e.preventDefault();
            setOpen(true);
          }
        }}
      >
        <MoreHorizontal className="h-4 w-4" aria-hidden />
      </button>
      {open && (
        <div
          ref={menuRef}
          id={menuId}
          role="menu"
          aria-label={label}
          onKeyDown={onMenuKey}
          // Chọn một mục thì đóng menu và trả focus về nút "…"
          onClick={(e) => {
            if ((e.target as HTMLElement).closest('[role="menuitem"]')) close();
          }}
          className="absolute right-0 top-full z-20 mt-1 min-w-52 rounded-lg border border-line bg-surface p-1 shadow-lg"
        >
          {children}
        </div>
      )}
    </div>
  );
}

const MENU_ITEM =
  "flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm text-fg hover:bg-surface-2 focus-visible:bg-surface-2 focus-visible:outline-none";

export function SourceCard({
  source,
  flashKey,
  defaultOpen = false,
  autoOpen = false,
  onWatch,
  cited = true,
}: {
  source: Source;
  /** Thay đổi giá trị để nhấp nháy + mở rộng thẻ + cuộn tới đoạn được tô (khi bấm chip [n]). */
  flashKey?: number;
  defaultOpen?: boolean;
  /** Chuyển sang true thì tự mở toàn văn (nguồn được trích đầu tiên khi câu trả lời hoàn tất). */
  autoOpen?: boolean;
  onWatch?: (s: Source) => void;
  cited?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen || autoOpen);
  const [history, setHistory] = useState(false);
  const { t, locale } = useI18n();
  const label = sourceLabel(source, locale);
  const bodyRef = useRef<HTMLDivElement>(null);
  const [prevKey, setPrevKey] = useState(flashKey);
  const [prevAuto, setPrevAuto] = useState(autoOpen);
  // Khi được trỏ tới từ chip [n]: tự mở rộng
  if (flashKey !== prevKey) {
    setPrevKey(flashKey);
    if (flashKey !== undefined) setOpen(true);
  }
  if (autoOpen !== prevAuto) {
    setPrevAuto(autoOpen);
    if (autoOpen) setOpen(true);
  }

  // Sau khi mở từ chip [n]: cuộn khung toàn văn tới đoạn được tô đầu tiên (không có đoạn tô thì để nguyên).
  useEffect(() => {
    if (flashKey === undefined || !open) return;
    const id = setTimeout(() => {
      const body = bodyRef.current;
      const mark = body?.querySelector<HTMLElement>("mark");
      if (body && mark) body.scrollTop = Math.max(0, mark.offsetTop - 12);
    }, 80);
    return () => clearTimeout(id);
  }, [flashKey, open]);

  const bodyId = `source-body-${source.n}`;
  const historyId = `source-history-${source.n}`;
  return (
    <article
      id={`source-${source.n}`}
      className={`card relative scroll-mt-4 p-3 ${cited ? "" : "opacity-80"}`}
      aria-label={t("sources.cardLabel", { n: source.n, citation: label.title })}
    >
      {flashKey !== undefined && (
        <span key={flashKey} className="flash pointer-events-none absolute inset-0 rounded-xl" aria-hidden />
      )}
      <div className="flex items-start gap-2">
        <span className="mt-0.5 inline-flex h-6 min-w-6 shrink-0 items-center justify-center rounded-md bg-brand-soft px-1 text-xs font-semibold text-brand">
          {source.n}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold leading-snug">{label.title}</h3>
          {label.subtitle && (
            <p className="mt-0.5 line-clamp-2 text-xs text-fg-muted" title={label.subtitle}>
              {label.subtitle}
            </p>
          )}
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
        <ActionsMenu label={t("sources.moreActions")}>
          {source.url && (
            <a
              role="menuitem"
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              className={MENU_ITEM}
            >
              <ExternalLink className="h-4 w-4 text-fg-muted" aria-hidden />
              {t("sources.openOriginal")}
            </a>
          )}
          <button
            type="button"
            role="menuitem"
            className={MENU_ITEM}
            onClick={() => setHistory((v) => !v)}
          >
            <History className="h-4 w-4 text-fg-muted" aria-hidden />
            {t("sources.amendments.title")}
          </button>
          {onWatch && (
            <button
              type="button"
              role="menuitem"
              className={MENU_ITEM}
              onClick={() => onWatch(source)}
            >
              <BellPlus className="h-4 w-4 text-fg-muted" aria-hidden />
              {t("sources.watch")}
            </button>
          )}
        </ActionsMenu>
      </div>
      <div className="mt-2">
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
      </div>
      {history && (
        <div id={historyId} className="mt-2 rounded-lg bg-surface-2 p-3">
          <AmendmentHistory provisionId={source.dieu_id} />
        </div>
      )}
      {open && (
        <div
          id={bodyId}
          ref={bodyRef}
          className="relative mt-2 max-h-80 overflow-y-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-3 text-[13px] leading-relaxed"
        >
          <HighlightedText text={source.article_text || t("sources.noFullText")} highlights={source.highlights || []} />
        </div>
      )}
    </article>
  );
}
