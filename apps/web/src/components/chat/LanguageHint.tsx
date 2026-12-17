"use client";

import { useMemo, useState } from "react";
import { Languages, X } from "lucide-react";
import { createTranslator, isLocale, SEED_MESSAGES, type Locale } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";

/**
 * Gợi ý đổi ngôn ngữ khi người dùng hỏi bằng ngôn ngữ khác giao diện.
 * Lời gợi ý viết bằng chính ngôn ngữ của câu hỏi (từ bản dịch đóng gói) để người dùng đọc được.
 */
export function LanguageHint({ detected }: { detected: string | null | undefined }) {
  const { locale, setLocale, switching } = useI18n();
  const [dismissed, setDismissed] = useState<string | null>(null);
  const target: Locale | null = isLocale(detected) && detected !== locale ? detected : null;
  const tt = useMemo(() => (target ? createTranslator(target, SEED_MESSAGES[target], { strict: false }) : null), [target]);
  if (!target || !tt || dismissed === target) return null;
  return (
    <div
      className="flex items-center gap-2 rounded-lg border border-line bg-surface-2 px-3 py-2 text-sm"
      role="status"
      lang={target}
      data-testid="language-hint"
    >
      <Languages className="h-4 w-4 shrink-0 text-brand" aria-hidden />
      <span className="flex-1">{tt("chat.langHint")}</span>
      <button className="btn-secondary px-3 py-1 text-sm" disabled={switching} onClick={() => void setLocale(target)}>
        {tt("chat.langHintSwitch")}
      </button>
      <button className="btn-icon" aria-label={tt("common.close")} onClick={() => setDismissed(target)}>
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
