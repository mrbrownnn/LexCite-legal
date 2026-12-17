"use client";

import { useState } from "react";
import { Download, Trash2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { Alert } from "@/components/ui/Alert";
import { useRouter } from "next/navigation";
import { useT } from "@/lib/i18n/I18nProvider";

export default function DangerPage() {
  const router = useRouter();
  const { user } = useAuth();
  const t = useT();
  const [exporting, setExporting] = useState(false);
  const [exportErr, setExportErr] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [delErr, setDelErr] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const CONFIRM = t("account.danger.confirmWord");

  return (
    <>
      <PageTitle>{t("account.danger.title")}</PageTitle>
      <Section title={t("account.danger.exportTitle")} description={t("account.danger.exportDesc")}>
        {exportErr && <Alert tone="error" className="mb-3">{exportErr}</Alert>}
        <button
          className="btn-secondary"
          disabled={exporting}
          onClick={async () => {
            setExporting(true);
            setExportErr(null);
            try {
              await api.download("/me/export", t("account.danger.exportFile"));
            } catch (e) {
              setExportErr(errorMessage(e));
            } finally {
              setExporting(false);
            }
          }}
        >
          <Download className="h-4 w-4" aria-hidden /> {exporting ? t("account.danger.preparing") : t("account.danger.exportButton")}
        </button>
      </Section>
      <section className="card border-red-300 p-5 md:p-6 dark:border-red-900">
        <h2 className="text-base font-semibold text-red-700 dark:text-red-400">{t("account.danger.deleteTitle")}</h2>
        <p className="mt-1 text-sm text-fg-muted">
          {t("account.danger.deleteDesc")}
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
                {t("account.danger.passwordOf", { email: user?.email ?? "" })}
              </label>
              <input id="del-pw" type="password" autoComplete="current-password" required className="input" value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div>
              <label htmlFor="del-confirm" className="label">
                {t("account.danger.typeToConfirm", { word: CONFIRM })}
              </label>
              <input id="del-confirm" className="input" required value={confirmText} onChange={(e) => setConfirmText(e.target.value)} />
            </div>
          </div>
          <button className="btn-danger" disabled={deleting || confirmText.trim().toUpperCase() !== CONFIRM || !password}>
            <Trash2 className="h-4 w-4" aria-hidden /> {deleting ? t("common.deleting") : t("account.danger.deleteButton")}
          </button>
        </form>
      </section>
    </>
  );
}
