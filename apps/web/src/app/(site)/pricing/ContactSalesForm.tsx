"use client";

import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";

/** Form "Liên hệ tư vấn gói Business" -> POST /sales/leads. Đã đăng nhập thì gắn kèm tổ chức hiện tại. */
export function ContactSalesForm({ onDone }: { onDone?: () => void }) {
  const { user } = useAuth();
  const [name, setName] = useState(user?.name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [company, setCompany] = useState("");
  const [teamSize, setTeamSize] = useState("5");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  if (sent) {
    return (
      <div className="text-center">
        <CheckCircle2 className="mx-auto h-8 w-8 text-brand" aria-hidden />
        <p className="mt-3 font-medium">Đã gửi yêu cầu tư vấn.</p>
        <p className="mt-1 text-sm text-fg-muted">Bộ phận kinh doanh sẽ liên hệ với bạn qua email trong 1 ngày làm việc.</p>
        {onDone && (
          <button className="btn-secondary mt-4" onClick={onDone}>
            Đóng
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
          Họ và tên
        </label>
        <input id="lead-name" className="input" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div>
        <label htmlFor="lead-email" className="label">
          Email công việc
        </label>
        <input id="lead-email" type="email" className="input" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div>
        <label htmlFor="lead-company" className="label">
          Công ty / tổ chức
        </label>
        <input id="lead-company" className="input" required maxLength={200} value={company} onChange={(e) => setCompany(e.target.value)} />
      </div>
      <div>
        <label htmlFor="lead-size" className="label">
          Số thành viên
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
          Nhu cầu của bạn (không bắt buộc)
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
        {busy ? "Đang gửi…" : "Gửi yêu cầu tư vấn"}
      </button>
    </form>
  );
}
