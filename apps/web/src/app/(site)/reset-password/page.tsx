"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import { AuthCard } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";

function ResetForm() {
  const token = useSearchParams().get("token") || "";
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!token) {
    return (
      <AuthCard title="Đặt lại mật khẩu">
        <Alert tone="error">Liên kết không hợp lệ hoặc thiếu mã. Bạn yêu cầu liên kết mới nhé.</Alert>
        <Link href="/forgot-password" className="btn-primary mt-4 w-full">
          Gửi lại liên kết
        </Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Đặt lại mật khẩu" subtitle="Sau khi đổi, mọi thiết bị đang đăng nhập sẽ bị đăng xuất.">
      {done ? (
        <>
          <Alert tone="success">Đã đặt lại mật khẩu. Bạn đăng nhập bằng mật khẩu mới nhé.</Alert>
          <Link href="/login" className="btn-primary mt-4 w-full">
            Đăng nhập
          </Link>
        </>
      ) : (
        <form
          className="space-y-4"
          onSubmit={async (e) => {
            e.preventDefault();
            if (pw.length < 8) return setError("Mật khẩu cần tối thiểu 8 ký tự.");
            if (pw !== pw2) return setError("Hai mật khẩu chưa khớp.");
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
              Mật khẩu mới
            </label>
            <input id="pw" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} />
          </div>
          <div>
            <label htmlFor="pw2" className="label">
              Nhập lại mật khẩu mới
            </label>
            <input id="pw2" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw2} onChange={(e) => setPw2(e.target.value)} />
          </div>
          <button className="btn-primary w-full py-2.5" disabled={busy}>
            {busy ? "Đang lưu…" : "Đặt lại mật khẩu"}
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
