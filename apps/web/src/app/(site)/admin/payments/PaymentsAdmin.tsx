"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, RotateCcw } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { OrderStatus } from "@/lib/billing";
import { planName } from "@/lib/format";
import type { PlainKey } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Modal } from "@/components/ui/Modal";
import { Spinner } from "@/components/ui/Spinner";

type AdminPayment = {
  id: string;
  order_code: number;
  org_id: string;
  org_name: string;
  user_email: string | null;
  method: string;
  provider: string;
  plan_id: string;
  months: number;
  amount_vnd: number;
  refunded_vnd: number;
  status: OrderStatus;
  provider_ref: string | null;
  provider_txn: string | null;
  failure_reason: string | null;
  created_at: string;
  paid_at: string | null;
  invoice_id: string | null;
  invoice_status: string | null;
  invoice_number: string | null;
  invoice_error: string | null;
};

type PaymentList = { items: AdminPayment[]; last_30_days: { paid_vnd: number; refunded_vnd: number } };

const STATUS: Record<OrderStatus, PlainKey> = {
  pending: "billing.order.pending",
  paid: "billing.order.paid",
  failed: "billing.order.failed",
  canceled: "billing.order.canceled",
  expired: "billing.order.expired",
  refunded: "billing.order.refunded",
};

export function PaymentsAdmin() {
  const { t, fmt } = useI18n();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const { data, error, reload } = useApiData<PaymentList>("/admin/payments", { status, q: query });
  const [target, setTarget] = useState<AdminPayment | null>(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [ref, setRef] = useState("");
  const [revoke, setRevoke] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  function open(p: AdminPayment) {
    setTarget(p);
    setAmount(String(p.amount_vnd - p.refunded_vnd));
    setReason("");
    setRef("");
    setRevoke(false);
  }

  async function refund(e: React.FormEvent) {
    e.preventDefault();
    if (!target) return;
    setBusy(true);
    setMsg(null);
    try {
      await api.post(`/admin/payments/${target.id}/refunds`, {
        amount_vnd: Number(amount),
        reason,
        provider_ref: ref,
        revoke_plan: revoke,
      });
      setMsg({ tone: "success", text: t("adminPay.refundSaved", { code: target.order_code }) });
      setTarget(null);
      reload();
    } catch (err) {
      setMsg({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  async function retryInvoice(p: AdminPayment) {
    setMsg(null);
    try {
      await api.post(`/admin/invoices/${p.invoice_id}/retry`);
      setMsg({ tone: "success", text: t("adminPay.invoiceRetried", { code: p.order_code }) });
      reload();
    } catch (err) {
      setMsg({ tone: "error", text: errorMessage(err) });
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex items-center gap-2">
        <Link href="/admin" className="btn-icon" aria-label={t("adminI18n.back")}>
          <ArrowLeft className="h-4 w-4" aria-hidden />
        </Link>
        <h1 className="text-2xl font-semibold">{t("adminPay.title")}</h1>
      </div>
      {data && (
        <p className="text-sm text-fg-muted">
          {t("adminPay.totals", {
            paid: fmt.vnd(data.last_30_days.paid_vnd),
            refunded: fmt.vnd(data.last_30_days.refunded_vnd),
          })}
        </p>
      )}
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(q.trim());
        }}
      >
        <select className="input w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label={t("billing.statusLabel")}>
          <option value="">{t("adminPay.allStatuses")}</option>
          {(Object.keys(STATUS) as OrderStatus[]).map((s) => (
            <option key={s} value={s}>
              {t(STATUS[s])}
            </option>
          ))}
        </select>
        <input
          className="input w-64"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={t("adminPay.search")}
          aria-label={t("adminPay.search")}
        />
        <button className="btn-secondary" type="submit">
          {t("adminPay.filter")}
        </button>
      </form>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      {error && <Alert tone="error">{error.message}</Alert>}
      {!data && !error && <Spinner />}
      {data && (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-fg-muted">
                <th scope="col" className="px-3 py-2 font-medium">{t("payqr.orderCode")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("adminPay.customer")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("common.plan")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("billing.col.method")}</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">{t("billing.col.amount")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("billing.statusLabel")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("billing.col.invoice")}</th>
                <th scope="col" className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.items.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-3 py-6 text-center text-fg-muted">
                    {t("billing.historyEmpty")}
                  </td>
                </tr>
              )}
              {data.items.map((p) => (
                <tr key={p.id} className="border-b border-line align-top">
                  <td className="px-3 py-2">
                    <span className="font-mono">{p.order_code}</span>
                    <div className="text-xs text-fg-muted">{fmt.date(p.created_at, true)}</div>
                  </td>
                  <td className="px-3 py-2">
                    {p.org_name}
                    <div className="text-xs text-fg-muted">{p.user_email}</div>
                  </td>
                  <td className="px-3 py-2">
                    {planName(t, p.plan_id)} · {t("payqr.months", { n: p.months })}
                  </td>
                  <td className="px-3 py-2">
                    {p.method}
                    {p.provider !== p.method && <span className="text-xs text-fg-muted"> ({p.provider})</span>}
                    {p.provider_ref && <div className="font-mono text-xs text-fg-muted">{p.provider_ref}</div>}
                  </td>
                  <td className="px-3 py-2 text-right">
                    {fmt.vnd(p.amount_vnd)}
                    {p.refunded_vnd > 0 && (
                      <div className="text-xs text-fg-muted">{t("billing.refunded", { amount: fmt.vnd(p.refunded_vnd) })}</div>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    {t(STATUS[p.status])}
                    {p.failure_reason && <div className="text-xs text-fg-muted">{p.failure_reason}</div>}
                  </td>
                  <td className="px-3 py-2">
                    {p.invoice_number ?? p.invoice_status ?? "—"}
                    {p.invoice_status === "failed" && (
                      <>
                        <div className="max-w-[16rem] truncate text-xs text-red-600" title={p.invoice_error ?? ""}>
                          {p.invoice_error}
                        </div>
                        <button className="btn-ghost px-2 py-1 text-xs" onClick={() => void retryInvoice(p)}>
                          <RotateCcw className="h-3 w-3" aria-hidden /> {t("adminPay.retryInvoice")}
                        </button>
                      </>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right">
                    {p.status === "paid" && (
                      <button className="btn-secondary px-2 py-1 text-xs" onClick={() => open(p)}>
                        {t("adminPay.refund")}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={target !== null} onClose={() => setTarget(null)} title={t("adminPay.refundTitle")}>
        {target && (
          <form onSubmit={refund} className="space-y-3">
            <p className="text-sm text-fg-muted">{t("adminPay.refundHint")}</p>
            <label className="block text-sm">
              <span className="mb-1 block font-medium">{t("adminPay.refundAmount")}</span>
              <input
                className="input w-full"
                type="number"
                min={1}
                max={target.amount_vnd - target.refunded_vnd}
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                required
              />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block font-medium">{t("adminPay.refundRef")}</span>
              <input className="input w-full" value={ref} onChange={(e) => setRef(e.target.value)} maxLength={200} />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block font-medium">{t("adminPay.refundReason")}</span>
              <input className="input w-full" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={revoke} onChange={(e) => setRevoke(e.target.checked)} />
              {t("adminPay.revokePlan")}
            </label>
            <button className="btn-primary w-full" type="submit" disabled={busy}>
              {busy ? t("common.processing") : t("adminPay.refundSubmit")}
            </button>
          </form>
        )}
      </Modal>
    </div>
  );
}
