"use client";

import Link from "next/link";
import { useState } from "react";
import { Menu, X } from "lucide-react";
import { Logo } from "./Logo";
import { useAuth } from "@/components/auth/AuthProvider";
import { useT } from "@/lib/i18n/I18nProvider";
import type { PlainKey } from "@/lib/i18n/core";
import { LanguageSwitcher } from "./LanguageSwitcher";

const NAV: { href: string; label: PlainKey }[] = [
  { href: "/#cach-hoat-dong", label: "nav.howItWorks" },
  { href: "/pricing", label: "nav.pricing" },
  { href: "/faq", label: "nav.faq" },
];

export function SiteHeader() {
  const { status, user } = useAuth();
  const t = useT();
  const [open, setOpen] = useState(false);
  const authed = status === "authenticated";
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4">
        <Logo />
        <nav aria-label={t("nav.mainLabel")} className="hidden items-center gap-1 md:flex">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className="btn-ghost">
              {t(n.label)}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          <LanguageSwitcher compact />
          {authed ? (
            <>
              {user?.is_admin && (
                <Link href="/admin" className="btn-ghost">
                  {t("nav.admin")}
                </Link>
              )}
              <Link href="/account" className="btn-ghost">
                {t("nav.account")}
              </Link>
              <Link href="/chat" className="btn-primary">
                {t("nav.openChat")}
              </Link>
            </>
          ) : (
            <>
              <Link href="/login" className="btn-ghost">
                {t("nav.login")}
              </Link>
              <Link href="/try" className="btn-primary">
                {t("landing.ask.submit")}
              </Link>
            </>
          )}
        </div>
        <button
          className="btn-icon md:hidden"
          aria-label={open ? t("nav.closeMenu") : t("nav.openMenu")}
          aria-expanded={open}
          aria-controls="mobile-nav"
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label={t("nav.mobileLabel")} className="border-t border-line px-4 py-3 md:hidden">
          <ul className="flex flex-col gap-1" onClick={() => setOpen(false)}>
            {NAV.map((n) => (
              <li key={n.href}>
                <Link href={n.href} className="btn-ghost w-full justify-start">
                  {t(n.label)}
                </Link>
              </li>
            ))}
            {authed ? (
              <>
                <li>
                  <Link href="/account" className="btn-ghost w-full justify-start">
                    {t("nav.account")}
                  </Link>
                </li>
                <li>
                  <Link href="/chat" className="btn-primary w-full">
                    {t("nav.openChat")}
                  </Link>
                </li>
              </>
            ) : (
              <>
                <li>
                  <Link href="/login" className="btn-ghost w-full justify-start">
                    {t("nav.login")}
                  </Link>
                </li>
                <li>
                  <Link href="/try" className="btn-primary w-full">
                    {t("landing.ask.submit")}
                  </Link>
                </li>
              </>
            )}
            <li className="pt-2">
              <LanguageSwitcher />
            </li>
          </ul>
        </nav>
      )}
    </header>
  );
}
