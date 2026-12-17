import Link from "next/link";
import { getServerI18n, metaTitle } from "@/lib/i18n/server";
import { rich } from "@/lib/i18n/rich";
import type { PlainKey } from "@/lib/i18n/core";

export const generateMetadata = metaTitle("nav.faq");

const FAQ: { q: PlainKey; a: PlainKey }[] = [
  { q: "faq.q1", a: "faq.a1" },
  { q: "faq.q2", a: "faq.a2" },
  { q: "faq.q3", a: "faq.a3" },
  { q: "faq.q4", a: "faq.a4" },
  { q: "faq.q5", a: "faq.a5" },
  { q: "faq.q6", a: "faq.a6" },
  { q: "faq.q7", a: "faq.a7" },
];

export default async function FaqPage() {
  const { t } = await getServerI18n();
  const links = {
    privacy: (c: React.ReactNode) => (
      <Link href="/privacy" className="link">
        {c}
      </Link>
    ),
    pricing: (c: React.ReactNode) => (
      <Link href="/pricing" className="link">
        {c}
      </Link>
    ),
  };
  return (
    <div className="mx-auto max-w-3xl px-4 py-14">
      <h1 className="text-3xl font-semibold">{t("nav.faq")}</h1>
      <div className="mt-8 space-y-3">
        {FAQ.map((f) => (
          <details key={f.q} className="card group p-4 open:shadow-sm">
            <summary className="cursor-pointer list-none font-medium marker:hidden focus-visible:outline-2 focus-visible:outline-brand">
              <span className="flex items-center justify-between gap-4">
                {t(f.q)}
                <span className="text-fg-muted transition-transform group-open:rotate-45" aria-hidden>
                  +
                </span>
              </span>
            </summary>
            <div className="mt-3 text-sm leading-relaxed text-fg-muted">{rich(t(f.a), links)}</div>
          </details>
        ))}
      </div>
    </div>
  );
}
