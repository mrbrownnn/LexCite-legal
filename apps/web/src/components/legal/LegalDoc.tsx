import { getServerI18n } from "@/lib/i18n/server";
import { rich } from "@/lib/i18n/rich";
import type { PlainKey } from "@/lib/i18n/core";
import { DraftNotice } from "./DraftNotice";

export type LegalSection = { title: PlainKey; p?: PlainKey; items?: PlainKey[] };

/** Trang pháp lý (điều khoản, quyền riêng tư): mỗi mục là tiêu đề + đoạn văn hoặc danh sách, đều lấy từ bản dịch. */
export async function LegalDoc({ title, sections }: { title: PlainKey; sections: LegalSection[] }) {
  const { t } = await getServerI18n();
  const b = { b: (c: React.ReactNode) => <strong>{c}</strong> };
  return (
    <article className="prose-answer mx-auto max-w-3xl px-4 py-14">
      <h1 className="text-3xl font-semibold">{t(title)}</h1>
      <DraftNotice />
      {sections.map((s) => (
        <section key={s.title}>
          <h2>{t(s.title)}</h2>
          {s.p && <p>{rich(t(s.p), b)}</p>}
          {s.items && (
            <ul>
              {s.items.map((i) => (
                <li key={i}>{rich(t(i), b)}</li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </article>
  );
}
