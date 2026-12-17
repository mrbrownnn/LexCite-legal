"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { Spinner } from "@/components/ui/Spinner";
import { formatLimit, planName } from "@/lib/format";
import { useI18n } from "@/lib/i18n/I18nProvider";

function Meter({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  const pct = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const { t, locale, fmt } = useI18n();
  const color = pct >= 100 ? "bg-red-500" : pct >= 80 ? "bg-amber-500" : "bg-brand";
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm">
        <span>{label}</span>
        <span className="font-medium">
          {fmt.number(used)} / {formatLimit(t, locale, limit)}
        </span>
      </div>
      {limit ? (
        <div className="h-2 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
          <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
        </div>
      ) : (
        <p className="text-xs text-fg-muted">{t("usage.unlimited")}</p>
      )}
    </div>
  );
}

export default function UsagePage() {
  const { me, reloadMe } = useAuth();
  const { t, locale, fmt } = useI18n();
  useEffect(() => {
    void reloadMe();
  }, [reloadMe]);
  if (!me) return <Spinner />;
  const e = me.entitlements;
  return (
    <>
      <PageTitle sub={t("usage.currentPlan", { plan: planName(t, me.org.plan) })}>{t("account.nav.usage")}</PageTitle>
      <Section title={t("usage.today")}>
        <div className="space-y-5">
          <Meter label={t("usage.questionsToday")} used={me.usage.questions_today} limit={me.usage.questions_per_day} />
          <p className="text-sm text-fg-muted">{t("usage.rate", { n: me.usage.rate_per_minute })}</p>
          {me.usage.cost_today_usd > 0 && (
            <p className="text-xs text-fg-muted">{t("usage.cost", { cost: fmt.usd(me.usage.cost_today_usd, 4) })}</p>
          )}
        </div>
      </Section>
      <Section title={t("usage.entitlements")}>
        <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">{t("plan.row.history")}</dt><dd>{e.history_days === null ? t("plan.value.forever") : t("plan.value.days", { n: e.history_days })}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">{t("plan.row.privateDocs")}</dt><dd>{e.private_docs}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">{t("plan.row.export")}</dt><dd>{e.export ? t("common.yes") : t("common.no")}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">{t("usage.watch")}</dt><dd>{e.watch_provisions ? t("common.yes") : t("common.no")}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">{t("plan.row.members")}</dt><dd>{formatLimit(t, locale, e.members)}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">{t("plan.row.apiKeys")}</dt><dd>{e.api_keys ? t("common.yes") : t("common.no")}</dd></div>
        </dl>
        {me.org.plan !== "business" && (
          <Link href="/pricing" className="btn-primary mt-5">
            {t("usage.upgrade")}
          </Link>
        )}
      </Section>
    </>
  );
}
