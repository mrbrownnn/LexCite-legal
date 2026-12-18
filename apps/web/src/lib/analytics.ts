// Đo lường tối giản, tự vận hành: không bên thứ ba, không cookie, không định danh người dùng/trình duyệt.
// Sự kiện gửi tới POST /api/v1/events (máy chủ ghi trễ qua Redis stream). Tôn trọng Do Not Track / Global
// Privacy Control: bật một trong hai thì không gửi gì.

import { API_PREFIX } from "./api";

export type EventName = "landing_view" | "cta_click" | "guest_question" | "signup_start";
export type EventProps = Record<string, string | number | boolean>;

export type AnalyticsEvent = { name: EventName; path: string; locale: string; props: EventProps };

type NavLike = { doNotTrack?: string | null; globalPrivacyControl?: boolean } | undefined;

export function trackingAllowed(nav: NavLike, win?: { doNotTrack?: string | null }): boolean {
  if (!nav) return false;
  if (nav.globalPrivacyControl === true) return false;
  const dnt = nav.doNotTrack ?? win?.doNotTrack;
  return dnt !== "1" && dnt !== "yes";
}

const PROP_KEY = /^[a-z][a-z0-9_]{0,31}$/;

/** Dựng payload hợp lệ với API: chỉ đường dẫn (bỏ query/fragment), tối đa 8 thuộc tính ngắn. */
export function buildEvent(name: EventName, props: EventProps = {}, loc?: { pathname: string }, locale = ""): AnalyticsEvent {
  const clean: EventProps = {};
  for (const [k, v] of Object.entries(props)) {
    if (Object.keys(clean).length >= 8) break;
    if (!PROP_KEY.test(k)) continue;
    clean[k] = typeof v === "string" ? v.slice(0, 64) : v;
  }
  const path = (loc?.pathname || "/").split("?")[0].split("#")[0].slice(0, 200) || "/";
  return { name, path, locale: locale === "vi" || locale === "en" ? locale : "", props: clean };
}

/** Gửi sự kiện (không chặn, không ném lỗi). */
export function track(name: EventName, props: EventProps = {}): void {
  if (typeof window === "undefined") return;
  const nav = window.navigator as Navigator & { globalPrivacyControl?: boolean };
  if (!trackingAllowed(nav, window as unknown as { doNotTrack?: string | null })) return;
  const body = JSON.stringify(buildEvent(name, props, window.location, document.documentElement.lang));
  // fetch keepalive (không dùng sendBeacon vì nó luôn gửi kèm cookie): vẫn gửi được khi trang chuyển đi.
  try {
    void fetch(`${API_PREFIX}/events`, {
      method: "POST",
      body,
      keepalive: true,
      credentials: "omit",
      headers: { "Content-Type": "application/json" },
    }).catch(() => undefined);
  } catch {
    /* bỏ qua */
  }
}
