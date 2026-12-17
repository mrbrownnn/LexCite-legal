"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/components/auth/AuthProvider";
import { useT } from "@/lib/i18n/I18nProvider";
import type { PlainKey } from "@/lib/i18n/core";

const ITEMS: { href: string; label: PlainKey; business?: boolean }[] = [
  { href: "/account", label: "account.nav.profile" },
  { href: "/account/sessions", label: "account.nav.sessions" },
  { href: "/account/usage", label: "account.nav.usage" },
  { href: "/account/billing", label: "account.nav.billing" },
  { href: "/account/documents", label: "account.nav.documents" },
  { href: "/account/watches", label: "watches.title" },
  { href: "/account/org", label: "account.nav.org", business: true },
  { href: "/account/api-keys", label: "plan.row.apiKeys", business: true },
  { href: "/account/danger", label: "account.danger.title" },
];

export function AccountNav() {
  const pathname = usePathname();
  const { me } = useAuth();
  const t = useT();
  return (
    <nav aria-label={t("account.nav.label")} className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
      <ul className="flex gap-1 md:flex-col">
        {ITEMS.map((i) => {
          const active = pathname === i.href;
          return (
            <li key={i.href} className="shrink-0">
              <Link
                href={i.href}
                aria-current={active ? "page" : undefined}
                className={`block rounded-lg px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-brand ${
                  active ? "bg-surface-3 font-medium" : "text-fg-muted hover:bg-surface-2 hover:text-fg"
                }`}
              >
                {t(i.label)}
                {i.business && me && me.org.plan !== "business" && (
                  <span className="ml-1.5 text-[10px] uppercase tracking-wide text-brand">{t("plan.business.name")}</span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function Section({ title, description, children }: { title: string; description?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="card p-5 md:p-6">
      <h2 className="text-base font-semibold">{title}</h2>
      {description && <p className="mt-1 text-sm text-fg-muted">{description}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

export function PageTitle({ children, sub }: { children: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-semibold">{children}</h1>
      {sub && <p className="mt-1 text-sm text-fg-muted">{sub}</p>}
    </div>
  );
}
