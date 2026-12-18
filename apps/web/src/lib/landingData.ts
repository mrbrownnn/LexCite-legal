// Phía server: dữ liệu cho trang chủ từ API nội bộ (timeout ngắn, lỗi thì dùng dự phòng -> trang luôn render).
import { FALLBACK_PLANS } from "./plans";
import { type CorpusMeta, parseCorpusMeta } from "./landing";
import type { Plan } from "./types";

const API = (process.env.API_INTERNAL_URL || "http://localhost:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 1500;

async function getJson(path: string): Promise<unknown> {
  const res = await fetch(`${API}/api/v1${path}`, {
    next: { revalidate: 300 },
    signal: AbortSignal.timeout(TIMEOUT_MS),
    headers: { Accept: "application/json" },
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function loadCorpusMeta(): Promise<CorpusMeta | null> {
  try {
    return parseCorpusMeta(await getJson("/corpus/meta"));
  } catch {
    return null;
  }
}

export async function loadPlans(): Promise<{ plans: Plan[]; fallback: boolean }> {
  try {
    const data = await getJson("/plans");
    if (Array.isArray(data) && data.length) return { plans: data as Plan[], fallback: false };
  } catch {
    /* dùng bảng giá dự phòng */
  }
  return { plans: FALLBACK_PLANS, fallback: true };
}
