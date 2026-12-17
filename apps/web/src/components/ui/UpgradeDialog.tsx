"use client";

import Link from "next/link";
import { Sparkles } from "lucide-react";
import { Modal } from "./Modal";
import { useT } from "@/lib/i18n/I18nProvider";
import type { PlainKey } from "@/lib/i18n/core";

const FEATURE_LABELS: Record<string, PlainKey> = {
  export: "upgrade.feature.export",
  watch_provisions: "upgrade.feature.watch",
  private_docs: "upgrade.feature.privateDocs",
  api_keys: "plan.row.apiKeys",
  members: "upgrade.feature.members",
  questions_per_day: "upgrade.feature.questions",
};

export function UpgradeDialog({
  open,
  onClose,
  feature,
  message,
}: {
  open: boolean;
  onClose: () => void;
  feature?: string | null;
  message?: string | null;
}) {
  const t = useT();
  const key = feature ? FEATURE_LABELS[feature] : undefined;
  const label = key ? t(key) : feature || null;
  return (
    <Modal open={open} onClose={onClose} title={t("upgrade.title")}>
      <div className="space-y-3 text-sm">
        <div className="flex items-center gap-2 rounded-lg bg-brand-soft px-3 py-2 text-fg">
          <Sparkles className="h-4 w-4 text-brand" aria-hidden />
          <span>{label ? t("upgrade.featureIn", { feature: label }) : t("upgrade.generic")}</span>
        </div>
        {message && <p className="text-fg-muted">{message}</p>}
        <div className="flex justify-end gap-2 pt-1">
          <button className="btn-ghost" onClick={onClose}>
            {t("upgrade.later")}
          </button>
          <Link href="/pricing" className="btn-primary" onClick={onClose}>
            {t("common.seePlans")}
          </Link>
        </div>
      </div>
    </Modal>
  );
}
