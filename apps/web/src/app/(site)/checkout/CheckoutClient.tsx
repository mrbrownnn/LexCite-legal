"use client";

import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CreditCard, Landmark, QrCode } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import {
  buyerErrors,
  EMPTY_BUYER,
  periodSummary,
  type BillingOptions,
  type Buyer,
  type CheckoutResponse,
  type PayMethod,
} from "@/lib/billing";
import { planName } from "@/lib/format";
import type { PlainKey } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { useApiData } from "@/components/account/useApiData";
import { BuyerForm } from "@/components/billing/BuyerForm";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";

const METHOD_LABEL: Record<PayMethod, { label: PlainKey; desc: PlainKey; Icon: typeof QrCode }> = {
  payos: { label: "checkoutPage.method.payos", desc: "checkoutPage.method.payosDesc", Icon: QrCode },
  vnpay: { label: "checkoutPage.method.vnpay", desc: "checkoutPage.method.vnpayDesc", Icon: Landmark },
  card: { label: "checkoutPage.method.card", desc: "checkoutPage.method.cardDesc", Icon: CreditCard },
};

const PERIOD_LABEL: Record<number, PlainKey> = {
  1: "checkoutPage.period.1",
  3: "checkoutPage.period.3",
  12: "checkoutPage.period.12",
};

export function CheckoutClient() {
  const params = useSearchParams();
  const router = useRouter();
  const plan = params.get("plan") || "pro";
  const { t, fmt } = useI18n();
  const opts = useApiData<BillingOptions>("/billing/options");
  const profile = useApiData<Buyer | null>("/billing/profile");
  const [chosen, setMethod] = useState<PayMethod>("payos");
  const [months, setMonths] = useState(Number(params.get("months")) || 1);
  const [wantInvoice, setWantInvoice] = useState(false);
  const [buyer, setBuyer] = useState<Buyer>(EMPTY_BUYER);
  const [showErrors, setShowErrors] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Điền sẵn thông tin xuất hóa đơn đã lưu (một lần, khi tải xong).
  const [prefilled, setPrefilled] = useState(false);
  if (!prefilled && profile.data !== null && !profile.loading) {
    setPrefilled(true);
    if (profile.data) {
      setBuyer({ ...EMPTY_BUYER, ...profile.data });
      setWantInvoice(true);
    }
  }

  // Phương thức mặc định: phương thức khả dụng đầu tiên.
  const available = opts.data?.methods.filter((m) => m.available).map((m) => m.id) ?? [];
  const method: PayMethod = available.includes(chosen) ? chosen : (available[0] ?? chosen);

  const periods = (opts.data?.periods ?? []).filter((p) => p.plan_id === plan);
  const summary = opts.data ? periodSummary(opts.data.periods, plan, method === "card" ? 1 : months) : null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (method !== "card" && wantInvoice && Object.keys(buyerErrors(buyer)).length) {
      setShowErrors(true);
      return;
    }
    setBusy(true);
    try {
      const body =
        method === "card"
          ? { plan_id: plan, method }
          : { plan_id: plan, method, months, buyer: wantInvoice ? buyer : null };
      const res = await api.post<CheckoutResponse>("/billing/checkout", body);
      const target = new URL(res.url, window.location.origin);
      if (target.origin === window.location.origin) router.push(target.pathname + target.search);
      else window.location.assign(res.url);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  if (opts.error) return <Alert tone="error">{opts.error.message}</Alert>;
  if (!opts.data) return <Spinner />;

  return (
    <form onSubmit={submit} className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="space-y-6">
        {opts.data.sandbox && <Alert tone="info">{t("checkoutPage.sandbox")}</Alert>}
        <section className="card p-5">
          <h2 className="text-base font-semibold">{t("checkoutPage.methodTitle")}</h2>
          <div className="mt-3 grid gap-2" role="radiogroup" aria-label={t("checkoutPage.methodTitle")}>
            {opts.data.methods.map((m) => {
              const { label, desc, Icon } = METHOD_LABEL[m.id];
              return (
                <label
                  key={m.id}
                  className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${
                    method === m.id ? "border-brand ring-1 ring-brand" : "border-line"
                  } ${m.available ? "" : "cursor-not-allowed opacity-50"}`}
                >
                  <input
                    type="radio"
                    name="method"
                    className="mt-1"
                    checked={method === m.id}
                    disabled={!m.available}
                    onChange={() => setMethod(m.id)}
                  />
                  <Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand" aria-hidden />
                  <span>
                    <span className="block font-medium">{t(label)}</span>
                    <span className="block text-sm text-fg-muted">
                      {m.available ? t(desc) : t("checkoutPage.method.unavailable")}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </section>

        {method !== "card" ? (
          <section className="card p-5">
            <h2 className="text-base font-semibold">{t("checkoutPage.periodTitle")}</h2>
            <p className="mt-1 text-sm text-fg-muted">{t("checkoutPage.periodHint")}</p>
            <div className="mt-3 grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label={t("checkoutPage.periodTitle")}>
              {periods.map((p) => {
                const s = periodSummary(opts.data!.periods, plan, p.months)!;
                return (
                  <label
                    key={p.months}
                    className={`cursor-pointer rounded-lg border p-3 ${
                      months === p.months ? "border-brand ring-1 ring-brand" : "border-line"
                    }`}
                  >
                    <input
                      type="radio"
                      name="months"
                      className="sr-only"
                      checked={months === p.months}
                      onChange={() => setMonths(p.months)}
                    />
                    <span className="block font-medium">{PERIOD_LABEL[p.months] ? t(PERIOD_LABEL[p.months]) : p.months}</span>
                    <span className="block text-lg font-semibold">{fmt.vnd(p.price_vnd)}</span>
                    <span className="block text-xs text-fg-muted">
                      {t("checkoutPage.perMonth", { price: fmt.vnd(s.perMonth) })}
                    </span>
                    {s.savePct > 0 && (
                      <span className="badge mt-1 bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100">
                        {t("checkoutPage.save", { pct: s.savePct })}
                      </span>
                    )}
                  </label>
                );
              })}
            </div>
          </section>
        ) : (
          <Alert tone="info">{t("checkoutPage.cardHint")}</Alert>
        )}

        {method !== "card" && (
          <section className="card p-5">
            <label className="flex items-center gap-2 font-medium">
              <input type="checkbox" checked={wantInvoice} onChange={(e) => setWantInvoice(e.target.checked)} />
              {t("checkoutPage.invoiceToggle")}
            </label>
            <p className="mt-1 text-sm text-fg-muted">{t("checkoutPage.invoiceHint")}</p>
            {wantInvoice && (
              <div className="mt-4">
                <BuyerForm value={buyer} onChange={setBuyer} showErrors={showErrors} />
              </div>
            )}
          </section>
        )}
      </div>

      <aside className="card h-fit space-y-3 p-5">
        <h2 className="text-base font-semibold">{t("checkoutPage.summary")}</h2>
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between">
            <dt>{t("common.plan")}</dt>
            <dd className="font-medium">{planName(t, plan)}</dd>
          </div>
          {method !== "card" && (
            <div className="flex justify-between">
              <dt>{t("checkoutPage.periodTitle")}</dt>
              <dd>{PERIOD_LABEL[months] ? t(PERIOD_LABEL[months]) : months}</dd>
            </div>
          )}
          <div className="flex justify-between border-t border-line pt-2 text-base">
            <dt className="font-medium">{t("checkoutPage.total")}</dt>
            <dd className="font-semibold">
              {summary ? fmt.vnd(summary.price) : "—"}
              {method === "card" && <span className="text-xs font-normal text-fg-muted"> {t("pricing.perMonth")}</span>}
            </dd>
          </div>
        </dl>
        <p className="text-xs text-fg-muted">
          {opts.data.vat_rate === "KCT" ? t("checkoutPage.vatExempt") : t("checkoutPage.vatIncluded", { rate: opts.data.vat_rate })}
        </p>
        {error && <Alert tone="error">{error}</Alert>}
        <button type="submit" className="btn-primary w-full py-2.5" disabled={busy || !available.includes(method)}>
          {busy ? t("pricing.redirecting") : t("checkoutPage.pay")}
        </button>
        <p className="text-xs text-fg-muted">{t("checkoutPage.prepaidNote")}</p>
      </aside>
    </form>
  );
}
