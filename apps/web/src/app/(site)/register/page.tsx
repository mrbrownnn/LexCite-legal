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
import { clearGuest, guestClaimField, guestNext } from "@/lib/guest";
import { track } from "@/lib/analytics";

type Challenge = { challenge: string; min_seconds: number; at: number };

/** Thử thách chống bot (ký bởi máy chủ, dùng một lần): lấy khi mở form, gửi kèm khi đăng ký. */
async function fetchChallenge(): Promise<Challenge | null> {
  try {
    const c = await api.get<{ challenge: string; min_seconds: number }>("/auth/challenge", { auth: false });
    return { ...c, at: Date.now() };
  } catch {
    return null;
  }
}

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
  const [website, setWebsite] = useState(""); // trường bẫy: người dùng thật không thấy
  const [challenge, setChallenge] = useState<Challenge | null>(null);

  useEffect(() => {
    if (status === "authenticated" && !busy) router.replace(next);
  }, [status, next, router, busy]);

  useEffect(() => {
    let alive = true;
    void fetchChallenge().then((c) => {
      if (alive) setChallenge(c);
    });
    return () => {
      alive = false;
    };
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 8) {
      setError(t("password.min8"));
      return;
    }
    setBusy(true);
    setError(null);
    track("signup_start", { from_guest: !!guestClaimField().guest_token });
    try {
      const ch = challenge ?? (await fetchChallenge());
      if (ch) {
        const wait = ch.min_seconds * 1000 - (Date.now() - ch.at);
        if (wait > 0) await new Promise((r) => setTimeout(r, wait));
      }
      const dest = guestNext(next);
      const auth = await api.post<AuthResponse>(
        "/auth/register",
        {
          name: name.trim(),
          email: email.trim(),
          password,
          locale,
          website,
          challenge: ch?.challenge,
          ...guestClaimField(),
        },
        { auth: false },
      );
      clearGuest();
      signIn(auth);
      router.replace(dest);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
      setChallenge(await fetchChallenge()); // thử thách chỉ dùng một lần
    }
  }

  return (
    <AuthCard title={t("register.title")} subtitle={t("register.subtitle")}>
      <GoogleButton next={next} />
      <Divider />
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert tone="error">{error}</Alert>}
        <div aria-hidden="true" className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
          <label htmlFor="website">Website</label>
          <input id="website" name="website" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
        </div>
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
