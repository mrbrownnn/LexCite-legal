"use client";

import { CircleCheck, CircleAlert, CircleX, CircleHelp } from "lucide-react";
import type { Source } from "@/lib/types";
import { VALIDITY_LABELS, validityCode, validityTone } from "@/lib/validity";
import { useT } from "@/lib/i18n/I18nProvider";

const STYLES = {
  valid: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200",
  amended: "bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-200",
  expired: "bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-200",
  unknown: "bg-surface-3 text-fg-muted",
};
const ICONS = { valid: CircleCheck, amended: CircleAlert, expired: CircleX, unknown: CircleHelp };

/** Nhãn lấy từ bản dịch theo mã hiệu lực; chi tiết (văn bản sửa đổi, ngày hết hạn) nằm trong tooltip. */
export function ValidityBadge({ source }: { source: Pick<Source, "validity" | "validity_code"> }) {
  const t = useT();
  const code = validityCode(source);
  const tone = validityTone(code);
  const Icon = ICONS[tone];
  const label = code ? t(VALIDITY_LABELS[code]) : t("validity.unknown");
  return (
    <span className={`badge ${STYLES[tone]}`} title={source.validity || label} data-validity={code ?? "unknown"}>
      <Icon className="h-3 w-3 shrink-0" aria-hidden />
      <span className="line-clamp-1">{label}</span>
    </span>
  );
}
