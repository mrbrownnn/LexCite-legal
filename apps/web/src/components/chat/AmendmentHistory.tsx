"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { PlainKey } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";

export type AmendmentItem = {
  src: string;
  dst: string;
  type: "SUA_DOI_BO_SUNG" | "THAY_THE" | "BAI_BO" | string;
  depth: number;
  evidence: string;
  src_citation: string;
  src_doc_id: string;
  src_doc_title: string;
  effective_date: string | null;
};

const TYPE_LABEL: Record<string, PlainKey> = {
  SUA_DOI_BO_SUNG: "sources.amendments.amended",
  THAY_THE: "sources.amendments.replaced",
  BAI_BO: "sources.amendments.repealed",
};

/** Lịch sử sửa đổi / thay thế / bãi bỏ của một Điều (GET /corpus/amendments), tải khi mở. */
export function AmendmentHistory({ provisionId }: { provisionId: string }) {
  const { t, fmt } = useI18n();
  const [items, setItems] = useState<AmendmentItem[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .get<{ items: AmendmentItem[] }>("/corpus/amendments", { query: { provision_id: provisionId } })
      .then((d) => !cancelled && setItems(d.items))
      .catch((e) => {
        if (cancelled) return;
        // Tài liệu riêng của tổ chức không nằm trong kho công khai: coi như chưa có lịch sử.
        if (e instanceof ApiError && e.status === 404) setItems([]);
        else setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [provisionId]);

  if (failed) return <p className="text-xs text-fg-muted">{t("sources.amendments.error")}</p>;
  if (items === null) return <p className="text-xs text-fg-muted">{t("sources.amendments.loading")}</p>;
  if (items.length === 0) return <p className="text-xs text-fg-muted">{t("sources.amendments.empty")}</p>;
  return (
    <ol className="space-y-2 border-l border-line pl-3 text-xs">
      {items.map((i) => (
        <li key={`${i.src}|${i.dst}|${i.type}`} className={i.depth > 1 ? "ml-3" : ""}>
          <div className="font-medium">
            {TYPE_LABEL[i.type] ? t(TYPE_LABEL[i.type]) : i.type}
            {i.effective_date && (
              <span className="font-normal text-fg-muted">
                {" · "}
                {t("sources.amendments.effective", { date: fmt.date(i.effective_date) })}
              </span>
            )}
          </div>
          <div className="text-fg-muted">{i.src_citation || i.src_doc_title || i.src}</div>
          {i.src_citation && i.src_doc_title && <div className="text-fg-muted">{i.src_doc_title}</div>}
          {i.evidence && <div className="mt-0.5 line-clamp-2 italic text-fg-muted">{i.evidence}</div>}
        </li>
      ))}
    </ol>
  );
}
