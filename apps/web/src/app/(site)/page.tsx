import type { Metadata } from "next";
import Link from "next/link";
import {
  Ban,
  BadgeCheck,
  CalendarClock,
  Database,
  EyeOff,
  FileSearch,
  FlaskConical,
  KeyRound,
  Lock,
  ShieldCheck,
  ShieldAlert,
  Trash2,
  type LucideIcon,
} from "lucide-react";
import { Source_Serif_4 } from "next/font/google";
import { HeroDemo } from "@/components/landing/HeroDemo";
import { SERIF } from "@/lib/heroDemo";
import { HeroAsk, LandingView, SampleQuestion, TrackedLink } from "@/components/landing/LandingClient";
import { getServerI18n } from "@/lib/i18n/server";
import { rich } from "@/lib/i18n/rich";
import { formatDate, formatNumber, formatVnd, type PlainKey } from "@/lib/i18n/core";
import {
  buildJsonLd,
  FAQ_TEASER,
  fieldLabel,
  jsonLdString,
  localeHome,
  PERSONAS,
  SITE_NAME,
  siteUrl,
  UNSUPPORTED,
} from "@/lib/landing";
import { loadCorpusMeta, loadPlans } from "@/lib/landingData";
import { planTagline } from "@/lib/plans";
import { formatLimit, planName } from "@/lib/format";

const sourceSerif = Source_Serif_4({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "600"],
  display: "swap",
  variable: "--font-source-serif",
});

type Item = { icon: LucideIcon; title: PlainKey; body: PlainKey };

const TRUST: Item[] = [
  { icon: FileSearch, title: "landing.trust.cite.title", body: "landing.trust.cite.body" },
  { icon: CalendarClock, title: "landing.trust.validity.title", body: "landing.trust.validity.body" },
  { icon: Ban, title: "landing.trust.refuse.title", body: "landing.trust.refuse.body" },
  { icon: BadgeCheck, title: "landing.trust.verify.title", body: "landing.trust.verify.body" },
  { icon: ShieldAlert, title: "landing.trust.injection.title", body: "landing.trust.injection.body" },
];

const PRIVACY: Item[] = [
  { icon: KeyRound, title: "landing.privacy.training.title", body: "landing.privacy.training.body" },
  { icon: Trash2, title: "landing.privacy.retention.title", body: "landing.privacy.retention.body" },
  { icon: EyeOff, title: "landing.privacy.pii.title", body: "landing.privacy.pii.body" },
  { icon: Lock, title: "landing.privacy.tenant.title", body: "landing.privacy.tenant.body" },
  { icon: ShieldCheck, title: "landing.privacy.tracking.title", body: "landing.privacy.tracking.body" },
];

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

function SectionHead({ id, title, lead }: { id: string; title: string; lead?: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <h2 id={id} className="text-2xl font-semibold md:text-3xl">
        {title}
      </h2>
      {lead && <p className="mt-3 text-fg-muted">{lead}</p>}
    </div>
  );
}

export default async function LandingPage() {
  const { t, locale } = await getServerI18n();
  const [meta, { plans }] = await Promise.all([loadCorpusMeta(), loadPlans()]);
  const jsonLd = buildJsonLd({ base: siteUrl(), locale, t, plans });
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
  };

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(jsonLd) }} />
      <LandingView locale={locale} />

      {/* ------------------------------------------------------------------ hero */}
      <section
        className={`${sourceSerif.variable} mx-auto max-w-6xl px-4 pb-16 pt-10 md:pt-14`}
        aria-labelledby="hero-title"
      >
        <div className="grid gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-14">
          <div className="min-w-0 lg:pt-4">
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
            <p className="mt-6 max-w-xl border-t border-line pt-4 text-xs leading-relaxed text-fg-muted" data-testid="hero-notice">
              {t("landing.hero.notice")}
            </p>
          </div>
          <HeroDemo />
        </div>
      </section>

      {/* ------------------------------------------------------------------ phạm vi */}
      <section id="pham-vi" className="scroll-mt-16 border-t border-line bg-surface-2 py-16" aria-labelledby="coverage-title">
        <div className="mx-auto max-w-6xl px-4">
          <SectionHead id="coverage-title" title={t("landing.coverage.title")} lead={t("landing.coverage.lead")} />
          <div className="mt-10 grid gap-4 md:grid-cols-2">
            <div className="card p-6" data-testid="coverage-supported">
              <h3 className="flex items-center gap-2 font-semibold">
                <Database className="h-5 w-5 text-brand" aria-hidden /> {t("landing.coverage.supported")}
              </h3>
              {meta ? (
                <>
                  <ul className="mt-4 flex flex-wrap gap-2">
                    {meta.fields.map((f) => (
                      <li key={f} className="badge bg-brand-soft px-3 py-1 text-sm text-brand">
                        {fieldLabel(t, f)}
                      </li>
                    ))}
                  </ul>
                  <dl className="mt-6 grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-lg bg-surface-2 p-3">
                      <dt className="text-xs text-fg-muted">{t("landing.coverage.documents")}</dt>
                      <dd className="mt-1 text-xl font-semibold tabular-nums">{formatNumber(locale, meta.documents)}</dd>
                    </div>
                    <div className="rounded-lg bg-surface-2 p-3">
                      <dt className="text-xs text-fg-muted">{t("landing.coverage.articles")}</dt>
                      <dd className="mt-1 text-xl font-semibold tabular-nums">{formatNumber(locale, meta.articles)}</dd>
                    </div>
                    <div className="rounded-lg bg-surface-2 p-3">
                      <dt className="text-xs text-fg-muted">{t("landing.coverage.updated")}</dt>
                      <dd className="mt-1 text-sm font-semibold">{formatDate(locale, meta.updated_at)}</dd>
                    </div>
                  </dl>
                </>
              ) : (
                <p className="mt-4 text-sm text-fg-muted">{t("landing.coverage.unavailable")}</p>
              )}
              <p className="mt-4 text-xs text-fg-muted">{t("landing.coverage.note")}</p>
            </div>
            <div className="card p-6" data-testid="coverage-unsupported">
              <h3 className="flex items-center gap-2 font-semibold">
                <Ban className="h-5 w-5 text-fg-muted" aria-hidden /> {t("landing.coverage.notYet")}
              </h3>
              <ul className="mt-4 space-y-2 text-sm">
                {UNSUPPORTED.map((k) => (
                  <li key={k} className="flex gap-2">
                    <span className="text-fg-muted" aria-hidden>
                      –
                    </span>
                    {t(k)}
                  </li>
                ))}
              </ul>
              <p className="mt-5 text-sm text-fg-muted">{t("landing.coverage.notYetBody")}</p>
              <TrackedLink href="/pricing?contact=field" cta="suggest_field" className="btn-secondary mt-4">
                {t("landing.coverage.suggest")}
              </TrackedLink>
            </div>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ theo đối tượng */}
      <section id="doi-tuong" className="scroll-mt-16 py-16" aria-labelledby="personas-title">
        <div className="mx-auto max-w-6xl px-4">
          <SectionHead id="personas-title" title={t("landing.personas.title")} lead={t("landing.personas.lead")} />
          <div className="mt-10 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            {PERSONAS.map((p) => (
              <div key={p.id} className="card flex flex-col p-5" data-testid={`persona-${p.id}`}>
                <h3 className="font-semibold">{t(p.title)}</h3>
                <p className="mt-1 text-sm text-fg-muted">{t(p.body)}</p>
                <ul className="-mx-2 mt-4 space-y-1">
                  {p.questions.map((q) => (
                    <li key={q}>
                      <SampleQuestion text={t(q)} persona={p.id} />
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ cách hoạt động + tin cậy */}
      <section id="cach-hoat-dong" className="scroll-mt-16 border-t border-line bg-surface-2 py-16" aria-labelledby="how-title">
        <div className="mx-auto max-w-6xl px-4">
          <SectionHead id="how-title" title={t("nav.howItWorks")} lead={t("landing.principles")} />
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {TRUST.map((s) => (
              <div key={s.title} className="card p-5">
                <s.icon className="h-6 w-6 text-brand" aria-hidden />
                <h3 className="mt-3 font-semibold">{t(s.title)}</h3>
                <p className="mt-2 text-sm leading-relaxed text-fg-muted">{t(s.body)}</p>
              </div>
            ))}
          </div>

          <h3 id="privacy-title" className="mt-16 text-center text-xl font-semibold">
            {t("landing.privacy.title")}
          </h3>
          <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5" aria-labelledby="privacy-title">
            {PRIVACY.map((s) => (
              <li key={s.title} className="card p-5">
                <s.icon className="h-5 w-5 text-brand" aria-hidden />
                <p className="mt-3 font-medium">{t(s.title)}</p>
                <p className="mt-1 text-sm leading-relaxed text-fg-muted">{t(s.body)}</p>
              </li>
            ))}
          </ul>
          <div className="mx-auto mt-8 max-w-3xl rounded-xl border border-dashed border-line bg-surface p-4 text-sm text-fg-muted">
            <p className="flex items-start gap-2">
              <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
              <span>
                {rich(t("landing.betaNote"), {
                  privacy: (c) => (
                    <Link href="/privacy" className="link">
                      {c}
                    </Link>
                  ),
                })}
              </span>
            </p>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ bảng giá */}
      <section className="py-16" aria-labelledby="pricing-title">
        <div className="mx-auto max-w-5xl px-4">
          <SectionHead id="pricing-title" title={t("landing.pricing.title")} lead={t("landing.pricing.lead")} />
          <div className="mt-10 grid gap-4 md:grid-cols-3">
            {plans.map((p) => (
              <div key={p.id} className={`card flex flex-col p-5 ${p.id === "pro" ? "border-brand" : ""}`}>
                <h3 className="font-semibold">{planName(t, p.id)}</h3>
                <p className="mt-1 text-sm text-fg-muted">{planTagline(t, p.id)}</p>
                <p className="mt-4 text-2xl font-semibold">
                  {p.id !== "free" && !p.price_vnd ? t("pricing.contact") : formatVnd(locale, p.price_vnd)}
                </p>
                <p className="mt-1 text-sm text-fg-muted">
                  {t("landing.pricing.questions", { n: formatLimit(t, locale, p.entitlements.questions_per_day) })}
                </p>
              </div>
            ))}
          </div>
          <div className="mt-6 text-center">
            <TrackedLink href="/pricing" cta="pricing_teaser" className="btn-secondary">
              {t("landing.seePricing")}
            </TrackedLink>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ FAQ */}
      <section className="border-t border-line bg-surface-2 py-16" aria-labelledby="faq-title">
        <div className="mx-auto max-w-3xl px-4">
          <SectionHead id="faq-title" title={t("nav.faq")} />
          <div className="mt-8 space-y-3">
            {FAQ_TEASER.map((f) => (
              <details key={f.q} className="card group p-4">
                <summary className="cursor-pointer list-none font-medium marker:hidden focus-visible:outline-2 focus-visible:outline-brand">
                  <span className="flex items-center justify-between gap-4">
                    {t(f.q)}
                    <span className="text-fg-muted transition-transform group-open:rotate-45" aria-hidden>
                      +
                    </span>
                  </span>
                </summary>
                <div className="mt-3 text-sm leading-relaxed text-fg-muted">{rich(t(f.a), faqLinks)}</div>
              </details>
            ))}
          </div>
          <p className="mt-6 text-center">
            <Link href="/faq" className="link text-sm">
              {t("landing.faq.more")}
            </Link>
          </p>
        </div>
      </section>

      {/* ------------------------------------------------------------------ CTA cuối + miễn trừ */}
      <section className="py-16" aria-labelledby="cta-title">
        <div className="mx-auto max-w-3xl px-4 text-center">
          <h2 id="cta-title" className="text-2xl font-semibold md:text-3xl">
            {t("landing.ctaTitle")}
          </h2>
          <p className="mt-3 text-fg-muted">{t("landing.ctaBody")}</p>
          <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
            <TrackedLink href="/try" cta="final_try" className="btn-primary px-6 py-3 text-base">
              {t("landing.askNow")}
            </TrackedLink>
            <TrackedLink href="/register" cta="final_register" className="btn-secondary px-6 py-3 text-base">
              {t("register.title")}
            </TrackedLink>
          </div>
          <p className="mx-auto mt-10 max-w-2xl text-xs leading-relaxed text-fg-muted" data-testid="legal-disclaimer">
            {t("landing.disclaimer")}
          </p>
        </div>
      </section>
    </>
  );
}
