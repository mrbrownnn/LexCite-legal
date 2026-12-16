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

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { status, signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [error, setError] = useState<string | null>(params.get("error") ? "Đăng nhập bằng Google chưa thành công, bạn thử lại nhé." : null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status === "authenticated") router.replace(next);
  }, [status, next, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, string> = { email: email.trim(), password };
      if (needTotp) body.totp_code = totp.trim();
      const auth = await api.post<AuthResponse>("/auth/login", body, { auth: false });
      signIn(auth);
      router.replace(next);
    } catch (err) {
      if (err instanceof ApiError && err.code === "totp_required") {
        setNeedTotp(true);
        setError(null);
      } else if (err instanceof ApiError && err.code === "rate_limited") {
        setError(`Bạn đã thử quá nhiều lần. Vui lòng đợi ${err.retryAfter ?? 60} giây rồi thử lại.`);
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Chào mừng bạn quay lại" subtitle="Đăng nhập để tiếp tục hỏi đáp pháp luật.">
      <GoogleButton next={next} />
      <Divider />
      <form onSubmit={submit} className="space-y-4" noValidate={false}>
        {error && <Alert tone="error">{error}</Alert>}
        {!needTotp ? (
          <>
            <div>
              <label htmlFor="email" className="label">
                Email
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
                  Mật khẩu
                </label>
                <Link href="/forgot-password" className="link mb-1 text-xs">
                  Quên mật khẩu?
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
              Tài khoản đã bật xác thực 2 bước. Nhập mã 6 số trong ứng dụng xác thực của bạn.
            </Alert>
            <label htmlFor="totp" className="label">
              Mã xác thực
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
              Quay lại
            </button>
          </div>
        )}
        <button type="submit" className="btn-primary w-full py-2.5" disabled={busy || (needTotp && totp.length !== 6)}>
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-muted">
        Chưa có tài khoản?{" "}
        <Link href={`/register${next !== "/chat" ? `?next=${encodeURIComponent(next)}` : ""}`} className="link font-medium">
          Đăng ký miễn phí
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
