"use client";

import { useState } from "react";
import { CheckCircle2, MailWarning } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { User } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { TwoFactorSection } from "@/components/account/TwoFactorSection";
import { Alert } from "@/components/ui/Alert";

function ProfileSection() {
  const { user, reloadMe } = useAuth();
  const [name, setName] = useState(user?.name ?? "");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Section title="Hồ sơ">
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setMsg(null);
          try {
            await api.patch<User>("/me", { name: name.trim() });
            await reloadMe();
            setMsg({ tone: "success", text: "Đã lưu tên của bạn." });
          } catch (err) {
            setMsg({ tone: "error", text: errorMessage(err) });
          } finally {
            setBusy(false);
          }
        }}
      >
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="name" className="label">
              Tên hiển thị
            </label>
            <input id="name" className="input" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div>
            <label htmlFor="email" className="label">
              Email
            </label>
            <input id="email" className="input bg-surface-2" value={user?.email ?? ""} readOnly aria-readonly />
          </div>
        </div>
        <button className="btn-primary" disabled={busy || !name.trim()}>
          {busy ? "Đang lưu…" : "Lưu thay đổi"}
        </button>
      </form>
    </Section>
  );
}

function EmailSection() {
  const { user } = useAuth();
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!user) return null;
  return (
    <Section title="Xác minh email">
      {user.email_verified ? (
        <p className="flex items-center gap-2 text-sm">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden /> Email {user.email} đã được xác minh.
        </p>
      ) : (
        <div className="space-y-3">
          <p className="flex items-center gap-2 text-sm">
            <MailWarning className="h-4 w-4 text-amber-600" aria-hidden /> Email chưa được xác minh. Một số tính năng có thể bị hạn
            chế.
          </p>
          {sent && <Alert tone="success">Đã gửi lại email xác minh. Bạn kiểm tra hộp thư (cả mục spam) nhé.</Alert>}
          {error && <Alert tone="error">{error}</Alert>}
          <button
            className="btn-secondary"
            disabled={sent}
            onClick={async () => {
              setError(null);
              try {
                await api.post("/auth/resend-verification");
                setSent(true);
              } catch (e) {
                setError(errorMessage(e));
              }
            }}
          >
            Gửi lại email xác minh
          </button>
        </div>
      )}
    </Section>
  );
}

function PasswordSection() {
  const [cur, setCur] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Section title="Đổi mật khẩu" description="Sau khi đổi, các thiết bị khác sẽ bị đăng xuất.">
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (pw.length < 8) return setMsg({ tone: "error", text: "Mật khẩu mới cần tối thiểu 8 ký tự." });
          if (pw !== pw2) return setMsg({ tone: "error", text: "Hai mật khẩu mới chưa khớp." });
          setBusy(true);
          setMsg(null);
          try {
            await api.post("/me/change-password", { current_password: cur, new_password: pw });
            setCur("");
            setPw("");
            setPw2("");
            setMsg({ tone: "success", text: "Đã đổi mật khẩu." });
          } catch (err) {
            setMsg({ tone: "error", text: errorMessage(err) });
          } finally {
            setBusy(false);
          }
        }}
      >
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="cur" className="label">
              Mật khẩu hiện tại
            </label>
            <input id="cur" type="password" className="input" autoComplete="current-password" required value={cur} onChange={(e) => setCur(e.target.value)} />
          </div>
          <div>
            <label htmlFor="new" className="label">
              Mật khẩu mới
            </label>
            <input id="new" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} />
          </div>
          <div>
            <label htmlFor="new2" className="label">
              Nhập lại
            </label>
            <input id="new2" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw2} onChange={(e) => setPw2(e.target.value)} />
          </div>
        </div>
        <p className="text-xs text-fg-muted">Nếu bạn đăng ký bằng Google và chưa có mật khẩu, hãy dùng “Quên mật khẩu” để tạo.</p>
        <button className="btn-primary" disabled={busy}>
          {busy ? "Đang lưu…" : "Đổi mật khẩu"}
        </button>
      </form>
    </Section>
  );
}

export default function AccountPage() {
  return (
    <>
      <PageTitle>Hồ sơ & bảo mật</PageTitle>
      <ProfileSection />
      <EmailSection />
      <PasswordSection />
      <TwoFactorSection />
    </>
  );
}
