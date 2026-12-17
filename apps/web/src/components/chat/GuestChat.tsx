"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { BookOpenText, Sparkles } from "lucide-react";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { Logo } from "@/components/site/Logo";
import { api, errorMessage } from "@/lib/api";
import {
  clearGuest,
  ensureGuest,
  guestConversationId,
  guestHeaders,
  rememberGuestConversation,
  type GuestUsage,
} from "@/lib/guest";
import { Composer } from "./Composer";
import { AssistantMessage, UserMessage } from "./MessageView";
import { SourcesPanel } from "./SourcesPanel";
import { useChat, type ChatTransport } from "./useChat";

const STARTERS = [
  "Người lao động nghỉ việc phải báo trước bao nhiêu ngày?",
  "Thời gian thử việc tối đa là bao lâu?",
];

const TRANSPORT: ChatTransport = { prefix: "/guest", auth: false, headers: guestHeaders };

/** Banner dùng thử: số câu hỏi còn lại + kêu gọi đăng ký (giữ nguyên cuộc trò chuyện). */
export function GuestBanner({ usage, convId }: { usage: GuestUsage | null; convId: string | null }) {
  const next = convId ? `?next=${encodeURIComponent(`/chat/${convId}`)}` : "";
  const out = usage !== null && usage.remaining <= 0;
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm ${
        out
          ? "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-100"
          : "border-line bg-brand-soft"
      }`}
      role="status"
      aria-label="Dùng thử"
    >
      <span className="flex items-center gap-2">
        <Sparkles className="h-4 w-4" aria-hidden />
        {usage === null
          ? "Bạn đang dùng thử, không cần đăng ký."
          : out
            ? "Bạn đã dùng hết lượt hỏi dùng thử hôm nay."
            : `Dùng thử: còn ${usage.remaining}/${usage.questions_per_day} câu hỏi hôm nay.`}{" "}
        <span className="text-fg-muted">Đăng ký miễn phí để hỏi tiếp — cuộc trò chuyện này được giữ lại.</span>
      </span>
      <span className="flex items-center gap-2">
        <Link href={`/login${next}`} className="btn-ghost px-3 py-1 text-xs">
          Đăng nhập
        </Link>
        <Link href={`/register${next}`} className="btn-primary px-3 py-1 text-xs">
          Đăng ký miễn phí
        </Link>
      </span>
    </div>
  );
}

export function GuestChat() {
  const router = useRouter();
  const { status } = useAuth();
  const [ready, setReady] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [usage, setUsage] = useState<GuestUsage | null>(null);
  const [routeId, setRouteId] = useState<string | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ n: number; key: number } | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Đã đăng nhập: vào thẳng giao diện chat đầy đủ
  useEffect(() => {
    if (status === "authenticated") router.replace("/chat");
  }, [status, router]);

  const refreshUsage = useCallback(async () => {
    try {
      setUsage(await api.get<GuestUsage>("/guest/usage", { auth: false, headers: guestHeaders() }));
    } catch {
      /* banner vẫn hiện, không chặn hỏi */
    }
  }, []);

  const start = useCallback(async () => {
    try {
      const g = await ensureGuest();
      setStartError(null);
      setRouteId(guestConversationId());
      if (g.usage) setUsage(g.usage);
      else await refreshUsage();
      setReady(true);
    } catch (e) {
      setStartError(errorMessage(e));
    }
  }, [refreshUsage]);

  useEffect(() => {
    let alive = true;
    ensureGuest()
      .then(async (g) => {
        if (!alive) return;
        setRouteId(guestConversationId());
        const u = g.usage ?? (await api.get<GuestUsage>("/guest/usage", { auth: false, headers: guestHeaders() }).catch(() => null));
        if (!alive) return;
        setUsage(u);
        setReady(true);
      })
      .catch((e) => {
        if (alive) setStartError(errorMessage(e));
      });
    return () => {
      alive = false;
    };
  }, []);

  const chat = useChat(
    ready ? routeId : null,
    {
      onCreated: (c) => rememberGuestConversation(c.id),
      onFinished: () => void refreshUsage(),
      onSources: (key) => {
        setActiveKey(key);
        if (window.matchMedia("(min-width: 1024px)").matches) setPanelOpen(true);
      },
    },
    TRANSPORT,
  );

  // Hội thoại đã lưu không còn (hết hạn 24 giờ): bắt đầu lại phiên mới
  const restart = () => {
    clearGuest();
    setRouteId(null);
    setReady(false);
    void start();
  };

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [chat.messages]);

  const activeMessage = useMemo(() => {
    const withSources = chat.messages.filter((m) => m.role === "assistant" && m.sources.length > 0);
    return withSources.find((m) => m.key === activeKey) ?? withSources[withSources.length - 1] ?? null;
  }, [chat.messages, activeKey]);

  const quotaOut = chat.notice?.kind === "quota" || (usage !== null && usage.remaining <= 0);
  const disabledReason = !ready
    ? "Đang chuẩn bị phiên dùng thử…"
    : quotaOut
      ? "Bạn đã hết lượt hỏi dùng thử hôm nay. Đăng ký miễn phí để hỏi tiếp."
      : null;
  const ask = (text: string, asOfDate: string | null = null) => chat.send({ content: text, asOfDate });
  const lastAssistantIdx = chat.messages.map((m) => m.role).lastIndexOf("assistant");

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-3">
        <Logo href="/" />
        <h1 className="ml-2 min-w-0 flex-1 truncate text-sm font-medium">{chat.title || "Dùng thử hỏi đáp"}</h1>
        {activeMessage && (
          <button className="btn-ghost px-2 py-1 text-sm" onClick={() => setPanelOpen((v) => !v)} aria-pressed={panelOpen}>
            <BookOpenText className="h-4 w-4" aria-hidden />
            <span className="hidden sm:inline">Nguồn</span>
          </button>
        )}
      </header>
      <GuestBanner usage={usage} convId={chat.convId} />
      <div className="flex min-h-0 flex-1">
        <main id="main" className="flex min-w-0 flex-1 flex-col">
          <div ref={scrollRef} className="flex-1 overflow-y-auto">
            <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6">
              {startError && (
                <Alert tone="error">
                  {startError}{" "}
                  <button className="link" onClick={() => void start()}>
                    Thử lại
                  </button>
                </Alert>
              )}
              {chat.loadError && (
                <Alert tone="warning">
                  Cuộc trò chuyện dùng thử đã hết hạn.{" "}
                  <button className="link" onClick={restart}>
                    Bắt đầu lại
                  </button>
                </Alert>
              )}
              {(chat.loading || (!ready && !startError)) && <Spinner label="Đang tải…" />}
              {ready && !chat.loading && !chat.loadError && chat.messages.length === 0 && (
                <div className="pt-[8vh] text-center">
                  <h2 className="text-2xl font-semibold">Hỏi thử một câu về pháp luật</h2>
                  <p className="mx-auto mt-2 max-w-lg text-sm text-fg-muted">
                    Không cần đăng ký. Câu trả lời dẫn nguồn tới Điều, Khoản, Điểm. Cuộc trò chuyện dùng thử được giữ 24 giờ.
                  </p>
                  <div className="mx-auto mt-6 grid max-w-2xl gap-2 sm:grid-cols-2">
                    {STARTERS.map((q) => (
                      <button
                        key={q}
                        className="card px-4 py-3 text-left text-sm hover:border-brand hover:bg-brand-soft"
                        onClick={() => void ask(q)}
                        disabled={chat.streaming || !!disabledReason}
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {chat.messages.map((m, i) =>
                m.role === "user" ? (
                  <UserMessage key={m.key} message={m} />
                ) : (
                  <AssistantMessage
                    key={m.key}
                    message={m}
                    isLast={i === lastAssistantIdx}
                    busy={chat.streaming || !!disabledReason}
                    onCite={(n) => {
                      setActiveKey(m.key);
                      setFocus({ n, key: Date.now() });
                      setPanelOpen(true);
                    }}
                    onShowSources={() => {
                      setActiveKey(m.key);
                      setPanelOpen(true);
                    }}
                    onAsk={(t) => void ask(t)}
                  />
                ),
              )}
              {chat.notice?.kind === "error" && <Alert tone="error">{chat.notice.message}</Alert>}
              {chat.notice?.kind === "quota" && (
                <Alert tone="warning">
                  {chat.notice.message}{" "}
                  <Link
                    href={`/register${chat.convId ? `?next=${encodeURIComponent(`/chat/${chat.convId}`)}` : ""}`}
                    className="link font-medium"
                  >
                    Đăng ký miễn phí
                  </Link>
                </Alert>
              )}
            </div>
          </div>
          <div className="shrink-0 px-3 pb-3 pt-1">
            <Composer onSend={(t, d) => ask(t, d)} onStop={chat.stop} streaming={chat.streaming} disabledReason={disabledReason} autoFocus />
          </div>
        </main>
        <SourcesPanel
          sources={activeMessage?.sources ?? []}
          cited={activeMessage?.payload?.cited}
          focus={focus}
          open={panelOpen && !!activeMessage}
          onClose={() => setPanelOpen(false)}
          loading={!!activeMessage?.streaming && activeMessage.sources.length === 0}
        />
      </div>
    </div>
  );
}
