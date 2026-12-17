"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { AdminOrgPlan, PlanId } from "@/lib/types";
import { planName } from "@/lib/format";
import { Alert } from "@/components/ui/Alert";
import { Modal } from "@/components/ui/Modal";
import { useT } from "@/lib/i18n/I18nProvider";

export type PlanTarget = { orgId: string; orgName: string; plan: PlanId | null };

/** Đặt gói thủ công cho tổ chức (POST /admin/orgs/{id}/plan), ví dụ Business theo hợp đồng. */
export function SetPlanDialog({
  target,
  onClose,
  onDone,
}: {
  target: PlanTarget | null;
  onClose: () => void;
  onDone: (r: AdminOrgPlan) => void;
}) {
  const t = useT();
  return (
    <Modal open={target !== null} onClose={onClose} title={t("admin.setPlan.title")}>
      {target && <SetPlanForm key={target.orgId} target={target} onDone={onDone} />}
    </Modal>
  );
}

function SetPlanForm({ target, onDone }: { target: PlanTarget; onDone: (r: AdminOrgPlan) => void }) {
  const [plan, setPlan] = useState<PlanId>("business");
  const [expires, setExpires] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const t = useT();

  return (
    <form
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
          // Ngày hết hạn: hết ngày đã chọn theo giờ Việt Nam
          const expires_at = expires ? `${expires}T23:59:59+07:00` : null;
          onDone(await api.post<AdminOrgPlan>(`/admin/orgs/${target.orgId}/plan`, { plan_id: plan, expires_at }));
        } catch (err) {
          setError(errorMessage(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      <p className="text-sm">
        {t("admin.setPlan.org")} <strong className="font-medium">{target.orgName || target.orgId}</strong>
        {target.plan && <span className="text-fg-muted"> · {t("admin.setPlan.current", { plan: planName(t, target.plan) })}</span>}
      </p>
      {error && <Alert tone="error">{error}</Alert>}
      <div>
        <label htmlFor="set-plan" className="label">
          {t("common.plan")}
        </label>
        <select id="set-plan" className="input" value={plan} onChange={(e) => setPlan(e.target.value as PlanId)}>
          {(["business", "pro", "free"] as const).map((p) => (
            <option key={p} value={p}>
              {planName(t, p)}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="set-plan-expires" className="label">
          {t("admin.setPlan.expires")}
        </label>
        <input id="set-plan-expires" type="date" className="input" value={expires} onChange={(e) => setExpires(e.target.value)} />
      </div>
      <button className="btn-primary w-full py-2.5" disabled={busy}>
        {busy ? t("common.saving") : t("admin.setPlan.submit")}
      </button>
    </form>
  );
}
