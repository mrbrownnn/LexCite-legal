import { formatNumber, type Locale, type Translator } from "./i18n/core";

/** Tên gói theo ngôn ngữ giao diện (id lạ: hiện nguyên id). */
export function planName(t: Translator, id: string | null | undefined): string {
  switch (id) {
    case "free":
      return t("plan.free.name");
    case "pro":
      return t("plan.pro.name");
    case "business":
      return t("plan.business.name");
    default:
      return id ?? "—";
  }
}

/** null/undefined = không giới hạn. */
export function formatLimit(t: Translator, locale: Locale, n: number | null | undefined): string {
  if (n === null || n === undefined) return t("common.unlimited");
  return formatNumber(locale, n);
}
