"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import type { Subscription } from "@/lib/types";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { planName } from "@/lib/format";
import type { PlainKey } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";

const STATUS: Record<string, PlainKey> = {
  active: "billing.status.active",
  trialing: "billing.status.trialing",
  past_due: "billing.status.past_due",
  canceled: "billing.status.canceled",
  incomplete: "billing.status.incomplete",
  unpaid: "billing.status.unpaid",
  none: "billing.status.none",
};

function Billing() {
  const success = useSearchParams().get("success");
  const { data, error } = useApiData<Subscription>("/billing/subscription");
  const [busy, setBusy] = useState(false);
  const [now] = useState(() => Date.now());
  const [err, setErr] = useState<string | null>(null);
  const { t, fmt } = useI18n();

  async function portal() {
    setBusy(true);
    setErr(null);
    try {
      const { url } = await api.post<{ url: string }>("/billing/portal");
      window.location.assign(url);
    } catch (e) {
      setErr(errorMessage(e));
      setBusy(false);
    }
  }

  const inGrace = data?.grace_until && new Date(data.grace_until).getTime() > now;

  return (
    <>
      <PageTitle>{t("account.nav.billing")}</PageTitle>
      {success && <Alert tone="success">{t("billing.success")}</Alert>}
      {inGrace && (
        <Alert tone="warning">
          {t("billing.grace", { date: fmt.date(data!.grace_until) })}
        </Alert>
      )}
      {err && <Alert tone="error">{err}</Alert>}
      <Section title={t("pricing.current")}>
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data && (
          <div className="space-y-4">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-fg-muted">{t("common.plan")}</dt>
                <dd className="text-lg font-semibold">{planName(t, data.plan_id)}</dd>
              </div>
              <div>
                <dt className="text-fg-muted">{t("billing.statusLabel")}</dt>
                <dd className="font-medium">{STATUS[data.status] ? t(STATUS[data.status]) : data.status}</dd>
              </div>
              <div>
                <dt className="text-fg-muted">{t("billing.periodEnd")}</dt>
                <dd>{fmt.date(data.current_period_end)}</dd>
              </div>
              <div>
                <dt className="text-fg-muted">{t("billing.provider")}</dt>
                <dd>{data.provider || "—"}</dd>
              </div>
            </dl>
            <div className="flex flex-wrap gap-2">
              {data.plan_id !== "business" && (
                <Link href="/pricing" className="btn-primary">
                  {t("usage.upgrade")}
                </Link>
              )}
              {data.plan_id !== "free" && (
                <button className="btn-secondary" onClick={() => void portal()} disabled={busy}>
                  {busy ? t("common.opening") : t("billing.manage")}
                </button>
              )}
            </div>
          </div>
        )}
      </Section>
    </>
  );
}

export default function BillingPage() {
  return (
    <Suspense>
      <Billing />
    </Suspense>
  );
}
