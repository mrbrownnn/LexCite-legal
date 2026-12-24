"use client";

import Link from "next/link";
import { useState } from "react";
import { Activity, Languages, Network, Search, ShieldAlert, Wallet } from "lucide-react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { AdminCost, AdminFeedback, AdminLead, AdminStats, AdminUser, EvalCandidate } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { useApiData } from "@/components/account/useApiData";
import { BarChart } from "@/components/admin/BarChart";
import { DemoBadge } from "@/components/admin/DemoBadge";
import { fillDays } from "@/lib/chartDays";
import { SetPlanDialog, type PlanTarget } from "@/components/admin/SetPlanDialog";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { planName } from "@/lib/format";
import { useI18n } from "@/lib/i18n/I18nProvider";

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card p-4">
      <p className="text-xs text-fg-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </div>
  );
}

function Panel({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">{title}</h2>
        {right}
      </div>
      {children}
    </section>
  );
}

function ErrorOrSpin({ error, loading }: { error: Error | null; loading: boolean }) {
  if (error) return <Alert tone="error">{error.message}</Alert>;
  if (loading) return <Spinner />;
  return null;
}

export function AdminDashboard() {
  const { user } = useAuth();
  const isAdmin = !!user?.is_admin;
  const stats = useApiData<AdminStats>(isAdmin ? "/admin/stats" : null);
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const users = useApiData<AdminUser[]>(isAdmin ? "/admin/users" : null, { q: query || undefined });
  const costs = useApiData<AdminCost[]>(isAdmin ? "/admin/costs" : null, { days: 30 });
  const feedback = useApiData<AdminFeedback[]>(isAdmin ? "/admin/feedback" : null);
  const evals = useApiData<EvalCandidate[]>(isAdmin ? "/admin/eval-candidates" : null);
  const leads = useApiData<AdminLead[]>(isAdmin ? "/admin/leads" : null);
  const [planTarget, setPlanTarget] = useState<PlanTarget | null>(null);
  const [actionInfo, setActionInfo] = useState<string | null>(null);
  const [sent, setSent] = useState<Record<string, boolean>>({});
  const [actionErr, setActionErr] = useState<string | null>(null);
  const { t, fmt } = useI18n();

  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Alert tone="error">{t("admin.noAccess")}</Alert>
      </div>
    );
  }

  const e = stats.error;
  const needs2fa =
    e instanceof ApiError && e.status === 403 && e.data.reason === "2fa_required";
  if (needs2fa || (e instanceof ApiError && e.status === 403)) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <div className="card p-6 text-center">
          <ShieldAlert className="mx-auto h-8 w-8 text-amber-600" aria-hidden />
          <h1 className="mt-3 text-lg font-semibold">{needs2fa ? t("admin.need2fa") : t("admin.forbidden")}</h1>
          <p className="mt-2 text-sm text-fg-muted">
            {needs2fa ? t("admin.need2faBody") : e.message}
          </p>
          {needs2fa && (
            <Link href="/account" className="btn-primary mt-4">
              {t("admin.enable2fa")}
            </Link>
          )}
        </div>
      </div>
    );
  }

  const s = stats.data;
  const days = s?.cost_by_day ?? [];

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="flex flex-wrap items-center gap-2 text-2xl font-semibold">
          {t("nav.admin")} <DemoBadge show={s?.demo_data} />
        </h1>
        <div className="flex flex-wrap gap-2">
          <Link href="/admin/ai" className="btn-secondary whitespace-nowrap px-3 py-1.5 text-sm">
            <Activity className="h-4 w-4" aria-hidden /> {t("adminAi.title")}
          </Link>
          <Link href="/admin/payments" className="btn-secondary whitespace-nowrap px-3 py-1.5 text-sm">
            <Wallet className="h-4 w-4" aria-hidden /> {t("adminPay.title")}
          </Link>
          <Link href="/admin/graph" className="btn-secondary whitespace-nowrap px-3 py-1.5 text-sm">
            <Network className="h-4 w-4" aria-hidden /> {t("adminGraph.title")}
          </Link>
          <Link href="/admin/i18n" className="btn-secondary whitespace-nowrap px-3 py-1.5 text-sm">
            <Languages className="h-4 w-4" aria-hidden /> {t("adminI18n.title")}
          </Link>
        </div>
      </div>
      {actionErr && <Alert tone="error">{actionErr}</Alert>}
      {actionInfo && <Alert tone="success">{actionInfo}</Alert>}
      <SetPlanDialog
        target={planTarget}
        onClose={() => setPlanTarget(null)}
        onDone={(r) => {
          setActionInfo(t("admin.planSet", { plan: planName(t, r.plan_id), org: planTarget?.orgName || r.org_id }));
          setPlanTarget(null);
          leads.reload();
          costs.reload();
          users.reload();
          stats.reload();
        }}
      />
      <ErrorOrSpin error={stats.error} loading={stats.loading} />
      {s && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label={t("admin.users")} value={fmt.number(s.users)} />
            <Stat label={t("admin.orgs")} value={fmt.number(s.orgs)} />
            <Stat label={t("admin.payingOrgs")} value={fmt.number(s.paying_orgs)} />
            <Stat label={t("admin.questionsToday")} value={fmt.number(s.questions_today)} />
            <Stat label={t("admin.costToday")} value={fmt.usd(s.cost_today_usd)} />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="card p-5">
              <BarChart label={t("admin.questions30")} data={fillDays(days.map((d) => ({ x: d.day, y: d.questions })), 30)} format={(n) => fmt.number(n)} />
            </div>
            <div className="card p-5">
              <BarChart label={t("admin.llmCost30")} data={fillDays(days.map((d) => ({ x: d.day, y: d.cost_usd })), 30)} format={(n) => fmt.usd(n)} />
            </div>
          </div>
        </>
      )}

      <Panel title={t("admin.leads")}>
        <ErrorOrSpin error={leads.error} loading={leads.loading} />
        {leads.data?.length === 0 && <p className="text-sm text-fg-muted">{t("admin.noLeads")}</p>}
        <ul className="divide-y divide-line">
          {leads.data?.map((l) => (
            <li key={l.id} className="flex flex-wrap items-start justify-between gap-3 py-3 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium">
                  {l.company} · {t("admin.teamSize", { n: l.team_size })}
                </p>
                <p className="text-fg-muted">
                  {l.name} · {l.email} · {fmt.date(l.created_at, true)}
                </p>
                {l.message && <p className="mt-1 whitespace-pre-wrap">{l.message}</p>}
              </div>
              {l.org_id ? (
                <div className="flex shrink-0 items-center gap-2">
                  <span className="badge bg-surface-3 text-fg-muted">{planName(t, l.org_plan ?? "free")}</span>
                  <button
                    className="btn-secondary px-3 py-1 text-xs"
                    onClick={() => {
                      setActionInfo(null);
                      setPlanTarget({ orgId: l.org_id!, orgName: l.org_name || l.company, plan: l.org_plan });
                    }}
                  >
                    {t("admin.setPlan")}
                  </button>
                </div>
              ) : (
                <span className="shrink-0 text-xs text-fg-muted">{t("admin.guest")}</span>
              )}
            </li>
          ))}
        </ul>
      </Panel>

      <Panel
        title={t("admin.users")}
        right={
          <form
            className="flex items-center gap-2"
            role="search"
            onSubmit={(ev) => {
              ev.preventDefault();
              setQuery(q.trim());
            }}
          >
            <label htmlFor="admin-q" className="sr-only">
              {t("admin.searchUsers")}
            </label>
            <input id="admin-q" className="input w-56 py-1.5" placeholder={t("admin.searchPlaceholder")} value={q} onChange={(ev) => setQ(ev.target.value)} />
            <button className="btn-secondary px-2.5 py-1.5" aria-label={t("admin.search")}>
              <Search className="h-4 w-4" />
            </button>
          </form>
        }
      >
        <ErrorOrSpin error={users.error} loading={users.loading} />
        {users.data && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-fg-muted">
                  <th className="py-2 font-medium">{t("auth.email")}</th>
                  <th className="py-2 font-medium">{t("org.name")}</th>
                  <th className="py-2 font-medium">{t("common.plan")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.questions30d")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.cost30d")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.createdAt")}</th>
                </tr>
              </thead>
              <tbody>
                {users.data.map((u) => (
                  <tr key={u.id} className="border-b border-line">
                    <td className="py-2 pr-2">{u.email}</td>
                    <td className="py-2 pr-2">{u.name}</td>
                    <td className="py-2 pr-2">{planName(t, u.plan)}</td>
                    <td className="py-2 text-right">{u.questions_30d}</td>
                    <td className="py-2 text-right">{fmt.usd(u.cost_30d_usd)}</td>
                    <td className="py-2 text-right">{fmt.date(u.created_at)}</td>
                  </tr>
                ))}
                {users.data.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-3 text-fg-muted">
                      {t("admin.noResults")}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title={t("admin.costByOrg")}>
        <ErrorOrSpin error={costs.error} loading={costs.loading} />
        {costs.data && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-fg-muted">
                  <th className="py-2 font-medium">{t("admin.org")}</th>
                  <th className="py-2 font-medium">{t("common.plan")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.questions")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.cost")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.revenue")}</th>
                  <th className="py-2 text-right font-medium">{t("admin.profit")}</th>
                  <th className="py-2">
                    <span className="sr-only">{t("admin.actions")}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {[...costs.data]
                  .sort((a, b) => a.revenue_usd - a.cost_usd - (b.revenue_usd - b.cost_usd))
                  .map((c) => {
                    const pl = c.revenue_usd - c.cost_usd;
                    return (
                      <tr key={c.org_id} className="border-b border-line">
                        <td className="py-2 pr-2">{c.org_name}</td>
                        <td className="py-2 pr-2">{planName(t, c.plan)}</td>
                        <td className="py-2 text-right">{c.questions}</td>
                        <td className="py-2 text-right">{fmt.usd(c.cost_usd)}</td>
                        <td className="py-2 text-right">{fmt.usd(c.revenue_usd)}</td>
                        <td className={`py-2 text-right font-medium ${pl < 0 ? "text-red-600 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400"}`}>
                          {pl < 0 ? "−" : "+"}
                          {fmt.usd(Math.abs(pl))}
                        </td>
                        <td className="py-2 pl-2 text-right">
                          <button
                            className="btn-secondary px-2.5 py-1 text-xs"
                            onClick={() => {
                              setActionInfo(null);
                              setPlanTarget({ orgId: c.org_id, orgName: c.org_name, plan: c.plan });
                            }}
                          >
                            {t("admin.setPlan")}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title={t("admin.badFeedback")}>
        <ErrorOrSpin error={feedback.error} loading={feedback.loading} />
        {feedback.data?.length === 0 && <p className="text-sm text-fg-muted">{t("admin.noBadFeedback")}</p>}
        <ul className="space-y-3">
          {feedback.data?.map((f) => (
            <li key={f.message_id} className="rounded-lg border border-line p-3 text-sm">
              <p className="font-medium">{t("admin.q", { text: f.question })}</p>
              <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-fg-muted">{t("admin.a", { text: f.answer })}</p>
              {f.note && <p className="mt-1">{t("admin.note", { text: f.note })}</p>}
              <div className="mt-2 flex items-center justify-between gap-2">
                <span className="text-xs text-fg-muted">{fmt.date(f.created_at, true)}</span>
                <button
                  className="btn-secondary px-3 py-1 text-xs"
                  disabled={sent[f.message_id]}
                  onClick={async () => {
                    setActionErr(null);
                    try {
                      await api.post(`/admin/feedback/${f.message_id}/to-eval`);
                      setSent((x) => ({ ...x, [f.message_id]: true }));
                      evals.reload();
                    } catch (err) {
                      setActionErr(errorMessage(err));
                    }
                  }}
                >
                  {sent[f.message_id] ? t("admin.addedToEval") : t("admin.addToEval")}
                </button>
              </div>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title={t("admin.evalCandidates")}>
        <ErrorOrSpin error={evals.error} loading={evals.loading} />
        {evals.data?.length === 0 && <p className="text-sm text-fg-muted">{t("admin.noCandidates")}</p>}
        <ul className="divide-y divide-line">
          {evals.data?.map((c) => (
            <li key={c.id} className="py-3 text-sm">
              <div className="flex items-start justify-between gap-3">
                <p className="font-medium">{c.question}</p>
                <span className="badge shrink-0 bg-surface-3 text-fg-muted">{c.status}</span>
              </div>
              {c.note && <p className="mt-1 text-fg-muted">{t("admin.memo", { text: c.note })}</p>}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
