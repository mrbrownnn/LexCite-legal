"use client";

import Link from "next/link";
import { Gauge } from "lucide-react";
import type { MeResponse } from "@/lib/types";
import { useT } from "@/lib/i18n/I18nProvider";

/** Hiện khi đã dùng >= 80% lượt hỏi trong ngày. */
export function QuotaBanner({ me }: { me: MeResponse | null }) {
  const t = useT();
  const used = me?.usage.questions_today ?? 0;
  const limit = me?.usage.questions_per_day ?? me?.entitlements.questions_per_day ?? null;
  if (!me || !limit || used / limit < 0.8) return null;
  const out = used >= limit;
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm ${
        out
          ? "border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950/40 dark:text-red-100"
          : "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-100"
      }`}
      role="status"
    >
      <span className="flex items-center gap-2">
        <Gauge className="h-4 w-4" aria-hidden />
        {out
          ? t("quota.exhausted", { limit })
          : t("quota.used", { used, limit })}
      </span>
      <Link href="/pricing" className="btn-primary px-3 py-1 text-xs">
        {t("quota.upgrade")}
      </Link>
    </div>
  );
}
