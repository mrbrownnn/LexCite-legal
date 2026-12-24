import { getServerI18n, metaTitle } from "@/lib/i18n/server";
import type { PlainKey } from "@/lib/i18n/core";

export const generateMetadata = metaTitle("security.title");

type Item = { title: PlainKey; body: PlainKey };

const ANSWERS: Item[] = [
  { title: "landing.trust.verify.title", body: "landing.trust.verify.body" },
  { title: "landing.trust.injection.title", body: "landing.trust.injection.body" },
];

const DATA: Item[] = [
  { title: "landing.privacy.tenant.title", body: "landing.privacy.tenant.body" },
  { title: "landing.privacy.training.title", body: "landing.privacy.training.body" },
  { title: "landing.privacy.pii.title", body: "landing.privacy.pii.body" },
  { title: "landing.privacy.retention.title", body: "landing.privacy.retention.body" },
  { title: "landing.privacy.tracking.title", body: "landing.privacy.tracking.body" },
];

export default async function SecurityPage() {
  const { t } = await getServerI18n();
  const block = (heading: PlainKey, items: Item[]) => (
    <section className="mt-10" aria-labelledby={`sec-${heading}`}>
      <h2 id={`sec-${heading}`} className="text-xl font-semibold">
        {t(heading)}
      </h2>
      <dl className="mt-4 divide-y divide-line border-y border-line">
        {items.map((it) => (
          <div key={it.title} className="grid gap-1 py-4 sm:grid-cols-[14rem_1fr] sm:gap-6">
            <dt className="font-medium">{t(it.title)}</dt>
            <dd className="text-fg-muted">{t(it.body)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
  return (
    <div className="mx-auto max-w-3xl px-4 py-12">
      <h1 className="text-3xl font-semibold">{t("security.title")}</h1>
      <p className="mt-3 text-fg-muted">{t("security.lead")}</p>
      {block("security.answers", ANSWERS)}
      {block("security.data", DATA)}
    </div>
  );
}
