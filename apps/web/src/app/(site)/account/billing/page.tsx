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
import { formatDate, PLAN_NAMES } from "@/lib/format";

const STATUS: Record<string, string> = {
  active: "Đang hoạt động",
  trialing: "Đang dùng thử",
  past_due: "Quá hạn thanh toán",
  canceled: "Đã hủy",
  incomplete: "Chưa hoàn tất",
  unpaid: "Chưa thanh toán",
  none: "Chưa đăng ký",
};

function Billing() {
  const success = useSearchParams().get("success");
  const { data, error } = useApiData<Subscription>("/billing/subscription");
  const [busy, setBusy] = useState(false);
  const [now] = useState(() => Date.now());
  const [err, setErr] = useState<string | null>(null);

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
      <PageTitle>Gói & thanh toán</PageTitle>
      {success && <Alert tone="success">Thanh toán thành công! Gói mới đã được kích hoạt. Cảm ơn bạn đã ủng hộ.</Alert>}
      {inGrace && (
        <Alert tone="warning">
          Thanh toán gần nhất chưa thành công. Bạn vẫn dùng được gói hiện tại đến {formatDate(data!.grace_until)}; vui lòng cập
          nhật phương thức thanh toán để không bị gián đoạn.
        </Alert>
      )}
      {err && <Alert tone="error">{err}</Alert>}
      <Section title="Gói hiện tại">
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data && (
          <div className="space-y-4">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-fg-muted">Gói</dt>
                <dd className="text-lg font-semibold">{PLAN_NAMES[data.plan_id] ?? data.plan_id}</dd>
              </div>
              <div>
                <dt className="text-fg-muted">Trạng thái</dt>
                <dd className="font-medium">{STATUS[data.status] ?? data.status}</dd>
              </div>
              <div>
                <dt className="text-fg-muted">Kỳ hiện tại kết thúc</dt>
                <dd>{formatDate(data.current_period_end)}</dd>
              </div>
              <div>
                <dt className="text-fg-muted">Nhà cung cấp thanh toán</dt>
                <dd>{data.provider || "—"}</dd>
              </div>
            </dl>
            <div className="flex flex-wrap gap-2">
              {data.plan_id !== "business" && (
                <Link href="/pricing" className="btn-primary">
                  Nâng cấp gói
                </Link>
              )}
              {data.plan_id !== "free" && (
                <button className="btn-secondary" onClick={() => void portal()} disabled={busy}>
                  {busy ? "Đang mở…" : "Quản lý thanh toán / hủy gói"}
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
