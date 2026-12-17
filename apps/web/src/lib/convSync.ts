// Đồng bộ danh sách hội thoại giữa các tab: BroadcastChannel, dự phòng bằng sự kiện `storage` của localStorage.
// Chỉ gửi id/tiêu đề hội thoại và id người dùng (để tab của tài khoản khác bỏ qua) — không bao giờ gửi token.

import type { ConversationSummary } from "./types";

export type ConvEvent =
  | { type: "created"; conv: ConversationSummary }
  | { type: "renamed"; id: string; title: string }
  | { type: "deleted"; id: string };

type Envelope = { uid: string; ev: ConvEvent; nonce: string };

export const CHANNEL_NAME = "lq-conversations";
export const STORAGE_KEY = "lq:conv-sync";

/** Áp dụng một sự kiện vào danh sách (thuần, dùng cho cả tab gửi và tab nhận). */
export function applyConvEvent(list: ConversationSummary[] | null, ev: ConvEvent): ConversationSummary[] | null {
  if (list === null) return list;
  switch (ev.type) {
    case "created":
      return [ev.conv, ...list.filter((c) => c.id !== ev.conv.id)];
    case "renamed":
      return list.map((c) => (c.id === ev.id ? { ...c, title: ev.title } : c));
    case "deleted":
      return list.filter((c) => c.id !== ev.id);
  }
}

function isConvEvent(v: unknown): v is ConvEvent {
  if (!v || typeof v !== "object") return false;
  const e = v as Record<string, unknown>;
  if (e.type === "created") {
    const c = e.conv as Record<string, unknown> | undefined;
    return !!c && typeof c.id === "string" && typeof c.title === "string" && typeof c.updated_at === "string";
  }
  if (e.type === "renamed") return typeof e.id === "string" && typeof e.title === "string";
  if (e.type === "deleted") return typeof e.id === "string";
  return false;
}

/** Chỉ giữ các trường cần thiết: dù nơi gọi truyền gì vào, thông điệp không mang thêm dữ liệu nào khác. */
function sanitize(ev: ConvEvent): ConvEvent {
  switch (ev.type) {
    case "created":
      return { type: "created", conv: { id: ev.conv.id, title: ev.conv.title, updated_at: ev.conv.updated_at } };
    case "renamed":
      return { type: "renamed", id: ev.id, title: ev.title };
    case "deleted":
      return { type: "deleted", id: ev.id };
  }
}

type ChannelLike = {
  postMessage(m: unknown): void;
  close(): void;
  onmessage: ((e: MessageEvent) => void) | null;
};
type StorageLike = Pick<Storage, "setItem" | "removeItem">;
type WindowLike = Pick<Window, "addEventListener" | "removeEventListener">;

export type ConvSyncDeps = {
  /** Tạo BroadcastChannel; trả null/undefined để dùng dự phòng localStorage. */
  createChannel?: ((name: string) => ChannelLike) | null;
  storage?: StorageLike | null;
  target?: WindowLike | null;
};

export type ConvSync = { publish(ev: ConvEvent): void; close(): void };

function defaultDeps(): Required<ConvSyncDeps> {
  const hasWindow = typeof window !== "undefined";
  return {
    createChannel: typeof BroadcastChannel !== "undefined" ? (n) => new BroadcastChannel(n) : null,
    storage: hasWindow ? safeLocalStorage() : null,
    target: hasWindow ? window : null,
  };
}

function safeLocalStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/**
 * Mở kênh đồng bộ cho người dùng `uid`. `onEvent` chỉ nhận sự kiện từ tab KHÁC của cùng người dùng.
 */
export function createConvSync(uid: string, onEvent: (ev: ConvEvent) => void, deps: ConvSyncDeps = {}): ConvSync {
  const d = { ...defaultDeps(), ...deps };
  const sent = new Set<string>();

  const receive = (raw: unknown) => {
    if (!raw || typeof raw !== "object") return;
    const env = raw as Partial<Envelope>;
    if (env.uid !== uid || typeof env.nonce !== "string" || sent.has(env.nonce)) return;
    if (isConvEvent(env.ev)) onEvent(sanitize(env.ev));
  };

  let channel: ChannelLike | null = null;
  if (d.createChannel) {
    try {
      channel = d.createChannel(CHANNEL_NAME);
      channel.onmessage = (e) => receive(e.data);
    } catch {
      channel = null;
    }
  }

  const onStorage = (e: Event) => {
    const se = e as StorageEvent;
    if (se.key !== STORAGE_KEY || !se.newValue) return;
    try {
      receive(JSON.parse(se.newValue));
    } catch {
      /* bỏ qua dữ liệu hỏng */
    }
  };
  if (!channel && d.target) d.target.addEventListener("storage", onStorage);

  return {
    publish(ev) {
      const nonce = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
      sent.add(nonce);
      const env: Envelope = { uid, ev: sanitize(ev), nonce };
      if (channel) {
        channel.postMessage(env);
        return;
      }
      if (!d.storage) return;
      try {
        // Ghi rồi xóa ngay: các tab khác nhận sự kiện `storage`, không để lại dữ liệu trong localStorage.
        d.storage.setItem(STORAGE_KEY, JSON.stringify(env));
        d.storage.removeItem(STORAGE_KEY);
      } catch {
        /* storage bị chặn (chế độ riêng tư): bỏ qua */
      }
    },
    close() {
      channel?.close();
      if (!channel && d.target) d.target.removeEventListener("storage", onStorage);
    },
  };
}
