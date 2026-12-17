"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import { AuthCard } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { useT } from "@/lib/i18n/I18nProvider";

function ResetForm() {
  const token = useSearchParams().get("token") || "";
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const t = useT();

  if (!token) {
    return (
      <AuthCard title={t("reset.title")}>
        <Alert tone="error">{t("reset.invalid")}</Alert>
        <Link href="/forgot-password" className="btn-primary mt-4 w-full">
          {t("reset.resend")}
        </Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={t("reset.title")} subtitle={t("reset.subtitle")}>
      {done ? (
        <>
          <Alert tone="success">{t("reset.done")}</Alert>
          <Link href="/login" className="btn-primary mt-4 w-full">
            {t("nav.login")}
          </Link>
        </>
      ) : (
        <form
          className="space-y-4"
          onSubmit={async (e) => {
            e.preventDefault();
            if (pw.length < 8) return setError(t("password.min8"));
            if (pw !== pw2) return setError(t("password.mismatch"));
            setBusy(true);
            setError(null);
            try {
              await api.post("/auth/reset-password", { token, new_password: pw }, { auth: false });
              setDone(true);
            } catch (err) {
              setError(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          {error && <Alert tone="error">{error}</Alert>}
          <div>
            <label htmlFor="pw" className="label">
              {t("password.new")}
            </label>
            <input id="pw" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} />
          </div>
          <div>
            <label htmlFor="pw2" className="label">
              {t("password.newRepeat")}
            </label>
            <input id="pw2" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw2} onChange={(e) => setPw2(e.target.value)} />
          </div>
          <button className="btn-primary w-full py-2.5" disabled={busy}>
            {busy ? t("common.saving") : t("reset.title")}
          </button>
        </form>
      )}
    </AuthCard>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetForm />
    </Suspense>
  );
}
