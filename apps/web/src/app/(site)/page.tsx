import type { Metadata } from "next";
import Link from "next/link";
import { Check } from "lucide-react";
import { Source_Serif_4 } from "next/font/google";
import { HeroDemo } from "@/components/landing/HeroDemo";
import { HeroAsk, LandingView, TrackedLink } from "@/components/landing/LandingClient";
import { AudienceTabs, ValidityDemo } from "@/components/landing/LandingSections";
import { getServerI18n } from "@/lib/i18n/server";
import { rich } from "@/lib/i18n/rich";
import { formatNumber, formatVnd, type Locale, type PlainKey, type Translator } from "@/lib/i18n/core";
import { SERIF } from "@/lib/heroDemo";
import {
  buildJsonLd,
  FAQ_TEASER,
  jsonLdString,
  LANDING_CONTENT,
  landingDate,
  localeHome,
  scopeView,
  SITE_NAME,
  siteUrl,
  type CorpusMeta,
  type ScopeStatus,
} from "@/lib/landing";
import { loadCorpusMeta, loadPlans } from "@/lib/landingData";
import { ENTITLEMENT_ROWS, planTagline } from "@/lib/plans";
import { planName } from "@/lib/format";
import type { Plan } from "@/lib/types";

const sourceSerif = Source_Serif_4({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "600"],
  display: "swap",
  variable: "--font-source-serif",
});

export async function generateMetadata(): Promise<Metadata> {
  const { t, locale } = await getServerI18n();
  const path = localeHome(locale);
  const title = t("meta.title");
  const description = t("meta.description");
  const image = { url: `/og?lang=${locale}`, width: 1200, height: 630, alt: title };
  return {
    title: { absolute: title },
    description,
    alternates: { canonical: path, languages: { vi: "/", en: "/en", "x-default": "/" } },
    openGraph: {
      type: "website",
      url: path,
      siteName: SITE_NAME,
      title,
      description,
      locale: locale === "en" ? "en_US" : "vi_VN",
      alternateLocale: locale === "en" ? ["vi_VN"] : ["en_US"],
      images: [image],
    },
    twitter: { card: "summary_large_image", title, description, images: [image] },
  };
}

const H2 = `${SERIF} text-2xl font-semibold leading-tight tracking-tight sm:text-3xl`;
const LABEL = "text-xs font-medium uppercase tracking-wide text-fg-muted";

function Stats({ meta, locale, t }: { meta: CorpusMeta | null; locale: Locale; t: Translator }) {
  if (!meta) return null;
  const items: { value: string; unit: string }[] = [
    { value: formatNumber(locale, meta.documents), unit: t("landing.stats.documents") },
    { value: formatNumber(locale, meta.articles), unit: t("landing.stats.articles") },
    ...(meta.clauses ? [{ value: formatNumber(locale, meta.clauses), unit: t("landing.stats.clauses") }] : []),
    { value: landingDate(locale, meta.updated_at), unit: t("landing.stats.updated") },
  ];
  return (
    <section aria-labelledby="stats-title" className="border-y border-line" data-testid="corpus-stats">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-6 md:flex-row md:items-baseline md:gap-10">
        <h2 id="stats-title" className={`${LABEL} shrink-0`}>
          {t("landing.stats.label")}
        </h2>
        <dl className="grid grid-cols-2 gap-x-8 gap-y-3 sm:flex sm:flex-wrap sm:gap-x-10">
          {items.map((it) => (
            <div key={it.unit} className="flex flex-col-reverse">
              <dt className="text-sm text-fg-muted">{it.unit}</dt>
              <dd className="text-2xl font-semibold tabular-nums">{it.value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function FeatureRow({
  title,
  body,
  children,
}: {
  title: string;
  body: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid gap-6 py-10 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] md:gap-12">
      <div className="min-w-0">
        <h3 className="text-lg font-semibold">{title}</h3>
        <p className="mt-2 max-w-md leading-relaxed text-fg-muted">{body}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

const STATUS_STYLE: Record<ScopeStatus, { key: PlainKey; dot: string; text: string }> = {
  covered: { key: "landing.scope.status.covered", dot: "bg-brand", text: "text-fg" },
  partial: { key: "landing.scope.status.partial", dot: "border-2 border-brand bg-transparent", text: "text-fg" },
  notYet: { key: "landing.scope.status.notYet", dot: "border-2 border-fg-muted bg-transparent", text: "text-fg-muted" },
};

function Status({ status, t }: { status: ScopeStatus; t: Translator }) {
  const s = STATUS_STYLE[status];
  return (
    <span className={`inline-flex items-center gap-2 whitespace-nowrap text-sm font-medium ${s.text}`}>
      <span className={`h-2.5 w-2.5 rounded-full ${s.dot}`} aria-hidden />
      {t(s.key)}
    </span>
  );
}

function PlanCard({ plan, locale, t }: { plan: Plan; locale: Locale; t: Translator }) {
  const contact = plan.id !== "free" && !plan.price_vnd;
  // Key benefits only; rate limits and seats stay on the full pricing page.
  const benefits = ENTITLEMENT_ROWS.filter((r) => r.label !== "plan.row.rate" && r.label !== "plan.row.members")
    .map((r) => ({ label: r.label, value: r.value(plan.entitlements, t, locale) }))
    .filter((r) => r.value !== false)
    .slice(0, 5);
  const cta =
    plan.id === "free"
      ? { href: "/register", label: t("pricing.useFree"), cta: "pricing_free" }
      : contact
        ? { href: "/pricing?contact=sales", label: t("pricing.contactSales"), cta: "pricing_contact" }
        : { href: "/pricing", label: t("pricing.upgradeTo", { plan: planName(t, plan.id) }), cta: `pricing_${plan.id}` };
  return (
    <div className="flex flex-col border-t-2 border-fg pt-5" data-testid={`plan-${plan.id}`}>
      <h3 className="text-lg font-semibold">{planName(t, plan.id)}</h3>
      <p className="mt-1 min-h-[2.5rem] text-sm text-fg-muted">{planTagline(t, plan.id)}</p>
      <p className="mt-4 flex min-h-[2.5rem] items-baseline gap-1.5">
        <span className="text-3xl font-semibold tabular-nums">
          {contact ? t("pricing.contact") : formatVnd(locale, plan.price_vnd)}
        </span>
        {!contact && <span className="text-sm text-fg-muted">{t("pricing.perMonth")}</span>}
      </p>
      <ul className="mt-5 flex-1 space-y-2 text-sm">
        {benefits.map((b) => (
          <li key={b.label} className="flex items-start gap-2">
            <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
            <span>
              {t(b.label)}
              {typeof b.value === "string" && <>: <strong className="font-medium">{b.value}</strong></>}
            </span>
          </li>
        ))}
      </ul>
      <TrackedLink href={cta.href} cta={cta.cta} className="btn-secondary mt-6 w-full py-2.5">
        {cta.label}
      </TrackedLink>
    </div>
  );
}

export default async function LandingPage() {
  const { t, locale } = await getServerI18n();
  const [meta, { plans }] = await Promise.all([loadCorpusMeta(), loadPlans()]);
  const jsonLd = buildJsonLd({ base: siteUrl(), locale, t, plans });
  const scope = scopeView(meta);
  const faqLinks = {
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
    security: (c: React.ReactNode) => (
      <Link href="/security" className="link">
        {c}
      </Link>
    ),
  };
  const answersDate = landingDate(locale, LANDING_CONTENT.answersGenerated);

  return (
    <div className={sourceSerif.variable}>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(jsonLd) }} />
      <LandingView locale={locale} />

      {/* ------------------------------------------------------------------ 1. hero */}
      <section className="mx-auto max-w-6xl px-4 pb-16 pt-10 md:pt-14" aria-labelledby="hero-title">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-14">
          <div className="min-w-0 lg:pt-4">
            <div className="lg:sticky lg:top-20">
              <h1
                id="hero-title"
                className={`${SERIF} text-[2rem] font-semibold leading-[1.12] tracking-tight text-fg sm:text-5xl`}
              >
                {t("landing.headline")
                  .split(/(?<=\.)\s+/)
                  .map((part, i) => (
                    <span key={part} className="block">
                      {i > 0 && " "}
                      {part}
                    </span>
                  ))}
              </h1>
              <p className="mt-5 max-w-xl text-pretty text-lg leading-relaxed text-fg-muted">{t("landing.lead")}</p>
              <HeroAsk />
              <p
                className="mt-6 max-w-xl border-t border-line pt-4 text-xs leading-relaxed text-fg-muted"
                data-testid="hero-notice"
              >
                {t("landing.hero.notice")}
              </p>
            </div>
          </div>
          <HeroDemo />
        </div>
      </section>

      {/* ------------------------------------------------------------------ 2. số liệu */}
      <Stats meta={meta} locale={locale} t={t} />

      {/* ------------------------------------------------------------------ 3. tính năng */}
      <section id="cach-hoat-dong" className="mx-auto max-w-6xl scroll-mt-16 px-4 pt-16" aria-labelledby="features-title">
        <h2 id="features-title" className={H2}>
          {t("landing.features.title")}
        </h2>
        <div className="mt-4 divide-y divide-line">
          <FeatureRow title={t("landing.trust.cite.title")} body={t("landing.trust.cite.body")}>
            <p className={LABEL}>{t("landing.feature.cite.pathLabel")}</p>
            <p className="mt-2 text-sm">
              <span className="font-semibold text-brand">[1]</span>{" "}
              <span className="font-semibold">{t("landing.feature.cite.chip")}</span>
            </p>
            <p className="mt-1 text-sm text-fg-muted">{t("landing.feature.cite.path")}</p>
            <blockquote lang="vi" className={`${SERIF} mt-3 border-l-2 border-fg pl-3 leading-relaxed`}>
              <mark className="box-decoration-clone">{LANDING_CONTENT.cite.point}</mark>
            </blockquote>
          </FeatureRow>
          <FeatureRow title={t("landing.trust.validity.title")} body={t("landing.trust.validity.body")}>
            <ValidityDemo />
          </FeatureRow>
          <FeatureRow title={t("landing.trust.refuse.title")} body={t("landing.trust.refuse.body")}>
            <p className={LABEL}>{t("landing.aud.question")}</p>
            <p className="mt-1 font-medium">{t("landing.feature.refuse.question")}</p>
            <p className={`${LABEL} mt-4`}>{t("landing.aud.answer")}</p>
            <p className="mt-1 leading-relaxed">{t("landing.feature.refuse.answer")}</p>
            <p className="mt-3 border-l-2 border-line pl-3 text-sm text-fg-muted">{t("landing.feature.refuse.note")}</p>
            <p className="mt-3 text-xs text-fg-muted">{t("landing.example.caption", { date: answersDate })}</p>
          </FeatureRow>
        </div>
      </section>

      {/* ------------------------------------------------------------------ 4. đối tượng */}
      <section id="doi-tuong" className="scroll-mt-16 border-t border-line bg-surface-2 py-16" aria-labelledby="personas-title">
        <div className="mx-auto max-w-5xl px-4">
          <h2 id="personas-title" className={H2}>
            {t("landing.personas.title")}
          </h2>
          <p className="mt-2 max-w-2xl text-fg-muted">{t("landing.personas.lead")}</p>
          <div className="mt-8">
            <AudienceTabs />
          </div>
          <p className="mt-6 text-xs text-fg-muted">{t("landing.example.caption", { date: answersDate })}</p>
        </div>
      </section>

      {/* ------------------------------------------------------------------ 5. phạm vi */}
      <section id="pham-vi" className="mx-auto max-w-6xl scroll-mt-16 px-4 py-16" aria-labelledby="coverage-title">
        <h2 id="coverage-title" className={H2}>
          {t("landing.coverage.title")}
        </h2>
        <p className="mt-2 max-w-2xl text-fg-muted">{t("landing.coverage.lead")}</p>
        {/* Mobile: one block per area; the table below takes over from md. */}
        <ul className="mt-8 divide-y divide-line border-y border-line md:hidden">
          {scope.map((v) => (
            <li key={v.row.id} className="py-4">
              <div className="flex items-baseline justify-between gap-3">
                <p className="font-semibold">{t(v.row.label)}</p>
                <Status status={v.status} t={t} />
              </div>
              {meta && (
                <p className="mt-1 text-sm tabular-nums text-fg-muted">
                  {v.documents
                    ? t("landing.scope.counts", {
                        documents: formatNumber(locale, v.documents),
                        articles: formatNumber(locale, v.articles),
                      })
                    : t("landing.scope.none")}
                </p>
              )}
              <p className="mt-1 text-sm text-fg-muted">{t(v.row.texts)}</p>
            </li>
          ))}
        </ul>
        <div className="mt-8 hidden md:block">
          <table className="w-full border-collapse text-left text-sm" data-testid="scope-table">
            <thead>
              <tr className="border-b-2 border-fg">
                <th scope="col" className="py-2 pr-4 font-medium">{t("landing.scope.col.field")}</th>
                <th scope="col" className="py-2 pr-4 font-medium">{t("landing.scope.col.status")}</th>
                <th scope="col" className="py-2 pr-4 font-medium">{t("landing.scope.col.corpus")}</th>
                <th scope="col" className="py-2 font-medium">{t("landing.scope.col.texts")}</th>
              </tr>
            </thead>
            <tbody>
              {scope.map((v) => (
                <tr key={v.row.id} className="border-b border-line align-top" data-testid={`scope-${v.row.id}`}>
                  <th scope="row" className="py-3 pr-4 font-semibold">{t(v.row.label)}</th>
                  <td className="py-3 pr-4"><Status status={v.status} t={t} /></td>
                  <td className="whitespace-nowrap py-3 pr-4 tabular-nums text-fg-muted">
                    {!meta
                      ? "—"
                      : v.documents
                        ? t("landing.scope.counts", {
                            documents: formatNumber(locale, v.documents),
                            articles: formatNumber(locale, v.articles),
                          })
                        : t("landing.scope.none")}
                  </td>
                  <td className="py-3 text-fg-muted">{t(v.row.texts)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4 max-w-3xl text-sm text-fg-muted">
          {t("landing.coverage.note")} {t("landing.coverage.notYetBody")}{" "}
          <TrackedLink href="/pricing?contact=field" cta="suggest_field" className="link">
            {t("landing.coverage.suggest")}
          </TrackedLink>
        </p>
      </section>

      {/* ------------------------------------------------------------------ 6. bảng giá */}
      <section className="border-t border-line py-16" aria-labelledby="pricing-title">
        <div className="mx-auto max-w-5xl px-4">
          <h2 id="pricing-title" className={H2}>
            {t("landing.pricing.title")}
          </h2>
          <p className="mt-2 max-w-2xl text-fg-muted">{t("landing.pricing.lead")}</p>
          <div className="mt-10 grid gap-10 md:grid-cols-3 md:gap-8">
            {plans.map((p) => (
              <PlanCard key={p.id} plan={p} locale={locale} t={t} />
            ))}
          </div>
          <p className="mt-8 text-sm">
            <Link href="/pricing" className="link">
              {t("landing.seePricing")}
            </Link>
          </p>
        </div>
      </section>

      {/* ------------------------------------------------------------------ 7. FAQ + CTA */}
      <section className="border-t border-line bg-surface-2 py-16" aria-labelledby="faq-title">
        <div className="mx-auto max-w-3xl px-4">
          <h2 id="faq-title" className={H2}>
            {t("nav.faq")}
          </h2>
          <div className="mt-6 divide-y divide-line border-y border-line">
            {FAQ_TEASER.map((f) => (
              <details key={f.q} className="group py-4">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium marker:hidden focus-visible:outline-2 focus-visible:outline-brand">
                  {t(f.q)}
                  <span className="text-fg-muted transition-transform group-open:rotate-45" aria-hidden>
                    +
                  </span>
                </summary>
                <div className="mt-3 text-sm leading-relaxed text-fg-muted">{rich(t(f.a), faqLinks)}</div>
              </details>
            ))}
          </div>
          <p className="mt-4 text-sm">
            <Link href="/faq" className="link">
              {t("landing.faq.more")}
            </Link>
          </p>
        </div>
      </section>

      <section className="py-16" aria-labelledby="cta-title">
        <div className="mx-auto max-w-6xl px-4">
          <h2 id="cta-title" className={H2}>
            {t("landing.ctaTitle")}
          </h2>
          <p className="mt-2 max-w-2xl text-fg-muted">{t("landing.ctaBody")}</p>
          <TrackedLink href="/try" cta="final_ask" className="btn-primary mt-6 px-5 py-2.5">
            {t("landing.ask.submit")}
          </TrackedLink>
          <p className="mt-10 max-w-3xl text-xs leading-relaxed text-fg-muted" data-testid="legal-disclaimer">
            {t("landing.disclaimer")}{" "}
            {rich(t("landing.betaNote"), faqLinks)}
          </p>
        </div>
      </section>
    </div>
  );
}
