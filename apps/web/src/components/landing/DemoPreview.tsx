"use client";

import { useState } from "react";
import type { Source } from "@/lib/types";
import { AnswerMarkdown } from "@/components/chat/AnswerMarkdown";
import { SourceCard } from "@/components/chat/SourceCard";
import { useT } from "@/lib/i18n/I18nProvider";

// Dữ liệu minh họa (không phải tư vấn pháp lý thật). Nguồn luật giữ nguyên tiếng Việt ở mọi ngôn ngữ giao diện.
const SOURCES: Source[] = [
  {
    n: 1,
    dieu_id: "demo-1",
    doc_id: "demo",
    citation: "Điểm a Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14",
    citation_en: "Article 35.1(a), Labour Code No. 45/2019/QH14 (Điểm a Khoản 1 Điều 35 Bộ luật Lao động)",
    doc_title: "Bộ luật Lao động 2019",
    validity: "Còn hiệu lực",
    validity_code: "valid",
    url: "",
    highlights: ["Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn"],
    provision_ids: [],
    article_text:
      "Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động của người lao động\n1. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước cho người sử dụng lao động như sau:\na) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn;\nb) Ít nhất 30 ngày nếu làm việc theo hợp đồng lao động xác định thời hạn có thời hạn từ 12 tháng đến 36 tháng;\nc) Ít nhất 03 ngày làm việc nếu làm việc theo hợp đồng lao động xác định thời hạn có thời hạn dưới 12 tháng;",
    score: 0.92,
    ocr: false,
  },
  {
    n: 2,
    dieu_id: "demo-2",
    doc_id: "demo",
    citation: "Khoản 2 Điều 35 Bộ luật Lao động số 45/2019/QH14",
    citation_en: "Article 35.2, Labour Code No. 45/2019/QH14 (Khoản 2 Điều 35 Bộ luật Lao động)",
    doc_title: "Bộ luật Lao động 2019",
    validity: "Còn hiệu lực",
    validity_code: "valid",
    url: "",
    highlights: ["không cần báo trước"],
    provision_ids: [],
    article_text:
      "2. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động không cần báo trước trong trường hợp sau đây:\na) Không được bố trí theo đúng công việc, địa điểm làm việc hoặc không được bảo đảm điều kiện làm việc theo thỏa thuận…",
    score: 0.81,
    ocr: false,
  },
];

export function DemoPreview() {
  const [focus, setFocus] = useState<{ n: number; key: number } | null>({ n: 1, key: 0 });
  const t = useT();
  return (
    <div className="card overflow-hidden shadow-xl" aria-label={t("landing.demo.label")}>
      <div className="flex items-center gap-1.5 border-b border-line bg-surface-2 px-4 py-2.5" aria-hidden>
        <span className="h-2.5 w-2.5 rounded-full bg-red-400" />
        <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
        <span className="ml-3 text-xs text-fg-muted">{t("export.heading")}</span>
      </div>
      <div className="grid md:grid-cols-[1fr_340px]">
        <div className="space-y-4 p-5">
          <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-md bg-surface-3 px-4 py-2.5 text-sm">
            {t("landing.demo.question")}
          </div>
          <AnswerMarkdown content={t("landing.demo.answer")} validNumbers={[1, 2]} onCite={(n) => setFocus({ n, key: Date.now() })} />
          <p className="text-xs text-fg-muted">{t("common.disclaimerShort")}</p>
        </div>
        <div className="space-y-2 border-t border-line bg-surface-2/60 p-3 md:border-l md:border-t-0">
          <p className="px-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">{t("sources.title")}</p>
          {SOURCES.map((s) => (
            <SourceCard key={s.n} source={s} flashKey={focus?.n === s.n ? focus.key : undefined} defaultOpen={s.n === 1} />
          ))}
        </div>
      </div>
    </div>
  );
}
