import Link from "next/link";
import { BadgeCheck, CalendarClock, FileSearch, ShieldCheck } from "lucide-react";
import { DemoPreview } from "@/components/landing/DemoPreview";
import { getServerI18n } from "@/lib/i18n/server";
import { rich } from "@/lib/i18n/rich";
import type { PlainKey } from "@/lib/i18n/core";

const STEPS: { icon: typeof FileSearch; title: PlainKey; body: PlainKey }[] = [
  { icon: FileSearch, title: "landing.step1.title", body: "landing.step1.body" },
  { icon: CalendarClock, title: "landing.step2.title", body: "landing.step2.body" },
  { icon: ShieldCheck, title: "landing.step3.title", body: "landing.step3.body" },
];

export default async function LandingPage() {
  const { t } = await getServerI18n();
  return (
    <>
      <section className="mx-auto max-w-6xl px-4 pb-16 pt-14 md:pt-20">
        <div className="mx-auto max-w-3xl text-center">
          <p className="mb-4 inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1 text-xs font-medium text-brand">
            <BadgeCheck className="h-3.5 w-3.5" aria-hidden /> {t("landing.badge")}
          </p>
          <h1 className="text-balance text-4xl font-semibold tracking-tight md:text-5xl">
            {rich(t("landing.headline"), { em: (c) => <span className="text-brand">{c}</span> })}
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-pretty text-lg text-fg-muted">{t("landing.lead")}</p>
          <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/register" className="btn-primary px-6 py-3 text-base">
              {t("landing.startFree")}
            </Link>
            <Link href="/try" className="btn-secondary px-6 py-3 text-base">
              Dùng thử không cần đăng ký
            </Link>
            <Link href="/pricing" className="btn-secondary px-6 py-3 text-base">
              {t("landing.seePricing")}
            </Link>
          </div>
        </div>
        <div className="mx-auto mt-14 max-w-5xl">
          <DemoPreview />
          <p className="mt-3 text-center text-xs text-fg-muted">{t("landing.demoCaption")}</p>
        </div>
      </section>

      <section id="cach-hoat-dong" className="scroll-mt-16 border-t border-line bg-surface-2 py-16">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="text-center text-2xl font-semibold md:text-3xl">{t("nav.howItWorks")}</h2>
          <p className="mx-auto mt-3 max-w-2xl text-center text-fg-muted">{t("landing.principles")}</p>
          <div className="mt-10 grid gap-4 md:grid-cols-3">
            {STEPS.map((s) => (
              <div key={s.title} className="card p-6">
                <s.icon className="h-6 w-6 text-brand" aria-hidden />
                <h3 className="mt-4 font-semibold">{t(s.title)}</h3>
                <p className="mt-2 text-sm leading-relaxed text-fg-muted">{t(s.body)}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto max-w-3xl px-4 text-center">
          <h2 className="text-2xl font-semibold md:text-3xl">{t("landing.ctaTitle")}</h2>
          <p className="mt-3 text-fg-muted">{t("landing.ctaBody")}</p>
          <div className="mt-6 flex justify-center gap-3">
            <Link href="/register" className="btn-primary px-6 py-3 text-base">
              {t("register.title")}
            </Link>
            <Link href="/faq" className="btn-ghost px-6 py-3 text-base">
              {t("nav.faq")}
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
