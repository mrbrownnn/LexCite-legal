"use client";

import Link from "next/link";
import { Scale } from "lucide-react";
import { useT } from "@/lib/i18n/I18nProvider";

export function Logo({ href = "/" }: { href?: string }) {
  const t = useT();
  return (
    <Link href={href} className="inline-flex items-center gap-2 font-semibold text-fg focus-visible:outline-2 focus-visible:outline-brand">
      <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-brand text-brand-fg">
        <Scale className="h-4 w-4" aria-hidden />
      </span>
      <span>{t("brand.name")}</span>
    </Link>
  );
}
