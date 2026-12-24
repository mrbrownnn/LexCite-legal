"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage, toApiError } from "@/lib/api";
import { readSSEStream, type ChatStreamEvent } from "@/lib/sse";
import type { Conversation, FinalEvent, Message, Source, Understanding } from "@/lib/types";
import { useT } from "@/lib/i18n/I18nProvider";

export type ChatMessage = {
  key: string;
  id: string | null;
  role: "user" | "assistant";
  content: string;
  payload: FinalEvent | null;
  feedback: -1 | 1 | null;
  sources: Source[];
  streaming?: boolean;
  phase?: "thinking" | "searching" | "writing";
  understanding?: Understanding | null;
  error?: string | null;
  stopped?: boolean;
};

export type SendOptions = {
  content: string;
  editMessageId?: string;
  regenerate?: boolean;
  asOfDate?: string | null;
};

export type ChatNotice =
  | { kind: "upgrade"; feature: string | null; message: string }
  | { kind: "quota"; message: string; resetAt: string | null }
  | { kind: "error"; message: string };

let keySeq = 0;
const newKey = () => `m${Date.now().toString(36)}-${++keySeq}`;

export function fromServerMessage(m: Message): ChatMessage {
  return {
    key: m.id,
    id: m.id,
    role: m.role,
    content: m.role === "assistant" && m.payload?.answer ? m.payload.answer : m.content,
    payload: m.payload,
    feedback: m.feedback,
    sources: m.payload?.sources ?? [],
  };
}

type Callbacks = {
  /** Gọi khi hội thoại mới được tạo (để cập nhật URL + danh sách). */
  onCreated?: (c: { id: string; title: string; updated_at: string }) => void;
  /** Gọi khi một câu trả lời kết thúc (để làm mới hạn mức, danh sách). */
  onFinished?: () => void;
  /** Gọi khi sự kiện `sources` tới. */
  onSources?: (messageKey: string, sources: Source[]) => void;
};

/** Đường gọi API của hội thoại: mặc định người dùng đăng nhập; khách dùng thử: prefix "/guest" + X-Guest-Token. */
export type ChatTransport = {
  prefix: string;
  auth: boolean;
  headers?: () => Record<string, string>;
};

const USER_TRANSPORT: ChatTransport = { prefix: "", auth: true };

export function useChat(routeId: string | null, cb: Callbacks, transport: ChatTransport = USER_TRANSPORT) {
  const tRef = useRef(transport);
  useEffect(() => {
    tRef.current = transport;
  });
  const [convId, setConvId] = useState<string | null>(routeId);
  const [title, setTitle] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  // Mở thẳng /chat/<id>: coi như đang tải ngay từ lần render đầu (không nháy màn hình trống,
  // và ChatApp chỉ quyết định mở bảng nguồn sau khi tin nhắn đã tải xong).
  const [loading, setLoading] = useState(!!routeId);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [rateLimitUntil, setRateLimitUntil] = useState<number | null>(null);
  const [notice, setNotice] = useState<ChatNotice | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const t = useT();
  const i18nRef = useRef({ t });
  useEffect(() => {
    i18nRef.current = { t };
  });
  const convIdRef = useRef<string | null>(routeId);
  // id của hội thoại mà dữ liệu đang hiển thị thuộc về (đã tải hoặc vừa tạo)
  const loadedIdRef = useRef<string | null | undefined>(undefined);
  const cbRef = useRef(cb);
  const messagesRef = useRef<ChatMessage[]>([]);
  useEffect(() => {
    cbRef.current = cb;
  });
  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  const patch = useCallback((key: string, fn: (m: ChatMessage) => ChatMessage) => {
    setMessages((ms) => ms.map((m) => (m.key === key ? fn(m) : m)));
  }, []);

  // Tải hội thoại khi URL đổi sang id khác với hội thoại đang mở
  useEffect(() => {
    if (routeId === loadedIdRef.current) return;
    loadedIdRef.current = routeId;
    abortRef.current?.abort();
    convIdRef.current = routeId;
    setConvId(routeId);
    setLoadError(null);
    setNotice(null);
    if (!routeId) {
      setMessages([]);
      setTitle("");
      return;
    }
    let cancelled = false;
    let done = false;
    setLoading(true);
    setMessages([]);
    const t = tRef.current;
    api
      .get<Conversation>(`${t.prefix}/conversations/${routeId}`, { auth: t.auth, headers: t.headers?.() })
      .then((c) => {
        if (cancelled) return;
        setTitle(c.title);
        setMessages(c.messages.map(fromServerMessage));
      })
      .catch((e) => {
        if (cancelled) return;
        setLoadError(
          e instanceof ApiError && e.status === 404
            ? i18nRef.current.t("chat.notFound")
            : errorMessage(e),
        );
      })
      .finally(() => {
        done = true;
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
      if (!done && loadedIdRef.current === routeId) loadedIdRef.current = undefined;
    };
  }, [routeId]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  /**
   * Gửi câu hỏi. Trả về true nếu máy chủ đã nhận (luồng bắt đầu), false nếu bị từ chối
   * (để ô soạn thảo giữ lại nội dung).
   */
  const send = useCallback(
    async (opts: SendOptions): Promise<boolean> => {
      const content = opts.content.trim();
      if (!opts.regenerate && !content) return false;
      if (abortRef.current) return false; // đang có luồng
      setNotice(null);

      const ctrl = new AbortController();
      abortRef.current = ctrl;
      setStreaming(true);

      // Tạo hội thoại nếu chưa có
      let id = convIdRef.current;
      if (!id) {
        try {
          const t = tRef.current;
          const c = await api.post<{ id: string; title: string; updated_at: string }>(
            `${t.prefix}/conversations`,
            { title: content.slice(0, 80) },
            { auth: t.auth, headers: t.headers?.() },
          );
          id = c.id;
          convIdRef.current = c.id;
          loadedIdRef.current = c.id;
          setConvId(c.id);
          setTitle(c.title || content.slice(0, 80));
          cbRef.current.onCreated?.(c);
        } catch (e) {
          abortRef.current = null;
          setStreaming(false);
          setNotice({ kind: "error", message: errorMessage(e) });
          return false;
        }
      }

      // Cập nhật lạc quan
      const userKey = newKey();
      const asstKey = newKey();
      const snapshot = messagesRef.current;
      let base = snapshot;
      if (opts.editMessageId) {
        const idx = snapshot.findIndex((m) => m.id === opts.editMessageId);
        if (idx >= 0) base = snapshot.slice(0, idx);
      } else if (opts.regenerate) {
        let lastUser = -1;
        for (let i = snapshot.length - 1; i >= 0; i--)
          if (snapshot[i].role === "user") {
            lastUser = i;
            break;
          }
        base = lastUser >= 0 ? snapshot.slice(0, lastUser + 1) : snapshot;
      }
      const next = [...base];
      if (!opts.regenerate) {
        next.push({ key: userKey, id: null, role: "user", content, payload: null, feedback: null, sources: [] });
      }
      next.push({
        key: asstKey,
        id: null,
        role: "assistant",
        content: "",
        payload: null,
        feedback: null,
        sources: [],
        streaming: true,
        phase: "thinking",
      });
      messagesRef.current = next;
      setMessages(next);

      // Máy chủ chọn ngôn ngữ trả lời theo câu hỏi, kể cả khi sửa hoặc tạo lại câu trả lời.
      const body: Record<string, unknown> = { content: opts.regenerate ? "" : content };
      if (opts.asOfDate) body.as_of_date = opts.asOfDate;
      if (opts.editMessageId) body.edit_message_id = opts.editMessageId;
      if (opts.regenerate) body.regenerate = true;

      let res: Response;
      try {
        const t = tRef.current;
        res = await api.raw(`${t.prefix}/conversations/${id}/messages`, {
          method: "POST",
          body,
          auth: t.auth,
          headers: { Accept: "text/event-stream", ...t.headers?.() },
          signal: ctrl.signal,
        });
      } catch (e) {
        abortRef.current = null;
        setStreaming(false);
        if (e instanceof DOMException && e.name === "AbortError") {
          setMessages(snapshot);
          return false;
        }
        setMessages(snapshot);
        setNotice({ kind: "error", message: errorMessage(e) });
        return false;
      }

      if (!res.ok) {
        const err = await toApiError(res);
        abortRef.current = null;
        setStreaming(false);
        setMessages(snapshot); // hoàn tác, giữ nội dung trong ô soạn thảo
        if (err.code === "rate_limited") {
          const s = err.retryAfter ?? 30;
          setRateLimitUntil(Date.now() + s * 1000);
        } else if (err.code === "quota_exceeded") {
          const resetAt = typeof err.data.reset_at === "string" ? err.data.reset_at : null;
          setNotice({ kind: "quota", message: err.message, resetAt });
        } else if (err.code === "plan_required") {
          setNotice({ kind: "upgrade", feature: err.feature, message: err.message });
        } else {
          setNotice({ kind: "error", message: err.message });
        }
        return false;
      }

      // Đọc luồng ở nền
      void (async () => {
        const handle = (ev: ChatStreamEvent) => {
          switch (ev.type) {
            case "user_message":
              patch(userKey, (m) => ({ ...m, id: ev.data.id }));
              break;
            case "understanding":
              patch(asstKey, (m) => ({ ...m, understanding: ev.data, phase: "searching" }));
              break;
            case "sources":
              patch(asstKey, (m) => ({ ...m, sources: ev.data.sources ?? [], phase: "writing" }));
              cbRef.current.onSources?.(asstKey, ev.data.sources ?? []);
              break;
            case "token":
              patch(asstKey, (m) => ({ ...m, content: m.content + (ev.data.text ?? ""), phase: "writing" }));
              break;
            case "replace":
              patch(asstKey, (m) => ({ ...m, content: ev.data.text ?? "" }));
              break;
            case "final": {
              const f = ev.data;
              patch(asstKey, (m) => ({
                ...m,
                id: f.message_id,
                content: f.answer ?? m.content,
                payload: f,
                // no_basis: final không kèm nguồn thì bỏ các nguồn đã hiện trong lúc tìm (không liên quan câu hỏi).
                sources: f.sources?.length || f.status === "no_basis" ? (f.sources ?? []) : m.sources,
                streaming: false,
                phase: undefined,
              }));
              break;
            }
            case "error":
              patch(asstKey, (m) => ({
                ...m,
                streaming: false,
                phase: undefined,
                error: ev.data.message || i18nRef.current.t("chat.answerError"),
              }));
              break;
            default:
              break; // sự kiện lạ: bỏ qua
          }
        };
        try {
          if (!res.body) throw new Error(i18nRef.current.t("chat.noData"));
          await readSSEStream(res.body, handle, ctrl.signal);
          patch(asstKey, (m) =>
            m.streaming
              ? {
                  ...m,
                  streaming: false,
                  phase: undefined,
                  error: m.payload ? null : i18nRef.current.t("chat.interrupted"),
                }
              : m,
          );
        } catch (e) {
          if (e instanceof DOMException && e.name === "AbortError") {
            patch(asstKey, (m) => ({ ...m, streaming: false, phase: undefined, stopped: true }));
          } else {
            patch(asstKey, (m) => ({ ...m, streaming: false, phase: undefined, error: errorMessage(e) }));
          }
        } finally {
          if (abortRef.current === ctrl) abortRef.current = null;
          setStreaming(false);
          cbRef.current.onFinished?.();
        }
      })();
      return true;
    },
    [patch],
  );

  const setFeedback = useCallback(
    (key: string, value: -1 | 1 | null) => patch(key, (m) => ({ ...m, feedback: value })),
    [patch],
  );

  const clearRateLimit = useCallback(() => setRateLimitUntil(null), []);

  return {
    convId,
    title,
    setTitle,
    messages,
    loading,
    loadError,
    streaming,
    send,
    stop,
    setFeedback,
    rateLimitUntil,
    clearRateLimit,
    notice,
    setNotice,
  };
}
