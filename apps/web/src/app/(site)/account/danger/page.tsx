"use client";

import { useState } from "react";
import { Download, Trash2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { Alert } from "@/components/ui/Alert";
import { useRouter } from "next/navigation";

export default function DangerPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [exporting, setExporting] = useState(false);
  const [exportErr, setExportErr] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [delErr, setDelErr] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const CONFIRM = "XÓA";

  return (
    <>
      <PageTitle>Dữ liệu & xóa tài khoản</PageTitle>
      <Section title="Tải dữ liệu của bạn" description="Nhận một tệp JSON chứa hồ sơ, lịch sử trò chuyện, đánh giá và các dữ liệu khác của bạn.">
        {exportErr && <Alert tone="error" className="mb-3">{exportErr}</Alert>}
        <button
          className="btn-secondary"
          disabled={exporting}
          onClick={async () => {
            setExporting(true);
            setExportErr(null);
            try {
              await api.download("/me/export", "du-lieu-cua-toi.json");
            } catch (e) {
              setExportErr(errorMessage(e));
            } finally {
              setExporting(false);
            }
          }}
        >
          <Download className="h-4 w-4" aria-hidden /> {exporting ? "Đang chuẩn bị…" : "Tải dữ liệu (JSON)"}
        </button>
      </Section>
      <section className="card border-red-300 p-5 md:p-6 dark:border-red-900">
        <h2 className="text-base font-semibold text-red-700 dark:text-red-400">Xóa tài khoản</h2>
        <p className="mt-1 text-sm text-fg-muted">
          Tài khoản, tổ chức cá nhân và toàn bộ lịch sử sẽ bị xóa vĩnh viễn, không khôi phục được. Gói trả phí (nếu có) sẽ bị hủy.
        </p>
        <form
          className="mt-4 space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setDeleting(true);
            setDelErr(null);
            try {
              await api.del("/me", { password });
              api.setAuth(null);
              router.push("/?deleted=1");
            } catch (err) {
              setDelErr(errorMessage(err));
              setDeleting(false);
            }
          }}
        >
          {delErr && <Alert tone="error">{delErr}</Alert>}
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="del-pw" className="label">
                Mật khẩu của {user?.email}
              </label>
              <input id="del-pw" type="password" autoComplete="current-password" required className="input" value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div>
              <label htmlFor="del-confirm" className="label">
                Gõ “{CONFIRM}” để xác nhận
              </label>
              <input id="del-confirm" className="input" required value={confirmText} onChange={(e) => setConfirmText(e.target.value)} />
            </div>
          </div>
          <button className="btn-danger" disabled={deleting || confirmText.trim().toUpperCase() !== CONFIRM || !password}>
            <Trash2 className="h-4 w-4" aria-hidden /> {deleting ? "Đang xóa…" : "Xóa vĩnh viễn tài khoản"}
          </button>
        </form>
      </section>
    </>
  );
}
