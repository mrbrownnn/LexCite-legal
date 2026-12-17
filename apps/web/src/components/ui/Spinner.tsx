"use client";

import { Loader2 } from "lucide-react";
import { useT } from "@/lib/i18n/I18nProvider";

export function Spinner({ label, className = "" }: { label?: string; className?: string }) {
  const t = useT();
  return (
    <span className={`inline-flex items-center gap-2 text-sm text-fg-muted ${className}`} role="status">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
      <span>{label ?? t("common.loading")}</span>
    </span>
  );
}
