"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { SharedConversation } from "@/lib/types";
import { fromServerMessage } from "@/components/chat/useChat";
import { AssistantMessage, UserMessage } from "@/components/chat/MessageView";
import { SourcesPanel } from "@/components/chat/SourcesPanel";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";

export function SharedConversationView({ token }: { token: string }) {
  const [data, setData] = useState<SharedConversation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ n: number; key: number } | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .get<SharedConversation>(`/share/${encodeURIComponent(token)}`, { auth: false })
      .then((d) => !cancelled && setData(d))
      .catch((e) => {
        if (cancelled) return;
        setError(
          e instanceof ApiError && e.status === 404
            ? "Liên kết chia sẻ không tồn tại hoặc đã bị thu hồi."
            : errorMessage(e),
        );
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const messages = useMemo(() => (data?.messages ?? []).map(fromServerMessage), [data]);
  const active =
    messages.find((m) => m.key === activeKey) ?? [...messages].reverse().find((m) => m.sources.length > 0) ?? null;

  return (
    <div className="mx-auto flex max-w-6xl gap-0 px-0 md:px-4">
      <div className="min-w-0 flex-1 px-4 py-8">
        <p className="badge mb-3 bg-surface-3 text-fg-muted">Chỉ xem · được chia sẻ công khai</p>
        {error && <Alert tone="error">{error}</Alert>}
        {!data && !error && <Spinner />}
        {data && (
          <>
            <h1 className="mb-6 text-2xl font-semibold">{data.title || "Cuộc trò chuyện"}</h1>
            <div className="space-y-6">
              {messages.map((m) =>
                m.role === "user" ? (
                  <UserMessage key={m.key} message={m} />
                ) : (
                  <AssistantMessage
                    key={m.key}
                    message={m}
                    isLast={false}
                    busy={false}
                    readOnly
                    onCite={(n) => {
                      setActiveKey(m.key);
                      setFocus({ n, key: Date.now() });
                      setPanelOpen(true);
                    }}
                    onShowSources={() => {
                      setActiveKey(m.key);
                      setPanelOpen(true);
                    }}
                  />
                ),
              )}
            </div>
            <div className="card mt-10 p-5 text-center">
              <p className="font-medium">Bạn cũng có câu hỏi pháp luật?</p>
              <p className="mt-1 text-sm text-fg-muted">Hỏi miễn phí, câu trả lời luôn có dẫn nguồn.</p>
              <Link href="/register" className="btn-primary mt-4">
                Dùng thử miễn phí
              </Link>
            </div>
          </>
        )}
      </div>
      <div className="sticky top-14 hidden h-[calc(100dvh-3.5rem)] lg:flex">
        <SourcesPanel
          sources={active?.sources ?? []}
          cited={active?.payload?.cited}
          focus={focus}
          open={panelOpen && !!active}
          onClose={() => setPanelOpen(false)}
        />
      </div>
      {/* Bottom sheet trên di động (SourcesPanel tự xử lý hiển thị theo kích thước) */}
      <div className="lg:hidden">
        <SourcesPanel
          sources={active?.sources ?? []}
          cited={active?.payload?.cited}
          focus={focus}
          open={panelOpen && !!active}
          onClose={() => setPanelOpen(false)}
        />
      </div>
    </div>
  );
}
