"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import { AuthCard } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { useAuth } from "@/components/auth/AuthProvider";

// Tránh gửi trùng khi React StrictMode chạy effect hai lần (mã chỉ dùng được một lần)
const attempts = new Map<string, Promise<void>>();

function Verify() {
  const token = useSearchParams().get("token") || "";
  const { status: authStatus, reloadMe } = useAuth();
  const [state, setState] = useState<"loading" | "ok" | "error">(token ? "loading" : "error");
  const [error, setError] = useState<string>(token ? "" : "Liên kết xác minh không hợp lệ.");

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
    <AuthCard title="Xác minh email">
      {state === "loading" && <Spinner label="Đang xác minh…" />}
      {state === "ok" && (
        <>
          <Alert tone="success">Email của bạn đã được xác minh. Cảm ơn bạn!</Alert>
          <Link href={authStatus === "authenticated" ? "/chat" : "/login"} className="btn-primary mt-4 w-full">
            {authStatus === "authenticated" ? "Bắt đầu hỏi đáp" : "Đăng nhập"}
          </Link>
        </>
      )}
      {state === "error" && (
        <>
          <Alert tone="error">{error || "Liên kết đã hết hạn hoặc đã được dùng."}</Alert>
          <p className="mt-3 text-sm text-fg-muted">
            Bạn có thể gửi lại email xác minh trong trang{" "}
            <Link href="/account" className="link">
              Tài khoản
            </Link>
            .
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
