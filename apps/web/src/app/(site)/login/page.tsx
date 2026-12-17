"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { AuthResponse } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { AuthCard, Divider, GoogleButton } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { safeNext } from "@/lib/nav";
import { clearGuest, guestClaimField, guestNext } from "@/lib/guest";
import { useT } from "@/lib/i18n/I18nProvider";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { status, signIn } = useAuth();
  const t = useT();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [error, setError] = useState<string | null>(params.get("error") ? t("auth.callback.failed") : null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status === "authenticated") router.replace(next);
  }, [status, next, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, string> = { email: email.trim(), password, ...guestClaimField() };
      if (needTotp) body.totp_code = totp.trim();
      const dest = guestNext(next);
      const auth = await api.post<AuthResponse>("/auth/login", body, { auth: false });
      clearGuest();
      signIn(auth);
      router.replace(dest);
    } catch (err) {
      if (err instanceof ApiError && err.code === "totp_required") {
        setNeedTotp(true);
        setError(null);
      } else if (err instanceof ApiError && err.code === "rate_limited") {
        setError(t("login.tooMany", { seconds: err.retryAfter ?? 60 }));
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title={t("login.title")} subtitle={t("login.subtitle")}>
      <GoogleButton next={next} />
      <Divider />
      <form onSubmit={submit} className="space-y-4" noValidate={false}>
        {error && <Alert tone="error">{error}</Alert>}
        {!needTotp ? (
          <>
            <div>
              <label htmlFor="email" className="label">
                {t("auth.email")}
              </label>
              <input
                id="email"
                type="email"
                className="input"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label htmlFor="password" className="label">
                  {t("auth.password")}
                </label>
                <Link href="/forgot-password" className="link mb-1 text-xs">
                  {t("login.forgot")}
                </Link>
              </div>
              <input
                id="password"
                type="password"
                className="input"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
          </>
        ) : (
          <div>
            <Alert tone="info" className="mb-3">
              {t("login.totpInfo")}
            </Alert>
            <label htmlFor="totp" className="label">
              {t("login.totpLabel")}
            </label>
            <input
              id="totp"
              className="input text-center font-mono text-lg tracking-[0.5em]"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength={6}
              required
              autoFocus
              value={totp}
              onChange={(e) => setTotp(e.target.value.replace(/\D/g, "").slice(0, 6))}
            />
            <button type="button" className="link mt-2 text-xs" onClick={() => setNeedTotp(false)}>
              {t("common.back")}
            </button>
          </div>
        )}
        <button type="submit" className="btn-primary w-full py-2.5" disabled={busy || (needTotp && totp.length !== 6)}>
          {busy ? t("login.submitting") : t("nav.login")}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-muted">
        {t("login.noAccount")}{" "}
        <Link href={`/register${next !== "/chat" ? `?next=${encodeURIComponent(next)}` : ""}`} className="link font-medium">
          {t("login.registerFree")}
        </Link>
        {" · "}
        <Link href="/try" className="link font-medium">
          {t("guest.tryCta")}
        </Link>
      </p>
    </AuthCard>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
