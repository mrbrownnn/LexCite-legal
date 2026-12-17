"use client";

import { useT } from "@/lib/i18n/I18nProvider";

export function AuthCard({ title, subtitle, children }: { title: string; subtitle?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="mx-auto flex w-full max-w-md flex-col px-4 py-12 md:py-16">
      <div className="card p-6 shadow-sm md:p-8">
        <h1 className="text-xl font-semibold">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-fg-muted">{subtitle}</p>}
        <div className="mt-6">{children}</div>
      </div>
    </div>
  );
}

export function GoogleButton({ next }: { next: string }) {
  const t = useT();
  return (
    <a href={`/api/v1/auth/google/start?next=${encodeURIComponent(next)}`} className="btn-secondary w-full py-2.5">
      <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden>
        <path fill="#4285F4" d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5a5.6 5.6 0 0 1-2.4 3.6v3h3.9c2.3-2.1 3.5-5.2 3.5-8.8z" />
        <path fill="#34A853" d="M12 24c3.2 0 6-1.1 8-2.9l-3.9-3c-1.1.7-2.5 1.2-4.1 1.2-3.1 0-5.8-2.1-6.7-5H1.3v3.1A12 12 0 0 0 12 24z" />
        <path fill="#FBBC05" d="M5.3 14.3a7.2 7.2 0 0 1 0-4.6V6.6H1.3a12 12 0 0 0 0 10.8l4-3.1z" />
        <path fill="#EA4335" d="M12 4.8c1.8 0 3.3.6 4.6 1.8l3.4-3.4A12 12 0 0 0 1.3 6.6l4 3.1c.9-2.9 3.6-4.9 6.7-4.9z" />
      </svg>
      {t("auth.google")}
    </a>
  );
}

export function Divider() {
  const t = useT();
  return (
    <div className="my-5 flex items-center gap-3 text-xs text-fg-muted" role="separator">
      <span className="h-px flex-1 bg-line" />
      {t("common.or")}
      <span className="h-px flex-1 bg-line" />
    </div>
  );
}
