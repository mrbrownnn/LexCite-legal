"use client";

import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { useT } from "@/lib/i18n/I18nProvider";

/** Form "Liên hệ tư vấn gói Business" -> POST /sales/leads. Đã đăng nhập thì gắn kèm tổ chức hiện tại. */
export function ContactSalesForm({ onDone, initialMessage = "" }: { onDone?: () => void; initialMessage?: string }) {
  const { user } = useAuth();
  const [name, setName] = useState(user?.name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [company, setCompany] = useState("");
  const [teamSize, setTeamSize] = useState("5");
  const [message, setMessage] = useState(initialMessage);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const t = useT();

  if (sent) {
    return (
      <div className="text-center">
        <CheckCircle2 className="mx-auto h-8 w-8 text-brand" aria-hidden />
        <p className="mt-3 font-medium">{t("sales.sentTitle")}</p>
        <p className="mt-1 text-sm text-fg-muted">{t("sales.sentBody")}</p>
        {onDone && (
          <button className="btn-secondary mt-4" onClick={onDone}>
            {t("common.close")}
          </button>
        )}
      </div>
    );
  }

  return (
    <form
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
          await api.post("/sales/leads", {
            name: name.trim(),
            email: email.trim(),
            company: company.trim(),
            team_size: Number(teamSize),
            message: message.trim(),
          });
          setSent(true);
        } catch (err) {
          setError(errorMessage(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      {error && <Alert tone="error">{error}</Alert>}
      <div>
        <label htmlFor="lead-name" className="label">
          {t("sales.name")}
        </label>
        <input id="lead-name" className="input" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div>
        <label htmlFor="lead-email" className="label">
          {t("sales.email")}
        </label>
        <input id="lead-email" type="email" className="input" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div>
        <label htmlFor="lead-company" className="label">
          {t("sales.company")}
        </label>
        <input id="lead-company" className="input" required maxLength={200} value={company} onChange={(e) => setCompany(e.target.value)} />
      </div>
      <div>
        <label htmlFor="lead-size" className="label">
          {t("sales.teamSize")}
        </label>
        <input
          id="lead-size"
          type="number"
          min={1}
          max={100000}
          className="input"
          required
          value={teamSize}
          onChange={(e) => setTeamSize(e.target.value)}
        />
      </div>
      <div>
        <label htmlFor="lead-message" className="label">
          {t("sales.message")}
        </label>
        <textarea
          id="lead-message"
          className="input min-h-24"
          maxLength={2000}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
        />
      </div>
      <button className="btn-primary w-full py-2.5" disabled={busy}>
        {busy ? t("common.sending") : t("sales.submit")}
      </button>
    </form>
  );
}
