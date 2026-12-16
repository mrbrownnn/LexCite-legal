import { CircleCheck, CircleAlert, CircleX, CircleHelp } from "lucide-react";
import { validityTone } from "@/lib/validity";

const STYLES = {
  valid: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200",
  amended: "bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-200",
  expired: "bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-200",
  unknown: "bg-surface-3 text-fg-muted",
};
const ICONS = { valid: CircleCheck, amended: CircleAlert, expired: CircleX, unknown: CircleHelp };

export function ValidityBadge({ validity }: { validity: string }) {
  const tone = validityTone(validity);
  const Icon = ICONS[tone];
  const label = tone === "valid" ? "Còn hiệu lực" : validity || "Chưa rõ hiệu lực";
  return (
    <span className={`badge ${STYLES[tone]}`} title={validity}>
      <Icon className="h-3 w-3 shrink-0" aria-hidden />
      <span className="line-clamp-1">{label}</span>
    </span>
  );
}
