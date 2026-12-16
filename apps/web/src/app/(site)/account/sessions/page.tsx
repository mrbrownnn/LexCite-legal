"use client";

import { useState } from "react";
import { Laptop, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { api, errorMessage } from "@/lib/api";
import type { SessionInfo } from "@/lib/types";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { formatDate } from "@/lib/format";

function describeUA(ua: string): string {
  if (!ua) return "Thiết bị không xác định";
  const browser = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "Trình duyệt";
  const os = /iPhone|iPad/.test(ua) ? "iOS" : /Android/.test(ua) ? "Android" : /Mac OS X/.test(ua) ? "macOS" : /Windows/.test(ua) ? "Windows" : /Linux/.test(ua) ? "Linux" : "";
  return os ? `${browser} trên ${os}` : browser;
}

export default function SessionsPage() {
  const router = useRouter();
  const { data, error, reload, setData } = useApiData<SessionInfo[]>("/sessions");
  const [msg, setMsg] = useState<string | null>(null);

  async function revoke(id: string) {
    setMsg(null);
    try {
      await api.del(`/sessions/${id}`);
      setData((d) => d?.filter((s) => s.id !== id) ?? d);
    } catch (e) {
      setMsg(errorMessage(e));
    }
  }

  async function revokeAll() {
    if (!window.confirm("Đăng xuất khỏi mọi thiết bị, kể cả thiết bị này?")) return;
    try {
      await api.del("/sessions");
      api.setAuth(null);
      router.push("/login");
    } catch (e) {
      setMsg(errorMessage(e));
    }
  }

  return (
    <>
      <PageTitle sub="Các thiết bị đang đăng nhập vào tài khoản của bạn.">Thiết bị đăng nhập</PageTitle>
      <Section title="Phiên đang hoạt động">
        {msg && <Alert tone="error" className="mb-3">{msg}</Alert>}
        {error && (
          <Alert tone="error">
            {error.message}{" "}
            <button className="link" onClick={reload}>
              Thử lại
            </button>
          </Alert>
        )}
        {!data && !error && <Spinner />}
        {data && (
          <ul className="divide-y divide-line">
            {data.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="flex items-start gap-3">
                  <Laptop className="mt-0.5 h-5 w-5 text-fg-muted" aria-hidden />
                  <div>
                    <p className="text-sm font-medium">
                      {describeUA(s.user_agent)}
                      {s.current && <span className="badge ml-2 bg-brand-soft text-brand">Thiết bị này</span>}
                    </p>
                    <p className="text-xs text-fg-muted">
                      IP {s.ip || "—"} · Đăng nhập {formatDate(s.created_at, true)} · Hoạt động {formatDate(s.last_used_at, true)}
                    </p>
                  </div>
                </div>
                {!s.current && (
                  <button className="btn-secondary px-3 py-1 text-xs" onClick={() => void revoke(s.id)}>
                    Thu hồi
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        <button className="btn-danger mt-4" onClick={() => void revokeAll()}>
          <LogOut className="h-4 w-4" aria-hidden /> Đăng xuất mọi thiết bị
        </button>
      </Section>
    </>
  );
}
