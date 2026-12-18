"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, Clock, XCircle } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { orderCodeFromParams, type PaymentOrder } from "@/lib/billing";
import { planName } from "@/lib/format";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";

const POLL_MS = 3000;
const MAX_POLLS = 40;

/** Trang kết quả sau khi quay về từ PayOS / VNPay. Trạng thái đơn luôn lấy từ API (webhook/IPN/đối soát cập nhật),
 *  tham số trên URL chỉ để biết mã đơn; tham số VNPay được gửi lên API để xác minh chữ ký. */
export function ResultClient() {
  const params = useSearchParams();
  const { reloadMe } = useAuth();
  const { t, fmt } = useI18n();
  const code = orderCodeFromParams(params);
  const [order, setOrder] = useState<PaymentOrder | null>(null);
  const [error, setError] = useState<string | null>(code === null ? "missing" : null);
  const [gaveUp, setGaveUp] = useState(false);
  const qs = params.toString();

  useEffect(() => {
    if (code === null) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let n = 0;
    async function run() {
      try {
        const sp = new URLSearchParams(qs);
        if (n === 0 && sp.get("vnp_SecureHash")) {
          const vnp: Record<string, string> = {};
          sp.forEach((v, k) => {
            if (k.startsWith("vnp_")) vnp[k] = v;
          });
          await api.get("/billing/return/vnpay", { query: vnp });
        }
        const o = await api.get<PaymentOrder>(`/billing/orders/${code}`);
        if (stop) return;
        setOrder(o);
        if (o.status !== "pending") {
          if (o.status === "paid") await reloadMe();
          return;
        }
      } catch (e) {
        if (!stop) setError(errorMessage(e));
        return;
      }
      n += 1;
      if (n >= MAX_POLLS) setGaveUp(true);
      else if (!stop) timer = setTimeout(run, POLL_MS);
    }
    void run();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [code, qs, reloadMe]);

  if (error) return <Alert tone="error">{error === "missing" ? t("result.missing") : error}</Alert>;
  if (!order) return <Spinner />;

  const paid = order.status === "paid" || order.status === "refunded";
  const pending = order.status === "pending";
  const Icon = paid ? CheckCircle2 : pending ? Clock : XCircle;
  return (
    <div className="card mx-auto max-w-md space-y-4 p-6 text-center">
      <Icon className={`mx-auto h-12 w-12 ${paid ? "text-emerald-600" : pending ? "text-amber-500" : "text-red-600"}`} aria-hidden />
      <h1 className="text-xl font-semibold">
        {paid ? t("result.paidTitle") : pending ? t("result.pendingTitle") : t("result.failedTitle")}
      </h1>
      <p className="text-sm text-fg-muted">
        {paid
          ? t("result.paidBody", { plan: planName(t, order.plan_id), date: fmt.date(order.period_end) })
          : pending
            ? gaveUp
              ? t("result.pendingLong")
              : t("result.pendingBody")
            : t("result.failedBody")}
      </p>
      <dl className="space-y-1 text-left text-sm">
        <div className="flex justify-between">
          <dt>{t("payqr.orderCode")}</dt>
          <dd className="font-mono">{order.order_code}</dd>
        </div>
        <div className="flex justify-between">
          <dt>{t("checkoutPage.total")}</dt>
          <dd>{fmt.vnd(order.amount_vnd)}</dd>
        </div>
      </dl>
      {paid && <p className="text-xs text-fg-muted">{t("result.invoiceNote")}</p>}
      <div className="flex flex-col gap-2">
        {paid ? (
          <>
            <Link href="/chat" className="btn-primary">
              {t("result.startChat")}
            </Link>
            <Link href="/account/billing" className="btn-secondary">
              {t("result.viewBilling")}
            </Link>
          </>
        ) : pending ? (
          <Link href="/account/billing" className="btn-secondary">
            {t("result.viewBilling")}
          </Link>
        ) : (
          <Link href={`/checkout?plan=${order.plan_id}`} className="btn-primary">
            {t("result.tryAgain")}
          </Link>
        )}
      </div>
    </div>
  );
}
