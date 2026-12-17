import { AlertTriangle } from "lucide-react";
import { getServerI18n } from "@/lib/i18n/server";
import { rich } from "@/lib/i18n/rich";

export async function DraftNotice() {
  const { t } = await getServerI18n();
  return (
    <div className="mb-8 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100" role="note">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <p>{rich(t("legal.draftNotice"), { b: (c) => <strong>{c}</strong> })}</p>
    </div>
  );
}
