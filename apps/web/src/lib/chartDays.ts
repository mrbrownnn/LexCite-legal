// Chuỗi ngày liên tục cho biểu đồ quản trị: API chỉ trả những ngày có dữ liệu, biểu đồ cần đủ mọi ngày trong kỳ
// (ngày không có dữ liệu = 0). Ngày tính theo giờ Việt Nam, giống câu SQL (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh').

export type DayPoint = { x: string; y: number };

const DAY_MS = 86_400_000;

export function todayVN(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh" }).format(now);
}

function toUTC(day: string): number {
  const [y, m, d] = day.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
}

function fromUTC(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

/** `days` ngày liên tục kết thúc ở `end` (mặc định: hôm nay giờ VN, hoặc ngày dữ liệu muộn hơn nếu có). */
export function fillDays(points: readonly DayPoint[], days: number, end?: string): DayPoint[] {
  const sums = new Map<string, number>();
  for (const p of points) sums.set(p.x, (sums.get(p.x) ?? 0) + p.y);
  const latest = [...sums.keys()].sort().at(-1);
  const last = end ?? (latest && latest > todayVN() ? latest : todayVN());
  const endMs = toUTC(last);
  const out: DayPoint[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const x = fromUTC(endMs - i * DAY_MS);
    out.push({ x, y: sums.get(x) ?? 0 });
  }
  return out;
}

/** Vị trí các nhãn trục X: luôn có ngày đầu và ngày cuối, cách đều nhau, tối đa `max` nhãn. */
export function tickIndexes(n: number, max = 6): number[] {
  if (n <= 0) return [];
  if (n <= max) return [...Array(n).keys()];
  const k = Math.max(2, max);
  return [...new Set(Array.from({ length: k }, (_, i) => Math.round((i * (n - 1)) / (k - 1))))];
}
