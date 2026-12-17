"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CreditCard, FlaskConical } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { planName } from "@/lib/format";
import { useT } from "@/lib/i18n/I18nProvider";
import { rich } from "@/lib/i18n/rich";

function MockCheckout() {
  const params = useSearchParams();
  const router = useRouter();
  const { reloadMe } = useAuth();
  const plan = params.get("plan") || "pro";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const t = useT();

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
          <FlaskConical className="h-3 w-3" aria-hidden /> {t("billing.mock.badge")}
        </p>
        <h1 className="text-xl font-semibold">{t("billing.mock.title")}</h1>
        <p className="mt-2 text-sm text-fg-muted">
          {rich(t("billing.mock.body"), { code: (c) => <code>{c}</code> })}
        </p>
        <div className="mt-5 rounded-lg bg-surface-2 p-4 text-sm">
          <div className="flex justify-between">
            <span>{t("common.plan")}</span>
            <strong>{planName(t, plan)}</strong>
          </div>
        </div>
        {error && (
          <Alert tone="error" className="mt-4">
            {error}
          </Alert>
        )}
        <button className="btn-primary mt-5 w-full py-2.5" onClick={complete} disabled={busy}>
          <CreditCard className="h-4 w-4" aria-hidden />
          {busy ? t("common.processing") : t("billing.mock.submit")}
        </button>
        <button className="btn-ghost mt-2 w-full" onClick={() => router.push("/pricing")} disabled={busy}>
          {t("billing.mock.back")}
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
