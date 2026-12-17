"use client";

import { useState } from "react";
import { CheckCircle2, MailWarning } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { User } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { TwoFactorSection } from "@/components/account/TwoFactorSection";
import { Alert } from "@/components/ui/Alert";
import { useT } from "@/lib/i18n/I18nProvider";
import { LanguageSwitcher } from "@/components/site/LanguageSwitcher";

function ProfileSection() {
  const { user, reloadMe } = useAuth();
  const [name, setName] = useState(user?.name ?? "");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const t = useT();
  return (
    <Section title={t("account.profile")}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setMsg(null);
          try {
            await api.patch<User>("/me", { name: name.trim() });
            await reloadMe();
            setMsg({ tone: "success", text: t("account.nameSaved") });
          } catch (err) {
            setMsg({ tone: "error", text: errorMessage(err) });
          } finally {
            setBusy(false);
          }
        }}
      >
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="name" className="label">
              {t("account.displayName")}
            </label>
            <input id="name" className="input" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div>
            <label htmlFor="email" className="label">
              {t("auth.email")}
            </label>
            <input id="email" className="input bg-surface-2" value={user?.email ?? ""} readOnly aria-readonly />
          </div>
          <div>
            <span className="label">{t("common.language")}</span>
            <LanguageSwitcher />
            <p className="mt-1 text-xs text-fg-muted">{t("account.languageHint")}</p>
          </div>
        </div>
        <button className="btn-primary" disabled={busy || !name.trim()}>
          {busy ? t("common.saving") : t("account.saveChanges")}
        </button>
      </form>
    </Section>
  );
}

function EmailSection() {
  const { user } = useAuth();
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const t = useT();
  if (!user) return null;
  return (
    <Section title={t("verify.title")}>
      {user.email_verified ? (
        <p className="flex items-center gap-2 text-sm">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden /> {t("account.emailVerified", { email: user.email })}
        </p>
      ) : (
        <div className="space-y-3">
          <p className="flex items-center gap-2 text-sm">
            <MailWarning className="h-4 w-4 text-amber-600" aria-hidden /> {t("account.emailUnverified")}
          </p>
          {sent && <Alert tone="success">{t("account.verificationResent")}</Alert>}
          {error && <Alert tone="error">{error}</Alert>}
          <button
            className="btn-secondary"
            disabled={sent}
            onClick={async () => {
              setError(null);
              try {
                await api.post("/auth/resend-verification");
                setSent(true);
              } catch (e) {
                setError(errorMessage(e));
              }
            }}
          >
            {t("account.resendVerification")}
          </button>
        </div>
      )}
    </Section>
  );
}

function PasswordSection() {
  const [cur, setCur] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const t = useT();
  return (
    <Section title={t("account.changePassword")} description={t("account.changePasswordDesc")}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (pw.length < 8) return setMsg({ tone: "error", text: t("password.min8") });
          if (pw !== pw2) return setMsg({ tone: "error", text: t("password.mismatch") });
          setBusy(true);
          setMsg(null);
          try {
            await api.post("/me/change-password", { current_password: cur, new_password: pw });
            setCur("");
            setPw("");
            setPw2("");
            setMsg({ tone: "success", text: t("account.passwordChanged") });
          } catch (err) {
            setMsg({ tone: "error", text: errorMessage(err) });
          } finally {
            setBusy(false);
          }
        }}
      >
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="cur" className="label">
              {t("account.currentPassword")}
            </label>
            <input id="cur" type="password" className="input" autoComplete="current-password" required value={cur} onChange={(e) => setCur(e.target.value)} />
          </div>
          <div>
            <label htmlFor="new" className="label">
              {t("password.new")}
            </label>
            <input id="new" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} />
          </div>
          <div>
            <label htmlFor="new2" className="label">
              {t("account.repeat")}
            </label>
            <input id="new2" type="password" className="input" autoComplete="new-password" minLength={8} required value={pw2} onChange={(e) => setPw2(e.target.value)} />
          </div>
        </div>
        <p className="text-xs text-fg-muted">{t("account.googleHint")}</p>
        <button className="btn-primary" disabled={busy}>
          {busy ? t("common.saving") : t("account.changePassword")}
        </button>
      </form>
    </Section>
  );
}

export default function AccountPage() {
  const t = useT();
  return (
    <>
      <PageTitle>{t("account.nav.profile")}</PageTitle>
      <ProfileSection />
      <EmailSection />
      <PasswordSection />
      <TwoFactorSection />
    </>
  );
}
