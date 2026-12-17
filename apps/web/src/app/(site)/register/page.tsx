"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import type { AuthResponse } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { AuthCard, Divider, GoogleButton } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { safeNext } from "@/lib/nav";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { rich } from "@/lib/i18n/rich";

function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { status, signIn } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { t, locale } = useI18n();

  useEffect(() => {
    if (status === "authenticated" && !busy) router.replace(next);
  }, [status, next, router, busy]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 8) {
      setError(t("password.min8"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const auth = await api.post<AuthResponse>(
        "/auth/register",
        { name: name.trim(), email: email.trim(), password, locale },
        { auth: false },
      );
      signIn(auth);
      router.replace(next);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <AuthCard title={t("register.title")} subtitle={t("register.subtitle")}>
      <GoogleButton next={next} />
      <Divider />
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert tone="error">{error}</Alert>}
        <div>
          <label htmlFor="name" className="label">
            {t("register.name")}
          </label>
          <input id="name" className="input" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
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
          <label htmlFor="password" className="label">
            {t("auth.password")}
          </label>
          <input
            id="password"
            type="password"
            className="input"
            autoComplete="new-password"
            minLength={8}
            required
            aria-describedby="pw-hint"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <p id="pw-hint" className="mt-1 text-xs text-fg-muted">
            {t("register.pwHint")}
          </p>
        </div>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1 accent-[var(--brand)]" checked={agree} onChange={(e) => setAgree(e.target.checked)} required />
          <span>
            {rich(t("register.agree"), {
              terms: (c) => (
                <Link href="/terms" className="link" target="_blank">
                  {c}
                </Link>
              ),
              privacy: (c) => (
                <Link href="/privacy" className="link" target="_blank">
                  {c}
                </Link>
              ),
            })}
          </span>
        </label>
        <button type="submit" className="btn-primary w-full py-2.5" disabled={busy || !agree}>
          {busy ? t("register.submitting") : t("register.submit")}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-muted">
        {t("register.haveAccount")}{" "}
        <Link href="/login" className="link font-medium">
          {t("nav.login")}
        </Link>
      </p>
    </AuthCard>
  );
}

export default function RegisterPage() {
  return (
    <Suspense>
      <RegisterForm />
    </Suspense>
  );
}
