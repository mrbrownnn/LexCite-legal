export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("vi-VN", withTime ? { dateStyle: "short", timeStyle: "short" } : { dateStyle: "medium" });
}

export function formatVnd(n: number): string {
  return n === 0 ? "0 ₫" : new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(n);
}

export function formatUsd(n: number, digits = 2): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: digits, minimumFractionDigits: digits }).format(n);
}

export function formatLimit(n: number | null | undefined, unit = ""): string {
  if (n === null || n === undefined) return "Không giới hạn";
  return `${n.toLocaleString("vi-VN")}${unit}`;
}

export const PLAN_NAMES: Record<string, string> = { free: "Miễn phí", pro: "Pro", business: "Business" };
