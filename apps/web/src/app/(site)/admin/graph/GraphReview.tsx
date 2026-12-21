"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, Check, X } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { PlainKey } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { useAuth } from "@/components/auth/AuthProvider";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";

type ReviewStatus = "pending" | "approved" | "rejected";

type GraphEdge = {
  src: string;
  dst: string;
  type: string;
  src_citation: string;
  dst_citation: string;
  evidence?: string;
  confidence?: number;
  verified?: boolean;
  note?: string | null;
  reviewed_at?: string;
  reviewed_by?: string | null;
};

type GraphEdgeList = { total: number; items: GraphEdge[] };

const STATUSES: Record<ReviewStatus, PlainKey> = {
  pending: "adminGraph.pending",
  approved: "adminGraph.approved",
  rejected: "adminGraph.rejected",
};

function Node({ id, citation }: { id: string; citation: string }) {
  return (
    <div className="min-w-0">
      <div className="truncate">{citation || id}</div>
      {citation && <div className="truncate font-mono text-xs text-fg-muted">{id}</div>}
    </div>
  );
}

export function GraphReview() {
  const { t, fmt } = useI18n();
  const { user } = useAuth();
  const [status, setStatus] = useState<ReviewStatus>("pending");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const { data, error, reload } = useApiData<GraphEdgeList>(user?.is_admin ? "/admin/graph-edges" : null, {
    status,
    q: query || undefined,
  });
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  async function review(e: GraphEdge, verified: boolean) {
    const key = `${e.src}|${e.dst}|${e.type}`;
    setBusy(key);
    setMsg(null);
    try {
      await api.post("/admin/graph-edges/review", { src: e.src, dst: e.dst, type: e.type, verified });
      setMsg({ tone: "success", text: t(verified ? "adminGraph.approvedMsg" : "adminGraph.rejectedMsg") });
      reload();
    } catch (err) {
      setMsg({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  }

  if (!user?.is_admin) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Alert tone="error">{t("admin.noAccess")}</Alert>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex items-center gap-2">
        <Link href="/admin" className="btn-icon" aria-label={t("adminI18n.back")}>
          <ArrowLeft className="h-4 w-4" aria-hidden />
        </Link>
        <h1 className="text-2xl font-semibold">{t("adminGraph.title")}</h1>
      </div>
      <p className="text-sm text-fg-muted">{t("adminGraph.intro")}</p>
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(q.trim());
        }}
      >
        <select
          className="input w-auto"
          value={status}
          onChange={(e) => setStatus(e.target.value as ReviewStatus)}
          aria-label={t("billing.statusLabel")}
        >
          {(Object.keys(STATUSES) as ReviewStatus[]).map((s) => (
            <option key={s} value={s}>
              {t(STATUSES[s])}
            </option>
          ))}
        </select>
        <input
          className="input w-64"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={t("adminGraph.search")}
          aria-label={t("adminGraph.search")}
        />
        <button className="btn-secondary" type="submit">
          {t("adminPay.filter")}
        </button>
      </form>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      {error && <Alert tone="error">{error.message}</Alert>}
      {!data && !error && <Spinner />}
      {data && (
        <div className="card overflow-x-auto">
          <p className="px-3 pt-3 text-xs text-fg-muted">{t("adminGraph.total", { n: data.total })}</p>
          <table className="w-full min-w-[900px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-fg-muted">
                <th scope="col" className="px-3 py-2 font-medium">{t("adminGraph.source")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("adminGraph.relation")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("adminGraph.target")}</th>
                <th scope="col" className="px-3 py-2 font-medium">{t("adminGraph.evidence")}</th>
                <th scope="col" className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {data.items.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-6 text-center text-fg-muted">
                    {t("adminGraph.empty")}
                  </td>
                </tr>
              )}
              {data.items.map((e) => {
                const key = `${e.src}|${e.dst}|${e.type}`;
                return (
                  <tr key={key} className="border-b border-line align-top">
                    <td className="max-w-[16rem] px-3 py-2">
                      <Node id={e.src} citation={e.src_citation} />
                    </td>
                    <td className="px-3 py-2">
                      <code className="text-xs">{e.type}</code>
                      {e.confidence !== undefined && (
                        <div className="text-xs text-fg-muted">{t("adminGraph.confidence", { value: e.confidence.toFixed(2) })}</div>
                      )}
                    </td>
                    <td className="max-w-[16rem] px-3 py-2">
                      <Node id={e.dst} citation={e.dst_citation} />
                    </td>
                    <td className="max-w-[22rem] px-3 py-2 text-xs">
                      {e.evidence && <div className="line-clamp-3">{e.evidence}</div>}
                      {e.reviewed_at && (
                        <div className="text-fg-muted">
                          {fmt.date(e.reviewed_at, true)}
                          {e.reviewed_by ? ` · ${e.reviewed_by}` : ""}
                        </div>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 text-right">
                      {status === "pending" && (
                        <div className="flex justify-end gap-1">
                          <button
                            className="btn-secondary px-2 py-1 text-xs"
                            disabled={busy === key}
                            onClick={() => void review(e, true)}
                          >
                            <Check className="h-3.5 w-3.5" aria-hidden /> {t("adminGraph.approve")}
                          </button>
                          <button
                            className="btn-ghost px-2 py-1 text-xs"
                            disabled={busy === key}
                            onClick={() => void review(e, false)}
                          >
                            <X className="h-3.5 w-3.5" aria-hidden /> {t("adminGraph.reject")}
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
