"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import { AuthCard } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/components/auth/AuthProvider";
import { useT } from "@/lib/i18n/I18nProvider";
import { rich } from "@/lib/i18n/rich";

// Tránh gửi trùng khi React StrictMode chạy effect hai lần (mã chỉ dùng được một lần)
const attempts = new Map<string, Promise<void>>();

function Verify() {
  const token = useSearchParams().get("token") || "";
  const { status: authStatus, reloadMe } = useAuth();
  const t = useT();
  const [state, setState] = useState<"loading" | "ok" | "error">(token ? "loading" : "error");
  const [error, setError] = useState<string>(token ? "" : t("verify.invalid"));

  useEffect(() => {
    if (!token) return;
    let p = attempts.get(token);
    if (!p) {
      p = api.post<void>("/auth/verify-email", { token }, { auth: false });
      attempts.set(token, p);
    }
    let cancelled = false;
    p.then(
      () => {
        if (cancelled) return;
        setState("ok");
        void reloadMe();
      },
      (e) => {
        if (cancelled) return;
        setState("error");
        setError(errorMessage(e));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [token, reloadMe]);

  return (
    <AuthCard title={t("verify.title")}>
      {state === "loading" && <Spinner label={t("verify.loading")} />}
      {state === "ok" && (
        <>
          <Alert tone="success">{t("verify.ok")}</Alert>
          <Link href={authStatus === "authenticated" ? "/chat" : "/login"} className="btn-primary mt-4 w-full">
            {authStatus === "authenticated" ? t("verify.startChat") : t("nav.login")}
          </Link>
        </>
      )}
      {state === "error" && (
        <>
          <Alert tone="error">{error || t("verify.expired")}</Alert>
          <p className="mt-3 text-sm text-fg-muted">
            {rich(t("verify.resendHint"), {
              link: (c) => (
                <Link href="/account" className="link">
                  {c}
                </Link>
              ),
            })}
          </p>
        </>
      )}
    </AuthCard>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}
