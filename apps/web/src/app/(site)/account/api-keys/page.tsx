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
import { formatDate } from "@/lib/format";

export default function ApiKeysPage() {
  const { me } = useAuth();
  const allowed = !!me?.entitlements.api_keys;
  const { data, error, setData } = useApiData<ApiKey[]>(allowed ? "/api-keys" : null);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<{ key: string; name: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!me) return <Spinner />;
  if (!allowed) {
    return (
      <>
        <PageTitle>Khóa API</PageTitle>
        <Alert tone="info">
          Tích hợp hỏi đáp vào hệ thống của bạn qua API có trong gói Business.{" "}
          <Link href="/pricing" className="link font-medium">
            Xem gói Business
          </Link>
        </Alert>
      </>
    );
  }

  return (
    <>
      <PageTitle sub="Dùng với POST /api/v1/ask, header Authorization: Bearer lq_live_…">Khóa API</PageTitle>
      {msg && <Alert tone="error">{msg}</Alert>}
      <Section title="Tạo khóa mới">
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
              Tên gợi nhớ
            </label>
            <input id="key-name" required maxLength={100} className="input" placeholder="Ví dụ: Hệ thống CRM" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <button className="btn-primary" disabled={busy}>
            <KeyRound className="h-4 w-4" aria-hidden /> Tạo khóa
          </button>
        </form>
        {created && (
          <Alert tone="warning" className="mt-4">
            <p className="font-medium">Khóa “{created.name}” chỉ hiện một lần. Hãy sao chép và lưu ở nơi an toàn.</p>
            <div className="mt-2 flex items-center gap-1">
              <code className="break-all rounded bg-surface px-2 py-1 font-mono text-xs text-fg">{created.key}</code>
              <CopyButton text={created.key} label="Sao chép khóa API" />
            </div>
            <button className="link mt-2 text-xs" onClick={() => setCreated(null)}>
              Mình đã lưu, ẩn khóa
            </button>
          </Alert>
        )}
      </Section>
      <Section title="Khóa hiện có">
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data?.length === 0 && <p className="text-sm text-fg-muted">Chưa có khóa nào.</p>}
        {data && data.length > 0 && (
          <ul className="divide-y divide-line">
            {data.map((k) => (
              <li key={k.id} className="flex items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-medium">{k.name}</p>
                  <p className="text-xs text-fg-muted">
                    <code>{k.prefix}…</code> · tạo {formatDate(k.created_at)} · dùng lần cuối{" "}
                    {k.last_used_at ? formatDate(k.last_used_at, true) : "chưa dùng"}
                  </p>
                </div>
                <button
                  className="btn-secondary px-3 py-1 text-xs"
                  onClick={async () => {
                    if (!window.confirm(`Thu hồi khóa “${k.name}”? Các hệ thống đang dùng khóa này sẽ ngừng hoạt động.`)) return;
                    try {
                      await api.del(`/api-keys/${k.id}`);
                      setData((d) => d?.filter((x) => x.id !== k.id) ?? d);
                    } catch (err) {
                      setMsg(errorMessage(err));
                    }
                  }}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden /> Thu hồi
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
