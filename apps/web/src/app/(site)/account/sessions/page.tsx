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
import type { Translator } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";

function describeUA(t: Translator, ua: string): string {
  if (!ua) return t("sessions.unknownDevice");
  const browser = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : t("sessions.browser");
  const os = /iPhone|iPad/.test(ua) ? "iOS" : /Android/.test(ua) ? "Android" : /Mac OS X/.test(ua) ? "macOS" : /Windows/.test(ua) ? "Windows" : /Linux/.test(ua) ? "Linux" : "";
  return os ? t("sessions.browserOn", { browser, os }) : browser;
}

export default function SessionsPage() {
  const router = useRouter();
  const { data, error, reload, setData } = useApiData<SessionInfo[]>("/sessions");
  const [msg, setMsg] = useState<string | null>(null);
  const { t, fmt } = useI18n();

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
    if (!window.confirm(t("sessions.confirmAll"))) return;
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
      <PageTitle sub={t("sessions.sub")}>{t("account.nav.sessions")}</PageTitle>
      <Section title={t("sessions.active")}>
        {msg && <Alert tone="error" className="mb-3">{msg}</Alert>}
        {error && (
          <Alert tone="error">
            {error.message}{" "}
            <button className="link" onClick={reload}>
              {t("common.retry")}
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
                      {describeUA(t, s.user_agent)}
                      {s.current && <span className="badge ml-2 bg-brand-soft text-brand">{t("sessions.thisDevice")}</span>}
                    </p>
                    <p className="text-xs text-fg-muted">
                      {t("sessions.meta", { ip: s.ip || "—", created: fmt.date(s.created_at, true), active: fmt.date(s.last_used_at, true) })}
                    </p>
                  </div>
                </div>
                {!s.current && (
                  <button className="btn-secondary px-3 py-1 text-xs" onClick={() => void revoke(s.id)}>
                    {t("sessions.revoke")}
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        <button className="btn-danger mt-4" onClick={() => void revokeAll()}>
          <LogOut className="h-4 w-4" aria-hidden /> {t("sessions.revokeAll")}
        </button>
      </Section>
    </>
  );
}
