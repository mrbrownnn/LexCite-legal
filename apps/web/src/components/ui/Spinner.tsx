import { Loader2 } from "lucide-react";

export function Spinner({ label = "Đang tải…", className = "" }: { label?: string; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 text-sm text-fg-muted ${className}`} role="status">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
      <span>{label}</span>
    </span>
  );
}
