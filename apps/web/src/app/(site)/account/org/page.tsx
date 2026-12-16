"use client";

import Link from "next/link";
import { useState } from "react";
import { Trash2, UserPlus } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { Org, OrgMember } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { CopyButton } from "@/components/ui/CopyButton";
import { formatLimit } from "@/lib/format";

const ROLES: Record<Org["role"], string> = { owner: "Chủ sở hữu", admin: "Quản trị viên", member: "Thành viên" };

export default function OrgPage() {
  const { me, user } = useAuth();
  const isBusiness = me?.org.plan === "business";
  const canManage = me?.org.role === "owner" || me?.org.role === "admin";
  const { data, error, setData } = useApiData<OrgMember[]>(isBusiness ? "/org/members" : null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"member" | "admin">("member");
  const [invite, setInvite] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!me) return <Spinner />;
  if (!isBusiness) {
    return (
      <>
        <PageTitle>Tổ chức</PageTitle>
        <Alert tone="info">
          Làm việc theo nhóm (mời thành viên, phân quyền, dùng chung tài liệu) có trong gói Business.{" "}
          <Link href="/pricing" className="link font-medium">
            Xem gói Business
          </Link>
        </Alert>
      </>
    );
  }

  return (
    <>
      <PageTitle sub={`${me.org.name} · tối đa ${formatLimit(me.entitlements.members, " thành viên")}`}>Tổ chức</PageTitle>
      {msg && <Alert tone="error">{msg}</Alert>}
      {canManage && (
        <Section title="Mời thành viên" description="Người được mời sẽ nhận liên kết để tham gia tổ chức.">
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              setMsg(null);
              setInvite(null);
              try {
                const r = await api.post<{ invite_url: string }>("/org/invites", { email: email.trim(), role });
                setInvite(r.invite_url);
                setEmail("");
              } catch (err) {
                setMsg(errorMessage(err));
              } finally {
                setBusy(false);
              }
            }}
          >
            <div className="min-w-56 flex-1">
              <label htmlFor="inv-email" className="label">
                Email
              </label>
              <input id="inv-email" type="email" required className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label htmlFor="inv-role" className="label">
                Vai trò
              </label>
              <select id="inv-role" className="input" value={role} onChange={(e) => setRole(e.target.value as "member" | "admin")}>
                <option value="member">Thành viên</option>
                <option value="admin">Quản trị viên</option>
              </select>
            </div>
            <button className="btn-primary" disabled={busy}>
              <UserPlus className="h-4 w-4" aria-hidden /> Gửi lời mời
            </button>
          </form>
          {invite && (
            <Alert tone="success" className="mt-4">
              Đã tạo lời mời. Liên kết:{" "}
              <code className="break-all text-xs">{invite}</code>
              <CopyButton text={invite} label="Sao chép liên kết mời" className="btn-icon ml-1 inline-flex align-middle" />
            </Alert>
          )}
        </Section>
      )}
      <Section title="Thành viên">
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left text-fg-muted">
                  <th className="py-2 font-medium">Tên</th>
                  <th className="py-2 font-medium">Email</th>
                  <th className="py-2 font-medium">Vai trò</th>
                  <th className="py-2" />
                </tr>
              </thead>
              <tbody>
                {data.map((m) => {
                  const self = m.user_id === user?.id;
                  const editable = canManage && !self && m.role !== "owner";
                  return (
                    <tr key={m.user_id} className="border-b border-line">
                      <td className="py-2 pr-3">{m.name}</td>
                      <td className="py-2 pr-3">{m.email}</td>
                      <td className="py-2 pr-3">
                        {editable ? (
                          <select
                            aria-label={`Vai trò của ${m.email}`}
                            className="input w-auto py-1"
                            value={m.role}
                            onChange={async (e) => {
                              const r = e.target.value as Org["role"];
                              try {
                                await api.patch(`/org/members/${m.user_id}`, { role: r });
                                setData((d) => d?.map((x) => (x.user_id === m.user_id ? { ...x, role: r } : x)) ?? d);
                              } catch (err) {
                                setMsg(errorMessage(err));
                              }
                            }}
                          >
                            <option value="member">Thành viên</option>
                            <option value="admin">Quản trị viên</option>
                          </select>
                        ) : (
                          ROLES[m.role]
                        )}
                      </td>
                      <td className="py-2 text-right">
                        {editable && (
                          <button
                            className="btn-icon"
                            aria-label={`Xóa ${m.email} khỏi tổ chức`}
                            onClick={async () => {
                              if (!window.confirm(`Xóa ${m.email} khỏi tổ chức?`)) return;
                              try {
                                await api.del(`/org/members/${m.user_id}`);
                                setData((d) => d?.filter((x) => x.user_id !== m.user_id) ?? d);
                              } catch (err) {
                                setMsg(errorMessage(err));
                              }
                            }}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </>
  );
}
