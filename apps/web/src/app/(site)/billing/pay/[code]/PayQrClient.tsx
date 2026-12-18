"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import QRCode from "qrcode";
import { ExternalLink, FlaskConical } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { isFinal, type PaymentOrder } from "@/lib/billing";
import { planName } from "@/lib/format";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";

const POLL_MS = 3000;

/** Trang chờ chuyển khoản VietQR: vẽ mã QR, hỏi trạng thái đơn mỗi 3 giây, xong thì sang trang kết quả. */
export function PayQrClient({ code }: { code: string }) {
  const router = useRouter();
  const { reloadMe } = useAuth();
  const { t, fmt } = useI18n();
  const [order, setOrder] = useState<PaymentOrder | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function poll() {
      try {
        const o = await api.get<PaymentOrder>(`/billing/orders/${code}`);
        if (stop) return;
        setOrder(o);
        setError(null);
        if (isFinal(o.status)) {
          if (o.status === "paid") await reloadMe();
          router.replace(`/billing/result?order=${code}`);
          return;
        }
      } catch (e) {
        if (!stop) setError(errorMessage(e));
      }
      if (!stop) timer = setTimeout(poll, POLL_MS);
    }
    void poll();
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      stop = true;
      clearTimeout(timer);
      clearInterval(tick);
    };
  }, [code, router, reloadMe]);

  const qrText = order?.qr_code ?? null;
  useEffect(() => {
    if (!qrText) return;
    let cancelled = false;
    QRCode.toDataURL(qrText, { margin: 1, width: 260, errorCorrectionLevel: "M" })
      .then((url) => !cancelled && setQr(url))
      .catch(() => !cancelled && setQr(null));
    return () => {
      cancelled = true;
    };
  }, [qrText]);

  async function simulate() {
    setBusy(true);
    try {
      await api.post(`/billing/mock/orders/${code}/pay`);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    try {
      await api.post(`/billing/orders/${code}/cancel`);
      router.replace(`/billing/result?order=${code}`);
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  if (!order) return error ? <Alert tone="error">{error}</Alert> : <Spinner />;
  const left = Math.max(0, Math.floor((new Date(order.expires_at).getTime() - now) / 1000));
  const mm = String(Math.floor(left / 60)).padStart(2, "0");
  const ss = String(left % 60).padStart(2, "0");

  return (
    <div className="card mx-auto max-w-md space-y-4 p-6 text-center">
      {order.provider === "mock" && (
        <p className="badge mx-auto bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100">
          <FlaskConical className="h-3 w-3" aria-hidden /> {t("billing.mock.badge")}
        </p>
      )}
      <h1 className="text-xl font-semibold">{t("payqr.title")}</h1>
      <p className="text-sm text-fg-muted">{t("payqr.instructions")}</p>
      <div className="mx-auto flex h-[260px] w-[260px] items-center justify-center rounded-lg bg-white p-2">
        {/* eslint-disable-next-line @next/next/no-img-element -- ảnh data: URL sinh tại trình duyệt */}
        {qr ? <img src={qr} alt={t("payqr.qrAlt")} width={260} height={260} /> : <Spinner />}
      </div>
      <dl className="space-y-1 text-sm">
        <div className="flex justify-between">
          <dt>{t("common.plan")}</dt>
          <dd>
            {planName(t, order.plan_id)} · {t("payqr.months", { n: order.months })}
          </dd>
        </div>
        <div className="flex justify-between">
          <dt>{t("checkoutPage.total")}</dt>
          <dd className="font-semibold">{fmt.vnd(order.amount_vnd)}</dd>
        </div>
        <div className="flex justify-between">
          <dt>{t("payqr.orderCode")}</dt>
          <dd className="font-mono">{order.order_code}</dd>
        </div>
      </dl>
      <p className="text-sm" aria-live="polite">
        {left > 0 ? t("payqr.waiting", { time: `${mm}:${ss}` }) : t("payqr.expiredSoon")}
      </p>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex flex-col gap-2">
        {order.provider === "mock" ? (
          <button className="btn-primary" onClick={() => void simulate()} disabled={busy}>
            {t("payqr.simulate")}
          </button>
        ) : (
          order.checkout_url && (
            <a className="btn-secondary" href={order.checkout_url} target="_blank" rel="noopener noreferrer">
              <ExternalLink className="h-4 w-4" aria-hidden /> {t("payqr.openGateway")}
            </a>
          )
        )}
        <button className="btn-ghost" onClick={() => void cancel()} disabled={busy}>
          {t("payqr.cancel")}
        </button>
      </div>
    </div>
  );
}
