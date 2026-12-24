"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import Link from "next/link";
import { BookOpenText, Menu, Share2, X } from "lucide-react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { ConversationSummary, Source } from "@/lib/types";
import { applyConvEvent, createConvSync, type ConvEvent, type ConvSync } from "@/lib/convSync";
import { useAuth } from "@/components/auth/AuthProvider";
import { ChatSidebar } from "./ChatSidebar";
import { Composer } from "./Composer";
import { AssistantMessage, UserMessage } from "./MessageView";
import { SourcesPanel } from "./SourcesPanel";
import { QuotaBanner } from "./QuotaBanner";
import { LanguageHint } from "./LanguageHint";
import { useChat } from "./useChat";
import { takePendingQuestion } from "@/lib/pendingQuestion";
import { UpgradeDialog } from "@/components/ui/UpgradeDialog";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { copyText, CopyButton } from "@/components/ui/CopyButton";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import { displayCitation, firstCitedSource } from "@/lib/citations";
import { Logo } from "@/components/site/Logo";
import { useI18n } from "@/lib/i18n/I18nProvider";

const STARTERS = ["chat.starter1", "chat.starter2", "chat.starter3", "chat.starter4"] as const;

function routeIdFrom(pathname: string | null): string | null {
  const m = /^\/chat\/([^/?#]+)/.exec(pathname || "");
  return m ? decodeURIComponent(m[1]) : null;
}

function isDesktop() {
  return typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches;
}

export function ChatApp() {
  const pathname = usePathname();
  const router = useRouter();
  const routeId = routeIdFrom(pathname);
  const { me, user, reloadMe } = useAuth();
  const toast = useToast();
  const { t, fmt, locale } = useI18n();

  const [conversations, setConversations] = useState<ConversationSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ n: number; key: number } | null>(null);
  const [upgrade, setUpgrade] = useState<{ feature: string | null; message: string | null } | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickRef = useRef(true);

  const loadList = useCallback(async () => {
    try {
      setConversations(await api.get<ConversationSummary[]>("/conversations"));
      setListError(null);
    } catch (e) {
      setListError(errorMessage(e));
      setConversations((c) => c ?? []);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .get<ConversationSummary[]>("/conversations")
      .then((l) => {
        if (!cancelled) setConversations(l);
      })
      .catch((e) => {
        if (cancelled) return;
        setListError(errorMessage(e));
        setConversations([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Đồng bộ danh sách hội thoại với các tab khác (tạo/đổi tên/xóa)
  const syncRef = useRef<ConvSync | null>(null);
  const onRemoteRef = useRef<(ev: ConvEvent) => void>(() => {});
  const userId = user?.id;
  useEffect(() => {
    if (!userId) return;
    const sync = createConvSync(userId, (ev) => onRemoteRef.current(ev));
    syncRef.current = sync;
    return () => {
      sync.close();
      if (syncRef.current === sync) syncRef.current = null;
    };
  }, [userId]);
  const publish = (ev: ConvEvent) => syncRef.current?.publish(ev);

  const chat = useChat(routeId, {
    onCreated: (c) => {
      setConversations((list) => [c, ...(list ?? []).filter((x) => x.id !== c.id)]);
      publish({ type: "created", conv: c });
      // Đổi URL mà không gắn lại trang (giữ luồng đang chạy)
      window.history.replaceState(null, "", `/chat/${c.id}`);
    },
    onFinished: () => {
      void loadList();
      void reloadMe();
    },
    onSources: (key) => {
      setActiveKey(key);
      if (isDesktop()) setPanelOpen(true);
    },
  });

  useEffect(() => {
    onRemoteRef.current = (ev) => {
      setConversations((l) => applyConvEvent(l, ev));
      if (ev.type === "renamed" && ev.id === chat.convId) chat.setTitle(ev.title);
      if (ev.type === "deleted" && ev.id === chat.convId) {
        if (chat.streaming) chat.stop();
        router.push("/chat");
      }
    };
  });

  // Nguồn của câu trả lời đang chọn (mặc định: câu trả lời mới nhất có nguồn)
  const activeMessage = useMemo(() => {
    const withSources = chat.messages.filter((m) => m.role === "assistant" && m.sources.length > 0);
    return withSources.find((m) => m.key === activeKey) ?? withSources[withSources.length - 1] ?? null;
  }, [chat.messages, activeKey]);

  // Mở bảng nguồn trên desktop khi tải hội thoại có nguồn
  const prevConv = useRef<string | null>(null);
  useEffect(() => {
    if (chat.loading || prevConv.current === chat.convId) return;
    prevConv.current = chat.convId;
    setActiveKey(null);
    setFocus(null);
    const has = chat.messages.some((m) => m.sources.length > 0);
    setPanelOpen(has && isDesktop());
  }, [chat.loading, chat.convId, chat.messages]);

  const { clearRateLimit, setNotice, send } = chat;

  // Đếm ngược khi bị giới hạn tốc độ
  useEffect(() => {
    const until = chat.rateLimitUntil;
    if (!until) return;
    const t = setInterval(() => {
      const n = Date.now();
      setNow(n);
      if (n >= until) clearRateLimit();
    }, 500);
    return () => clearInterval(t);
  }, [chat.rateLimitUntil, clearRateLimit]);

  // Thông báo cần nâng cấp: từ thao tác (export, theo dõi…) hoặc từ luồng hỏi
  const upgradeShown =
    upgrade ?? (chat.notice?.kind === "upgrade" ? { feature: chat.notice.feature, message: chat.notice.message } : null);

  // Tự cuộn xuống khi đang ở cuối
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickRef.current) el.scrollTop = el.scrollHeight;
  }, [chat.messages]);

  const rateLeft = chat.rateLimitUntil ? Math.max(0, Math.ceil((chat.rateLimitUntil - now) / 1000)) : 0;
  const quotaOut =
    chat.notice?.kind === "quota" ||
    (!!me?.usage.questions_per_day && me.usage.questions_today >= me.usage.questions_per_day);
  const disabledReason =
    rateLeft > 0
      ? t("chat.tooFast", { seconds: rateLeft })
      : quotaOut
        ? t("chat.quotaOut")
        : null;

  const cite = useCallback((key: string, n: number) => {
    setActiveKey(key);
    setFocus({ n, key: Date.now() });
    setPanelOpen(true);
  }, []);

  const ask = useCallback(
    (text: string, asOfDate: string | null = null) => {
      stickRef.current = true;
      return send({ content: text, asOfDate });
    },
    [send],
  );

  // Câu hỏi gõ ở trang chủ khi đã đăng nhập: gửi trong cuộc trò chuyện mới (một lần)
  const pendingDone = useRef(false);
  useEffect(() => {
    if (pendingDone.current || routeId || chat.loading || chat.streaming || disabledReason) return;
    pendingDone.current = true;
    const q = takePendingQuestion();
    if (q) void ask(q);
  }, [routeId, chat.loading, chat.streaming, disabledReason, ask]);

  async function handleFeedback(id: string | null, key: string, value: 1 | -1, note?: string) {
    if (!id) return;
    try {
      await api.post(`/messages/${id}/feedback`, note ? { value, note } : { value });
      chat.setFeedback(key, value);
    } catch (e) {
      toast.show(errorMessage(e));
    }
  }

  async function handleExport(id: string | null, format: "pdf" | "docx") {
    if (!id) return;
    try {
      await api.download(`/messages/${id}/export`, `${t("export.filename")}.${format}`, { query: { format } });
    } catch (e) {
      if (e instanceof ApiError && e.code === "plan_required") setUpgrade({ feature: e.feature ?? "export", message: e.message });
      else toast.show(errorMessage(e));
    }
  }

  async function handleShare() {
    if (!chat.convId) return;
    try {
      const r = await api.post<{ url: string; token: string }>(`/conversations/${chat.convId}/share`);
      const url = r.url?.startsWith("http") ? r.url : `${window.location.origin}${r.url || `/share/${r.token}`}`;
      const ok = await copyText(url);
      setShareUrl(url);
      if (ok) toast.show(t("chat.shareCopied"));
    } catch (e) {
      if (e instanceof ApiError && e.code === "plan_required") setUpgrade({ feature: e.feature, message: e.message });
      else toast.show(errorMessage(e));
    }
  }

  async function handleWatch(s: Source) {
    const ids = s.provision_ids?.length ? s.provision_ids : [s.dieu_id];
    try {
      for (const id of ids) {
        try {
          await api.post(`/watches`, { provision_id: id });
        } catch (e) {
          // đã theo dõi rồi thì bỏ qua
          if (!(e instanceof ApiError && e.status === 409)) throw e;
        }
      }
      toast.show(t("chat.watching", { citation: displayCitation(s, locale) }));
    } catch (e) {
      if (e instanceof ApiError && (e.code === "plan_required" || e.status === 403))
        setUpgrade({ feature: e.feature ?? "watch_provisions", message: e.message });
      else toast.show(errorMessage(e));
    }
  }

  async function unshare() {
    if (!chat.convId) return;
    try {
      await api.del(`/conversations/${chat.convId}/share`);
      setShareUrl(null);
      toast.show(t("chat.shareDisabled"));
    } catch (e) {
      toast.show(errorMessage(e));
    }
  }

  async function rename(id: string, title: string) {
    try {
      await api.patch(`/conversations/${id}`, { title });
      setConversations((l) => applyConvEvent(l, { type: "renamed", id, title }));
      publish({ type: "renamed", id, title });
      if (id === chat.convId) chat.setTitle(title);
    } catch (e) {
      toast.show(errorMessage(e));
    }
  }

  async function remove(id: string) {
    try {
      await api.del(`/conversations/${id}`);
      setConversations((l) => applyConvEvent(l, { type: "deleted", id }));
      publish({ type: "deleted", id });
      if (id === chat.convId) router.push("/chat");
    } catch (e) {
      toast.show(errorMessage(e));
    }
  }

  function newChat() {
    setSidebarOpen(false);
    if (chat.streaming) chat.stop();
    router.push("/chat");
  }

  const lastAssistantIdx = (() => {
    for (let i = chat.messages.length - 1; i >= 0; i--) if (chat.messages[i].role === "assistant") return i;
    return -1;
  })();
  const lastAssistant = lastAssistantIdx >= 0 ? chat.messages[lastAssistantIdx] : null;
  const detectedLang = lastAssistant?.payload?.detected_lang ?? lastAssistant?.understanding?.detected_lang;

  const sidebar = (
    <ChatSidebar
      conversations={conversations}
      error={listError}
      activeId={chat.convId}
      onNew={newChat}
      onRename={rename}
      onDelete={remove}
      onNavigate={() => setSidebarOpen(false)}
    />
  );

  return (
    <div className="flex h-dvh overflow-hidden">
      {/* Sidebar desktop */}
      <aside aria-label={t("chat.sidebar")} className="hidden w-64 shrink-0 border-r border-line md:block">
        {sidebar}
      </aside>
      {/* Sidebar di động */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true" aria-label={t("sidebar.history")}>
          <div className="absolute inset-0 bg-black/40" onClick={() => setSidebarOpen(false)} aria-hidden />
          <div className="absolute inset-y-0 left-0 w-[82%] max-w-xs shadow-xl">
            <button
              className="btn-icon absolute -right-10 top-3 bg-surface"
              onClick={() => setSidebarOpen(false)}
              aria-label={t("chat.closeSidebar")}
            >
              <X className="h-4 w-4" />
            </button>
            {sidebar}
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-3">
          <button className="btn-icon md:hidden" onClick={() => setSidebarOpen(true)} aria-label={t("chat.openHistory")}>
            <Menu className="h-5 w-5" />
          </button>
          <div className="md:hidden">
            <Logo href="/chat" />
          </div>
          <h1
            className="hidden min-w-0 flex-1 truncate text-sm font-medium md:block"
            title={chat.title || undefined}
          >
            {chat.title || t("chat.newConversation")}
          </h1>
          <div className="ml-auto flex items-center gap-1">
            {chat.convId && chat.messages.length > 0 && (
              <button className="btn-ghost px-2 py-1 text-sm" onClick={handleShare} disabled={chat.streaming}>
                <Share2 className="h-4 w-4" aria-hidden />
                <span className="hidden sm:inline">{t("chat.share")}</span>
              </button>
            )}
            {activeMessage && (
              <button
                className="btn-ghost px-2 py-1 text-sm"
                onClick={() => setPanelOpen((v) => !v)}
                aria-pressed={panelOpen}
              >
                <BookOpenText className="h-4 w-4" aria-hidden />
                <span className="hidden sm:inline">{t("chat.sources")}</span>
              </button>
            )}
          </div>
        </header>

        <QuotaBanner me={me} />

        <div className="flex min-h-0 flex-1">
          <main id="main" className="flex min-w-0 flex-1 flex-col">
            <div
              ref={scrollRef}
              className="flex-1 overflow-y-auto"
              onScroll={(e) => {
                const el = e.currentTarget;
                stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
              }}
            >
              <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6">
                {chat.loading && <Spinner label={t("chat.loading")} />}
                {chat.loadError && (
                  <Alert tone="error">
                    {chat.loadError}{" "}
                    <Link href="/chat" className="link">
                      {t("chat.startNew")}
                    </Link>
                  </Alert>
                )}
                {!chat.loading && !chat.loadError && chat.messages.length === 0 && (
                  <div className="pt-[8vh] text-center">
                    <h2 className="text-2xl font-semibold">{t("chat.emptyTitle")}</h2>
                    <p className="mx-auto mt-2 max-w-lg text-sm text-fg-muted">
                      {t("chat.emptyBody")}
                    </p>
                    <div className="mx-auto mt-6 grid max-w-2xl gap-2 sm:grid-cols-2">
                      {STARTERS.map((k) => t(k)).map((q) => (
                        <button
                          key={q}
                          className="card px-4 py-3 text-left text-sm hover:border-brand hover:bg-brand-soft focus-visible:outline-2 focus-visible:outline-brand"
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
                    <UserMessage
                      key={m.key}
                      message={m}
                      canEdit={!chat.streaming}
                      onEdit={(text) => {
                        stickRef.current = true;
                        void chat.send({ content: text, editMessageId: m.id ?? undefined });
                      }}
                    />
                  ) : (
                    <AssistantMessage
                      key={m.key}
                      message={m}
                      isLast={i === lastAssistantIdx}
                      busy={chat.streaming || !!disabledReason}
                      onCite={(n) => cite(m.key, n)}
                      onShowSources={() => {
                        setActiveKey(m.key);
                        setPanelOpen(true);
                      }}
                      onAsk={(q) => void ask(q)}
                      onRegenerate={() => {
                        stickRef.current = true;
                        void chat.send({ content: "", regenerate: true });
                      }}
                      onFeedback={(v, note) => handleFeedback(m.id, m.key, v, note)}
                      onExport={(f) => void handleExport(m.id, f)}
                    />
                  ),
                )}
                {!chat.streaming && <LanguageHint detected={detectedLang} />}
                {chat.notice?.kind === "error" && <Alert tone="error">{chat.notice.message}</Alert>}
                {chat.notice?.kind === "quota" && (
                  <Alert tone="warning">
                    {chat.notice.message}
                    {chat.notice.resetAt && (
                      <> {t("chat.quotaReset", { time: fmt.date(chat.notice.resetAt, true) })}</>
                    )}{" "}
                    <Link href="/pricing" className="link font-medium">
                      {t("usage.upgrade")}
                    </Link>
                  </Alert>
                )}
              </div>
            </div>
            <div className="shrink-0 px-3 pb-3 pt-1">
              <Composer
                onSend={(q, d) => ask(q, d)}
                onStop={chat.stop}
                streaming={chat.streaming}
                disabledReason={disabledReason}
                autoFocus
              />
            </div>
          </main>

          <SourcesPanel
            sources={activeMessage?.sources ?? []}
            cited={activeMessage?.payload?.cited}
            focus={focus}
            autoOpenN={activeMessage && !activeMessage.streaming ? firstCitedSource(activeMessage.content, activeMessage.sources) : null}
            listKey={activeMessage?.key}
            open={panelOpen && !!activeMessage}
            onClose={() => setPanelOpen(false)}
            onWatch={handleWatch}
            loading={!!activeMessage?.streaming && activeMessage.sources.length === 0}
          />
        </div>
      </div>

      <UpgradeDialog
        open={!!upgradeShown}
        onClose={() => {
          setUpgrade(null);
          if (chat.notice?.kind === "upgrade") setNotice(null);
        }}
        feature={upgradeShown?.feature}
        message={upgradeShown?.message}
      />
      <Modal open={!!shareUrl} onClose={() => setShareUrl(null)} title={t("chat.shareTitle")}>
        <div className="space-y-3 text-sm">
          <p className="text-fg-muted">{t("chat.shareInfo")}</p>
          <div className="flex items-center gap-1 rounded-lg border border-line bg-surface-2 p-2">
            <code className="min-w-0 flex-1 truncate text-xs">{shareUrl}</code>
            {shareUrl && <CopyButton text={shareUrl} label={t("chat.copyLink")} />}
          </div>
          <div className="flex justify-between gap-2">
            <button className="btn-ghost text-red-600" onClick={() => void unshare()}>
              {t("chat.disableShare")}
            </button>
            <button className="btn-primary" onClick={() => setShareUrl(null)}>
              {t("common.done")}
            </button>
          </div>
        </div>
      </Modal>
      {toast.node}
    </div>
  );
}
