// Phiên dùng thử không cần đăng ký: token khách (ký HMAC, không phải JWT, không có dữ liệu cá nhân) lưu ở
// localStorage để giữ hội thoại khi tải lại trang. Đăng ký/đăng nhập gửi kèm token để giữ lại hội thoại.

import { api } from "./api";

const KEY = "lq_guest";

export type GuestSession = {
  guest_token: string;
  expires_at: string;
  questions_per_day: number;
  remaining: number;
};

export type GuestUsage = { questions_per_day: number; used: number; remaining: number };

type Stored = { token: string; expiresAt: string; convId?: string | null };

function read(): Stored | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return null;
    const s = JSON.parse(raw) as Stored;
    if (!s.token || Date.parse(s.expiresAt) < Date.now()) {
      window.localStorage.removeItem(KEY);
      return null;
    }
    return s;
  } catch {
    return null;
  }
}

function write(s: Stored | null): void {
  if (typeof window === "undefined") return;
  if (s) window.localStorage.setItem(KEY, JSON.stringify(s));
  else window.localStorage.removeItem(KEY);
}

export function guestToken(): string | null {
  return read()?.token ?? null;
}

export function guestConversationId(): string | null {
  return read()?.convId ?? null;
}

export function rememberGuestConversation(convId: string | null): void {
  const s = read();
  if (s) write({ ...s, convId });
}

export function clearGuest(): void {
  write(null);
}

/** Token đang có hoặc tạo phiên mới. */
export async function ensureGuest(): Promise<{ token: string; usage: GuestUsage | null }> {
  const s = read();
  if (s) return { token: s.token, usage: null };
  const g = await api.post<GuestSession>("/guest/session", undefined, { auth: false });
  write({ token: g.guest_token, expiresAt: g.expires_at, convId: null });
  return {
    token: g.guest_token,
    usage: { questions_per_day: g.questions_per_day, used: g.questions_per_day - g.remaining, remaining: g.remaining },
  };
}

/** Header cho mọi lời gọi /guest/*. */
export function guestHeaders(): Record<string, string> {
  const t = guestToken();
  return t ? { "X-Guest-Token": t } : {};
}

/** Trường thêm vào body đăng ký/đăng nhập để máy chủ giữ lại hội thoại dùng thử. */
export function guestClaimField(): { guest_token?: string } {
  const t = guestToken();
  return t ? { guest_token: t } : {};
}

/** Đích sau khi đăng ký/đăng nhập từ phiên dùng thử: mở lại đúng hội thoại. */
export function guestNext(fallback: string): string {
  const id = guestConversationId();
  return id ? `/chat/${id}` : fallback;
}
