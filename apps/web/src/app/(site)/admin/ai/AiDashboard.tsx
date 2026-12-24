"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { ApiError } from "@/lib/api";
import type { AiOverview, AiTraceBrief, AiTraceDetail } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { useApiData } from "@/components/account/useApiData";
import { BarChart } from "@/components/admin/BarChart";
import { DemoBadge } from "@/components/admin/DemoBadge";
import { fillDays } from "@/lib/chartDays";
import { Alert } from "@/components/ui/Alert";
import { Modal } from "@/components/ui/Modal";
import { Spinner } from "@/components/ui/Spinner";
import { useI18n } from "@/lib/i18n/I18nProvider";

const PERIODS = [1, 7, 30] as const;

function pct(v: number | null | undefined): string {
  return v == null ? "—" : `${(v * 100).toFixed(1)}%`;
}

function ms(v: number | null | undefined): string {
  if (v == null) return "—";
  return v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${Math.round(v)} ms`;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="card p-4">
      <p className="text-xs text-fg-muted">{label}</p>
      <p className="mt-1 text-xl font-semibold">{value}</p>
    </div>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card p-5">
      <h2 className="mb-4 font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** Thanh ngang tỉ lệ (0..1) dùng trong bảng. */
function Bar({ ratio }: { ratio: number }) {
  return (
    <div className="h-2 w-full rounded bg-line" aria-hidden>
      <div className="h-2 rounded bg-brand" style={{ width: `${Math.max(0, Math.min(1, ratio)) * 100}%` }} />
    </div>
  );
}

function TraceTable({ rows, onOpen }: { rows: AiTraceBrief[]; onOpen: (id: string) => void }) {
  const { t, fmt } = useI18n();
  if (rows.length === 0) return <p className="text-sm text-fg-muted">{t("adminAi.noTraces")}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-fg-muted">
          <tr>
            <th className="py-1 pr-3">{t("adminAi.time")}</th>
            <th className="py-1 pr-3">{t("adminAi.status")}</th>
            <th className="py-1 pr-3">{t("adminAi.topScore")}</th>
            <th className="py-1 pr-3">{t("adminAi.latency")}</th>
            <th className="py-1 pr-3">{t("adminAi.model")}</th>
            <th className="py-1 pr-3">{t("adminAi.feedback")}</th>
            <th className="py-1" />
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="py-1.5 pr-3 whitespace-nowrap">{fmt.date(r.created_at, true)}</td>
              <td className="py-1.5 pr-3"><code>{r.status}</code></td>
              <td className="py-1.5 pr-3">{r.top_score == null ? "—" : r.top_score.toFixed(3)}</td>
              <td className="py-1.5 pr-3">{ms(r.latency_ms)}</td>
              <td className="py-1.5 pr-3">{r.model ?? "—"}</td>
              <td className="py-1.5 pr-3">{r.feedback === -1 ? "👎" : r.feedback === 1 ? "👍" : ""}</td>
              <td className="py-1.5 text-right">
                <button type="button" className="btn-ghost px-2 py-1 text-xs" onClick={() => onOpen(r.id)}>
                  {t("adminAi.view")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TraceDetail({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { t, fmt } = useI18n();
  const d = useApiData<AiTraceDetail>(id ? `/admin/ai/traces/${id}` : null);
  const tr = d.data;
  return (
    <Modal open={!!id} onClose={onClose} title={t("adminAi.trace.title")}>
      {d.error && <Alert tone="error">{d.error.message}</Alert>}
      {d.loading && <Spinner />}
      {tr && (
        <div className="space-y-4 text-sm">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
            <dt className="text-fg-muted">{t("adminAi.trace.traceId")}</dt>
            <dd className="break-all font-mono text-xs">{tr.trace_id ?? "—"}</dd>
            <dt className="text-fg-muted">{t("adminAi.status")}</dt>
            <dd><code>{tr.status}</code></dd>
            <dt className="text-fg-muted">{t("adminAi.trace.sampleReason")}</dt>
            <dd>{tr.sample_reason}</dd>
            <dt className="text-fg-muted">{t("adminAi.model")}</dt>
            <dd>{tr.model ?? "—"}</dd>
            <dt className="text-fg-muted">{t("adminAi.cost")}</dt>
            <dd>{fmt.usd(tr.cost_usd ?? 0, 4)}</dd>
            <dt className="text-fg-muted">{t("adminAi.latency")}</dt>
            <dd>{ms(tr.latency_ms)}</dd>
            <dt className="text-fg-muted">{t("adminAi.trace.verification")}</dt>
            <dd>{tr.verification ? `${pct(tr.verification.fail_ratio)} (${tr.verification.failed})` : "—"}</dd>
          </dl>
          <div>
            <h3 className="mb-1 font-medium">{t("adminAi.stageLatency")}</h3>
            <ul className="grid grid-cols-2 gap-x-4 text-xs">
              {Object.entries(tr.stage_ms).map(([k, v]) => (
                <li key={k} className="flex justify-between"><code>{k}</code><span>{ms(v)}</span></li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="mb-1 font-medium">{t("adminAi.trace.retrieved")}</h3>
            <ol className="list-decimal space-y-0.5 pl-5 text-xs">
              {tr.retrieved.map((c) => (
                <li key={c.chunk_id}>
                  <code>{c.chunk_id}</code> — {c.score.toFixed(3)} <span className="text-fg-muted">({c.source})</span>
                </li>
              ))}
            </ol>
          </div>
          {tr.question || tr.answer ? (
            <>
              <div>
                <h3 className="mb-1 font-medium">{t("adminAi.trace.question")}</h3>
                <p className="whitespace-pre-wrap">{tr.question}</p>
              </div>
              <div>
                <h3 className="mb-1 font-medium">{t("adminAi.trace.answer")}</h3>
                <p className="max-h-60 overflow-y-auto whitespace-pre-wrap text-fg-muted">{tr.answer}</p>
              </div>
            </>
          ) : (
            <p className="text-fg-muted">{t("adminAi.trace.contentGone")}</p>
          )}
        </div>
      )}
    </Modal>
  );
}

export function AiDashboard() {
  const { user } = useAuth();
  const { t, fmt } = useI18n();
  const isAdmin = !!user?.is_admin;
  const [days, setDays] = useState<number>(7);
  const [openId, setOpenId] = useState<string | null>(null);
  const ov = useApiData<AiOverview>(isAdmin ? "/admin/ai/overview" : null, { days });

  if (!isAdmin || (ov.error instanceof ApiError && ov.error.status === 403)) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Alert tone="error">{ov.error?.message || t("admin.noAccess")}</Alert>
      </div>
    );
  }

  const o = ov.data;
  const byDay = new Map<string, number>();
  const byModel = new Map<string, number>();
  for (const r of o?.cost_by_day ?? []) {
    byDay.set(r.day, (byDay.get(r.day) ?? 0) + r.cost_usd);
    byModel.set(r.model, (byModel.get(r.model) ?? 0) + r.cost_usd);
  }
  const maxP95 = Math.max(1, ...(o?.stage_latency_ms ?? []).map((s) => s.p95));
  const modelTotal = Math.max(1e-9, ...byModel.values());

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <Link href="/admin" className="inline-flex items-center gap-1 text-sm text-fg-muted hover:underline">
            <ArrowLeft className="h-4 w-4" aria-hidden /> {t("nav.admin")}
          </Link>
          <h1 className="flex flex-wrap items-center gap-2 text-2xl font-semibold">
            {t("adminAi.title")} <DemoBadge show={o?.demo_data} />
          </h1>
          <p className="text-sm text-fg-muted">{t("adminAi.subtitle")}</p>
        </div>
        <div className="flex gap-1" role="group">
          {PERIODS.map((p) => (
            <button
              key={p}
              type="button"
              aria-pressed={days === p}
              className={days === p ? "btn-primary px-3 py-1.5 text-sm" : "btn-secondary px-3 py-1.5 text-sm"}
              onClick={() => setDays(p)}
            >
              {t("adminAi.days", { n: p })}
            </button>
          ))}
        </div>
      </div>

      {ov.error && <Alert tone="error">{ov.error.message}</Alert>}
      {ov.loading && !o && <Spinner />}
      {o && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
            <Stat label={t("adminAi.questions")} value={fmt.number(o.questions)} />
            <Stat label={t("adminAi.cost")} value={fmt.usd(o.cost_usd)} />
            <Stat label={t("adminAi.p95")} value={ms(o.latency_ms.p95)} />
            <Stat label={t("adminAi.ttft")} value={ms(o.latency_ms.ttft_p50)} />
            <Stat label={t("adminAi.verifyFail")} value={pct(o.verification_failure_rate)} />
            <Stat label={t("adminAi.fallbackRate")} value={pct(o.fallback_rate)} />
            <Stat label={t("adminAi.thumbsDown")} value={fmt.number(o.thumbs_down)} />
          </div>
          <p className="text-xs text-fg-muted">{t("adminAi.sampledNote")}</p>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="card p-5">
              <BarChart
                label={t("adminAi.costByDay")}
                data={fillDays([...byDay.entries()].map(([x, y]) => ({ x, y })), o.days || days)}
                format={(n) => fmt.usd(n)}
              />
            </div>
            <Panel title={t("adminAi.costByModel")}>
              {byModel.size === 0 && <p className="text-sm text-fg-muted">{t("common.noData")}</p>}
              <ul className="space-y-2 text-sm">
                {[...byModel.entries()].sort((a, b) => b[1] - a[1]).map(([m, c]) => (
                  <li key={m}>
                    <div className="flex justify-between"><code>{m}</code><span>{fmt.usd(c)}</span></div>
                    <Bar ratio={c / modelTotal} />
                  </li>
                ))}
              </ul>
            </Panel>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Panel title={t("adminAi.stageLatency")}>
              {o.stage_latency_ms.length === 0 ? (
                <p className="text-sm text-fg-muted">{t("adminAi.noTraces")}</p>
              ) : (
                <table className="w-full text-sm">
                  <thead className="text-left text-xs text-fg-muted">
                    <tr>
                      <th className="py-1 pr-2">{t("adminAi.stage")}</th>
                      <th className="py-1 pr-2">{t("adminAi.colP50")}</th>
                      <th className="py-1 pr-2">{t("adminAi.colP95")}</th>
                      <th className="w-1/3 py-1" />
                    </tr>
                  </thead>
                  <tbody>
                    {o.stage_latency_ms.map((s) => (
                      <tr key={s.stage}>
                        <td className="py-1 pr-2"><code>{s.stage}</code></td>
                        <td className="py-1 pr-2">{ms(s.p50)}</td>
                        <td className="py-1 pr-2">{ms(s.p95)}</td>
                        <td className="py-1"><Bar ratio={s.p95 / maxP95} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
            <Panel title={t("adminAi.statusMix")}>
              {o.status_mix.length === 0 ? (
                <p className="text-sm text-fg-muted">{t("common.noData")}</p>
              ) : (
                <table className="w-full text-sm">
                  <thead className="text-left text-xs text-fg-muted">
                    <tr>
                      <th className="py-1 pr-2">{t("adminAi.status")}</th>
                      <th className="py-1 pr-2">{t("adminAi.count")}</th>
                      <th className="w-1/2 py-1" />
                    </tr>
                  </thead>
                  <tbody>
                    {o.status_mix.map((s) => (
                      <tr key={s.status}>
                        <td className="py-1 pr-2"><code>{s.status}</code></td>
                        <td className="py-1 pr-2">{fmt.number(s.count)} ({pct(s.ratio)})</td>
                        <td className="py-1"><Bar ratio={s.ratio} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
          </div>

          <Panel title={t("adminAi.lowest")}>
            <TraceTable rows={o.lowest_scoring} onOpen={setOpenId} />
          </Panel>
          <Panel title={t("adminAi.problems")}>
            <TraceTable rows={o.recent_problems} onOpen={setOpenId} />
          </Panel>
        </>
      )}
      <TraceDetail id={openId} onClose={() => setOpenId(null)} />
    </div>
  );
}
