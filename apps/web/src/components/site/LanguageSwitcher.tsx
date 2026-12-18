"use client";

import { Languages } from "lucide-react";
import { usePathname } from "next/navigation";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { type Locale, LOCALE_NAMES, LOCALES } from "@/lib/i18n/core";
import { localeHome } from "@/lib/landing";

/** Chọn ngôn ngữ giao diện. Đã đăng nhập: lưu vào hồ sơ; luôn ghi cookie lq_locale. */
export function LanguageSwitcher({ className = "", compact = false }: { className?: string; compact?: boolean }) {
  const { locale, setLocale, switching, t } = useI18n();
  const pathname = usePathname();
  // Trang chủ có URL riêng cho mỗi ngôn ngữ (/ và /en): đổi ngôn ngữ thì tải hẳn đúng URL đó (tránh router cache
  // giữ bản render của ngôn ngữ cũ).
  const change = async (next: Locale) => {
    await setLocale(next);
    if (pathname === "/" || pathname === "/en") window.location.assign(localeHome(next));
  };
  return (
    <label className={`inline-flex items-center gap-1.5 text-sm ${className}`}>
      <Languages className="h-4 w-4 text-fg-muted" aria-hidden />
      <span className="sr-only">{t("common.language")}</span>
      <select
        className="rounded-md border border-line bg-surface px-1.5 py-1 text-sm"
        value={locale}
        disabled={switching}
        onChange={(e) => void change(e.target.value as Locale)}
        data-testid="language-switcher"
        aria-label={t("common.language")}
      >
        {LOCALES.map((l) => (
          <option key={l} value={l} lang={l}>
            {compact ? l.toUpperCase() : LOCALE_NAMES[l]}
          </option>
        ))}
      </select>
    </label>
  );
}
