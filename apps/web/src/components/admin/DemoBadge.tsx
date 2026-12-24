"use client";

import { FlaskConical } from "lucide-react";
import { useT } from "@/lib/i18n/I18nProvider";

/** Nhãn "Demo data" khi API báo số liệu là dữ liệu mẫu (Settings.DEMO_DATA, mặc định bật khi ENV=dev). */
export function DemoBadge({ show }: { show?: boolean }) {
  const t = useT();
  if (!show) return null;
  return (
    <span
      className="badge bg-amber-100 align-middle text-amber-900 dark:bg-amber-900/50 dark:text-amber-100"
      title={t("admin.demoDataHint")}
    >
      <FlaskConical className="h-3 w-3" aria-hidden />
      {t("admin.demoData")}
      <span className="sr-only">: {t("admin.demoDataHint")}</span>
    </span>
  );
}
