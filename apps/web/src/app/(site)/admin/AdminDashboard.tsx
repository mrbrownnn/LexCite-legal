"use client";

import Link from "next/link";
import { useState } from "react";
import { Search, ShieldAlert } from "lucide-react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { AdminCost, AdminFeedback, AdminLead, AdminStats, AdminUser, EvalCandidate } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { useApiData } from "@/components/account/useApiData";
import { BarChart } from "@/components/admin/BarChart";
import { SetPlanDialog, type PlanTarget } from "@/components/admin/SetPlanDialog";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { formatDate, formatUsd, PLAN_NAMES } from "@/lib/format";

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

  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Alert tone="error">Bạn không có quyền truy cập trang quản trị.</Alert>
      </div>
    );
  }

  const e = stats.error;
  const needs2fa =
    e instanceof ApiError && e.status === 403 && (e.data.reason === "2fa_required" || /2FA|hai lớp|2 bước/i.test(e.message));
  if (needs2fa || (e instanceof ApiError && e.status === 403)) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <div className="card p-6 text-center">
          <ShieldAlert className="mx-auto h-8 w-8 text-amber-600" aria-hidden />
          <h1 className="mt-3 text-lg font-semibold">{needs2fa ? "Cần bật xác thực 2 bước" : "Không có quyền truy cập"}</h1>
          <p className="mt-2 text-sm text-fg-muted">
            {needs2fa ? "Trang quản trị chỉ mở cho tài khoản đã bật xác thực 2 bước (2FA)." : e.message}
          </p>
          {needs2fa && (
            <Link href="/account" className="btn-primary mt-4">
              Bật 2FA trong trang Tài khoản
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
      <h1 className="text-2xl font-semibold">Quản trị</h1>
      {actionErr && <Alert tone="error">{actionErr}</Alert>}
      {actionInfo && <Alert tone="success">{actionInfo}</Alert>}
      <SetPlanDialog
        target={planTarget}
        onClose={() => setPlanTarget(null)}
        onDone={(r) => {
          setActionInfo(`Đã đặt gói ${PLAN_NAMES[r.plan_id] ?? r.plan_id} cho ${planTarget?.orgName || r.org_id}.`);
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
            <Stat label="Người dùng" value={s.users.toLocaleString("vi-VN")} />
            <Stat label="Tổ chức" value={s.orgs.toLocaleString("vi-VN")} />
            <Stat label="Tổ chức trả phí" value={s.paying_orgs.toLocaleString("vi-VN")} />
            <Stat label="Câu hỏi hôm nay" value={s.questions_today.toLocaleString("vi-VN")} />
            <Stat label="Chi phí hôm nay" value={formatUsd(s.cost_today_usd)} />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="card p-5">
              <BarChart label="Câu hỏi (30 ngày)" data={days.map((d) => ({ x: d.day, y: d.questions }))} format={(n) => n.toLocaleString("vi-VN")} />
            </div>
            <div className="card p-5">
              <BarChart label="Chi phí LLM (30 ngày)" data={days.map((d) => ({ x: d.day, y: d.cost_usd }))} format={(n) => formatUsd(n)} />
            </div>
          </div>
        </>
      )}

      <Panel title="Yêu cầu tư vấn gói Business">
        <ErrorOrSpin error={leads.error} loading={leads.loading} />
        {leads.data?.length === 0 && <p className="text-sm text-fg-muted">Chưa có yêu cầu nào.</p>}
        <ul className="divide-y divide-line">
          {leads.data?.map((l) => (
            <li key={l.id} className="flex flex-wrap items-start justify-between gap-3 py-3 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium">
                  {l.company} · {l.team_size} thành viên
                </p>
                <p className="text-fg-muted">
                  {l.name} · {l.email} · {formatDate(l.created_at, true)}
                </p>
                {l.message && <p className="mt-1 whitespace-pre-wrap">{l.message}</p>}
              </div>
              {l.org_id ? (
                <div className="flex shrink-0 items-center gap-2">
                  <span className="badge bg-surface-3 text-fg-muted">{PLAN_NAMES[l.org_plan ?? "free"] ?? l.org_plan}</span>
                  <button
                    className="btn-secondary px-3 py-1 text-xs"
                    onClick={() => {
                      setActionInfo(null);
                      setPlanTarget({ orgId: l.org_id!, orgName: l.org_name || l.company, plan: l.org_plan });
                    }}
                  >
                    Đặt gói
                  </button>
                </div>
              ) : (
                <span className="shrink-0 text-xs text-fg-muted">Khách chưa đăng nhập</span>
              )}
            </li>
          ))}
        </ul>
      </Panel>

      <Panel
        title="Người dùng"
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
              Tìm người dùng
            </label>
            <input id="admin-q" className="input w-56 py-1.5" placeholder="Email hoặc tên…" value={q} onChange={(ev) => setQ(ev.target.value)} />
            <button className="btn-secondary px-2.5 py-1.5" aria-label="Tìm">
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
                  <th className="py-2 font-medium">Email</th>
                  <th className="py-2 font-medium">Tên</th>
                  <th className="py-2 font-medium">Gói</th>
                  <th className="py-2 text-right font-medium">Câu hỏi 30 ngày</th>
                  <th className="py-2 text-right font-medium">Chi phí 30 ngày</th>
                  <th className="py-2 text-right font-medium">Tạo lúc</th>
                </tr>
              </thead>
              <tbody>
                {users.data.map((u) => (
                  <tr key={u.id} className="border-b border-line">
                    <td className="py-2 pr-2">{u.email}</td>
                    <td className="py-2 pr-2">{u.name}</td>
                    <td className="py-2 pr-2">{PLAN_NAMES[u.plan] ?? u.plan}</td>
                    <td className="py-2 text-right">{u.questions_30d}</td>
                    <td className="py-2 text-right">{formatUsd(u.cost_30d_usd)}</td>
                    <td className="py-2 text-right">{formatDate(u.created_at)}</td>
                  </tr>
                ))}
                {users.data.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-3 text-fg-muted">
                      Không có kết quả.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Chi phí theo tổ chức (30 ngày)">
        <ErrorOrSpin error={costs.error} loading={costs.loading} />
        {costs.data && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-fg-muted">
                  <th className="py-2 font-medium">Tổ chức</th>
                  <th className="py-2 font-medium">Gói</th>
                  <th className="py-2 text-right font-medium">Câu hỏi</th>
                  <th className="py-2 text-right font-medium">Chi phí</th>
                  <th className="py-2 text-right font-medium">Doanh thu</th>
                  <th className="py-2 text-right font-medium">Lời / lỗ</th>
                  <th className="py-2">
                    <span className="sr-only">Thao tác</span>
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
                        <td className="py-2 pr-2">{PLAN_NAMES[c.plan] ?? c.plan}</td>
                        <td className="py-2 text-right">{c.questions}</td>
                        <td className="py-2 text-right">{formatUsd(c.cost_usd)}</td>
                        <td className="py-2 text-right">{formatUsd(c.revenue_usd)}</td>
                        <td className={`py-2 text-right font-medium ${pl < 0 ? "text-red-600 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400"}`}>
                          {pl < 0 ? "−" : "+"}
                          {formatUsd(Math.abs(pl))}
                        </td>
                        <td className="py-2 pl-2 text-right">
                          <button
                            className="btn-secondary px-2.5 py-1 text-xs"
                            onClick={() => {
                              setActionInfo(null);
                              setPlanTarget({ orgId: c.org_id, orgName: c.org_name, plan: c.plan });
                            }}
                          >
                            Đặt gói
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

      <Panel title="Phản hồi chưa tốt">
        <ErrorOrSpin error={feedback.error} loading={feedback.loading} />
        {feedback.data?.length === 0 && <p className="text-sm text-fg-muted">Chưa có phản hồi tiêu cực nào.</p>}
        <ul className="space-y-3">
          {feedback.data?.map((f) => (
            <li key={f.message_id} className="rounded-lg border border-line p-3 text-sm">
              <p className="font-medium">Hỏi: {f.question}</p>
              <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-fg-muted">Đáp: {f.answer}</p>
              {f.note && <p className="mt-1">Góp ý: “{f.note}”</p>}
              <div className="mt-2 flex items-center justify-between gap-2">
                <span className="text-xs text-fg-muted">{formatDate(f.created_at, true)}</span>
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
                  {sent[f.message_id] ? "Đã đưa vào bộ đánh giá" : "Đưa vào bộ đánh giá"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="Ứng viên bộ đánh giá">
        <ErrorOrSpin error={evals.error} loading={evals.loading} />
        {evals.data?.length === 0 && <p className="text-sm text-fg-muted">Chưa có ứng viên.</p>}
        <ul className="divide-y divide-line">
          {evals.data?.map((c) => (
            <li key={c.id} className="py-3 text-sm">
              <div className="flex items-start justify-between gap-3">
                <p className="font-medium">{c.question}</p>
                <span className="badge shrink-0 bg-surface-3 text-fg-muted">{c.status}</span>
              </div>
              {c.note && <p className="mt-1 text-fg-muted">Ghi chú: {c.note}</p>}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
