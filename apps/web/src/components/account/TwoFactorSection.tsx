"use client";

import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { ShieldCheck } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { Section } from "./AccountNav";
import { Alert } from "@/components/ui/Alert";
import { CopyButton } from "@/components/ui/CopyButton";

function CodeInput({ value, onChange, id }: { value: string; onChange: (v: string) => void; id: string }) {
  return (
    <input
      id={id}
      className="input w-40 text-center font-mono text-lg tracking-[0.4em]"
      inputMode="numeric"
      autoComplete="one-time-code"
      pattern="[0-9]{6}"
      maxLength={6}
      required
      value={value}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))}
    />
  );
}

export function TwoFactorSection() {
  const { user, reloadMe } = useAuth();
  const [setup, setSetup] = useState<{ secret: string; otpauth_url: string } | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [disabling, setDisabling] = useState(false);

  useEffect(() => {
    if (!setup) return;
    let cancelled = false;
    QRCode.toDataURL(setup.otpauth_url, { margin: 1, width: 200, errorCorrectionLevel: "M" })
      .then((url) => !cancelled && setQr(url))
      .catch(() => !cancelled && setQr(null));
    return () => {
      cancelled = true;
    };
  }, [setup]);

  if (!user) return null;

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
    } catch (e) {
      setMsg({ tone: "error", text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="Xác thực 2 bước (2FA)"
      description="Thêm một lớp bảo vệ bằng mã 6 số từ ứng dụng như Google Authenticator, Microsoft Authenticator hoặc 1Password. Bắt buộc với tài khoản quản trị."
    >
      {msg && (
        <Alert tone={msg.tone} className="mb-4">
          {msg.text}
        </Alert>
      )}
      {user.totp_enabled ? (
        <div className="space-y-3">
          <p className="flex items-center gap-2 text-sm">
            <ShieldCheck className="h-4 w-4 text-emerald-600" aria-hidden /> Xác thực 2 bước đang bật.
          </p>
          {!disabling ? (
            <button className="btn-secondary" onClick={() => setDisabling(true)}>
              Tắt xác thực 2 bước
            </button>
          ) : (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  await api.post("/auth/2fa/disable", { code });
                  setCode("");
                  setDisabling(false);
                  await reloadMe();
                  setMsg({ tone: "success", text: "Đã tắt xác thực 2 bước." });
                });
              }}
            >
              <div>
                <label htmlFor="totp-off" className="label">
                  Nhập mã hiện tại để xác nhận
                </label>
                <CodeInput id="totp-off" value={code} onChange={setCode} />
              </div>
              <button className="btn-danger" disabled={busy || code.length !== 6}>
                Tắt 2FA
              </button>
              <button type="button" className="btn-ghost" onClick={() => setDisabling(false)}>
                Hủy
              </button>
            </form>
          )}
        </div>
      ) : !setup ? (
        <button
          className="btn-primary"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              setSetup(await api.post<{ secret: string; otpauth_url: string }>("/auth/2fa/setup"));
            })
          }
        >
          Thiết lập xác thực 2 bước
        </button>
      ) : (
        <div className="grid gap-6 md:grid-cols-[auto_1fr]">
          <div className="flex h-[200px] w-[200px] items-center justify-center rounded-lg bg-white p-1">
            {qr ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={qr} width={200} height={200} alt="Mã QR để thêm tài khoản vào ứng dụng xác thực" />
            ) : (
              <span className="text-xs text-neutral-500">Đang tạo mã QR…</span>
            )}
          </div>
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              void run(async () => {
                await api.post("/auth/2fa/enable", { code });
                setSetup(null);
                setCode("");
                await reloadMe();
                setMsg({ tone: "success", text: "Đã bật xác thực 2 bước. Lần đăng nhập tới bạn sẽ cần nhập mã." });
              });
            }}
          >
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              <li>Mở ứng dụng xác thực và quét mã QR.</li>
              <li>
                Không quét được? Nhập khóa thủ công:{" "}
                <code className="break-all rounded bg-surface-3 px-1 font-mono text-xs">{setup.secret}</code>
                <CopyButton text={setup.secret} label="Sao chép khóa" className="btn-icon ml-1 inline-flex align-middle" />
              </li>
              <li>Nhập mã 6 số đang hiển thị để hoàn tất.</li>
            </ol>
            <div>
              <label htmlFor="totp-on" className="label">
                Mã xác thực
              </label>
              <CodeInput id="totp-on" value={code} onChange={setCode} />
            </div>
            <div className="flex gap-2">
              <button className="btn-primary" disabled={busy || code.length !== 6}>
                Bật 2FA
              </button>
              <button type="button" className="btn-ghost" onClick={() => setSetup(null)}>
                Hủy
              </button>
            </div>
          </form>
        </div>
      )}
    </Section>
  );
}
