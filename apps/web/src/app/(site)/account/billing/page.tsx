"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import type { Subscription } from "@/lib/types";
import { buyerErrors, EMPTY_BUYER, type Buyer, type OrderStatus, type PaymentOrder } from "@/lib/billing";
import { BuyerForm } from "@/components/billing/BuyerForm";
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

const ORDER_STATUS: Record<OrderStatus, PlainKey> = {
  pending: "billing.order.pending",
  paid: "billing.order.paid",
  failed: "billing.order.failed",
  canceled: "billing.order.canceled",
  expired: "billing.order.expired",
  refunded: "billing.order.refunded",
};

const METHOD: Record<string, PlainKey> = {
  payos: "checkoutPage.method.payos",
  vnpay: "checkoutPage.method.vnpay",
};

const PROVIDER: Record<string, PlainKey> = {
  payos: "checkoutPage.method.payos",
  vnpay: "checkoutPage.method.vnpay",
  stripe: "checkoutPage.method.card",
  mock: "billing.providerName.mock",
  manual: "billing.providerName.manual",
};

function History() {
  const { data, error } = useApiData<PaymentOrder[]>("/billing/history");
  const { t, fmt } = useI18n();
  return (
    <Section title={t("billing.history")}>
      {error && <Alert tone="error">{error.message}</Alert>}
      {!data && !error && <Spinner />}
      {data && data.length === 0 && <p className="text-sm text-fg-muted">{t("billing.historyEmpty")}</p>}
      {data && data.length > 0 && (
        <div className="-mx-2 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-fg-muted">
                <th scope="col" className="px-2 py-2 font-medium">{t("billing.col.date")}</th>
                <th scope="col" className="px-2 py-2 font-medium">{t("common.plan")}</th>
                <th scope="col" className="px-2 py-2 font-medium">{t("billing.col.method")}</th>
                <th scope="col" className="px-2 py-2 text-right font-medium">{t("billing.col.amount")}</th>
                <th scope="col" className="px-2 py-2 font-medium">{t("billing.statusLabel")}</th>
                <th scope="col" className="px-2 py-2 font-medium">{t("billing.col.invoice")}</th>
              </tr>
            </thead>
            <tbody>
              {data.map((o) => (
                <tr key={o.order_code} className="border-b border-line align-top">
                  <td className="px-2 py-2">
                    {fmt.date(o.paid_at ?? o.created_at)}
                    <div className="font-mono text-xs text-fg-muted">#{o.order_code}</div>
                  </td>
                  <td className="px-2 py-2">
                    {planName(t, o.plan_id)} · {t("payqr.months", { n: o.months })}
                  </td>
                  <td className="px-2 py-2">{METHOD[o.method] ? t(METHOD[o.method]) : o.method}</td>
                  <td className="px-2 py-2 text-right">
                    {fmt.vnd(o.amount_vnd)}
                    {o.refunded_vnd > 0 && (
                      <div className="text-xs text-fg-muted">{t("billing.refunded", { amount: fmt.vnd(o.refunded_vnd) })}</div>
                    )}
                  </td>
                  <td className="px-2 py-2">
                    {t(ORDER_STATUS[o.status])}
                    {o.status === "pending" && (
                      <div>
                        <Link href={`/billing/pay/${o.order_code}`} className="text-xs text-brand hover:underline">
                          {t("billing.continuePay")}
                        </Link>
                      </div>
                    )}
                  </td>
                  <td className="px-2 py-2">
                    {!o.invoice ? (
                      "—"
                    ) : o.invoice.status === "issued" ? (
                      <div>
                        {o.invoice.pdf_url ? (
                          <a href={o.invoice.pdf_url} target="_blank" rel="noopener noreferrer" className="text-brand hover:underline">
                            {t("billing.invoiceDownload", { number: o.invoice.invoice_number ?? "—" })}
                          </a>
                        ) : (
                          <span>{o.invoice.invoice_number}</span>
                        )}
                        {o.invoice.lookup_code && (
                          <div className="text-xs text-fg-muted">
                            {t("billing.lookupCode", { code: o.invoice.lookup_code })}
                          </div>
                        )}
                      </div>
                    ) : o.invoice.status === "failed" ? (
                      <span className="text-xs">{t("billing.invoiceFailed")}</span>
                    ) : (
                      <span className="text-xs text-fg-muted">{t("billing.invoicePending")}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function InvoiceProfile() {
  const { data } = useApiData<Buyer | null>("/billing/profile");
  const { t } = useI18n();
  const [draft, setDraft] = useState<Buyer | null>(null);
  const [showErrors, setShowErrors] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const value = draft ?? (data ? { ...EMPTY_BUYER, ...data } : EMPTY_BUYER);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    if (Object.keys(buyerErrors(value)).length) {
      setShowErrors(true);
      return;
    }
    setSaving(true);
    try {
      await api.patch("/billing/profile", value);
      setMsg({ tone: "success", text: t("billing.profileSaved") });
    } catch (err) {
      setMsg({ tone: "error", text: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Section title={t("billing.profileTitle")} description={t("billing.profileDesc")}>
      <form onSubmit={save} className="space-y-3">
        <BuyerForm value={value} onChange={setDraft} showErrors={showErrors} idPrefix="profile" />
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <button type="submit" className="btn-secondary" disabled={saving}>
          {saving ? t("common.saving") : t("common.save")}
        </button>
      </form>
    </Section>
  );
}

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

  // Trả trước (PayOS/VNPay) luôn có grace_until = hết kỳ + ân hạn: chỉ cảnh báo khi đã quá hạn (past_due).
  const inGrace = data?.status === "past_due" && data.grace_until && new Date(data.grace_until).getTime() > now;
  const prepaid = data?.provider === "payos" || data?.provider === "vnpay";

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
                <dd>{PROVIDER[data.provider] ? t(PROVIDER[data.provider]) : data.provider || "—"}</dd>
              </div>
            </dl>
            <div className="flex flex-wrap gap-2">
              {data.plan_id !== "business" && !prepaid && (
                <Link href="/pricing" className="btn-primary">
                  {t("usage.upgrade")}
                </Link>
              )}
              {prepaid && data.plan_id !== "free" && (
                <Link href={`/checkout?plan=${data.plan_id}`} className="btn-primary">
                  {t("billing.renew")}
                </Link>
              )}
              {data.plan_id !== "free" && data.provider === "stripe" && (
                <button className="btn-secondary" onClick={() => void portal()} disabled={busy}>
                  {busy ? t("common.opening") : t("billing.manage")}
                </button>
              )}
            </div>
          </div>
        )}
        {data && prepaid && <p className="mt-3 text-xs text-fg-muted">{t("billing.prepaidNote")}</p>}
      </Section>
      <History />
      <InvoiceProfile />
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
