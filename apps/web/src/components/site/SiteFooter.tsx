"use client";

import Link from "next/link";
import { useT } from "@/lib/i18n/I18nProvider";
import { LanguageSwitcher } from "./LanguageSwitcher";

export function SiteFooter() {
  const t = useT();
  return (
    <footer className="mt-auto border-t border-line bg-surface-2">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 text-sm text-fg-muted md:flex-row md:items-center md:justify-between">
        <p>{t("footer.copyright", { year: new Date().getFullYear() })}</p>
        <nav aria-label={t("footer.navLabel")} className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Link href="/pricing" className="hover:text-fg">{t("nav.pricing")}</Link>
          <Link href="/faq" className="hover:text-fg">{t("nav.faq")}</Link>
          <Link href="/status" className="hover:text-fg">{t("footer.status")}</Link>
          <Link href="/terms" className="hover:text-fg">{t("footer.terms")}</Link>
          <Link href="/privacy" className="hover:text-fg">{t("footer.privacy")}</Link>
          <Link href="/security" className="hover:text-fg">{t("footer.security")}</Link>
          <LanguageSwitcher />
        </nav>
      </div>
    </footer>
  );
}
