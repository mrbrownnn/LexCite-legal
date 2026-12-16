"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CreditCard, FlaskConical } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { PLAN_NAMES } from "@/lib/format";

function MockCheckout() {
  const params = useSearchParams();
  const router = useRouter();
  const { reloadMe } = useAuth();
  const plan = params.get("plan") || "pro";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function complete() {
    setBusy(true);
    setError(null);
    try {
      await api.post("/billing/mock/complete", { plan_id: plan });
      await reloadMe();
      router.push("/account/billing?success=1");
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-16">
      <div className="card p-6">
        <p className="badge mb-4 bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100">
          <FlaskConical className="h-3 w-3" aria-hidden /> Chế độ demo
        </p>
        <h1 className="text-xl font-semibold">Thanh toán thử nghiệm</h1>
        <p className="mt-2 text-sm text-fg-muted">
          Đây là trang thanh toán giả lập dùng khi máy chủ chạy với <code>BILLING_PROVIDER=mock</code>. Không có khoản tiền thật
          nào bị trừ.
        </p>
        <div className="mt-5 rounded-lg bg-surface-2 p-4 text-sm">
          <div className="flex justify-between">
            <span>Gói</span>
            <strong>{PLAN_NAMES[plan] ?? plan}</strong>
          </div>
        </div>
        {error && (
          <Alert tone="error" className="mt-4">
            {error}
          </Alert>
        )}
        <button className="btn-primary mt-5 w-full py-2.5" onClick={complete} disabled={busy}>
          <CreditCard className="h-4 w-4" aria-hidden />
          {busy ? "Đang xử lý…" : "Hoàn tất thanh toán thử"}
        </button>
        <button className="btn-ghost mt-2 w-full" onClick={() => router.push("/pricing")} disabled={busy}>
          Quay lại bảng giá
        </button>
      </div>
    </div>
  );
}

export default function MockBillingPage() {
  return (
    <RequireAuth>
      <Suspense>
        <MockCheckout />
      </Suspense>
    </RequireAuth>
  );
}
