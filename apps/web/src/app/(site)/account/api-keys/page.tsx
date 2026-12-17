"use client";

import Link from "next/link";
import { useState } from "react";
import { KeyRound, Trash2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { ApiKey } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { CopyButton } from "@/components/ui/CopyButton";
import { useI18n } from "@/lib/i18n/I18nProvider";

export default function ApiKeysPage() {
  const { me } = useAuth();
  const allowed = !!me?.entitlements.api_keys;
  const { data, error, setData } = useApiData<ApiKey[]>(allowed ? "/api-keys" : null);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<{ key: string; name: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { t, fmt } = useI18n();

  if (!me) return <Spinner />;
  if (!allowed) {
    return (
      <>
        <PageTitle>{t("plan.row.apiKeys")}</PageTitle>
        <Alert tone="info">
          {t("apiKeys.planNotice")}{" "}
          <Link href="/pricing" className="link font-medium">
            {t("apiKeys.seeBusiness")}
          </Link>
        </Alert>
      </>
    );
  }

  return (
    <>
      <PageTitle sub={t("apiKeys.sub")}>{t("plan.row.apiKeys")}</PageTitle>
      {msg && <Alert tone="error">{msg}</Alert>}
      <Section title={t("apiKeys.create")}>
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setMsg(null);
            try {
              const r = await api.post<{ id: string; key: string; prefix: string }>("/api-keys", { name: name.trim() });
              setCreated({ key: r.key, name: name.trim() });
              setData((d) => [
                { id: r.id, name: name.trim(), prefix: r.prefix, scopes: [], created_at: new Date().toISOString(), last_used_at: null },
                ...(d ?? []),
              ]);
              setName("");
            } catch (err) {
              setMsg(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <div className="min-w-56 flex-1">
            <label htmlFor="key-name" className="label">
              {t("apiKeys.name")}
            </label>
            <input id="key-name" required maxLength={100} className="input" placeholder={t("apiKeys.namePlaceholder")} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <button className="btn-primary" disabled={busy}>
            <KeyRound className="h-4 w-4" aria-hidden /> {t("apiKeys.createButton")}
          </button>
        </form>
        {created && (
          <Alert tone="warning" className="mt-4">
            <p className="font-medium">{t("apiKeys.showOnce", { name: created.name })}</p>
            <div className="mt-2 flex items-center gap-1">
              <code className="break-all rounded bg-surface px-2 py-1 font-mono text-xs text-fg">{created.key}</code>
              <CopyButton text={created.key} label={t("apiKeys.copy")} />
            </div>
            <button className="link mt-2 text-xs" onClick={() => setCreated(null)}>
              {t("apiKeys.hide")}
            </button>
          </Alert>
        )}
      </Section>
      <Section title={t("apiKeys.existing")}>
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data?.length === 0 && <p className="text-sm text-fg-muted">{t("apiKeys.empty")}</p>}
        {data && data.length > 0 && (
          <ul className="divide-y divide-line">
            {data.map((k) => (
              <li key={k.id} className="flex items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-medium">{k.name}</p>
                  <p className="text-xs text-fg-muted">
                    <code>{k.prefix}…</code> ·{" "}
                    {t("apiKeys.meta", {
                      created: fmt.date(k.created_at),
                      used: k.last_used_at ? fmt.date(k.last_used_at, true) : t("apiKeys.neverUsed"),
                    })}
                  </p>
                </div>
                <button
                  className="btn-secondary px-3 py-1 text-xs"
                  onClick={async () => {
                    if (!window.confirm(t("apiKeys.confirmRevoke", { name: k.name }))) return;
                    try {
                      await api.del(`/api-keys/${k.id}`);
                      setData((d) => d?.filter((x) => x.id !== k.id) ?? d);
                    } catch (err) {
                      setMsg(errorMessage(err));
                    }
                  }}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden /> {t("sessions.revoke")}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
