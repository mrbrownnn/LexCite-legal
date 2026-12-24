"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { SharedConversation } from "@/lib/types";
import { fromServerMessage } from "@/components/chat/useChat";
import { AssistantMessage, UserMessage } from "@/components/chat/MessageView";
import { firstCitedSource } from "@/lib/citations";
import { SourcesPanel } from "@/components/chat/SourcesPanel";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { useT } from "@/lib/i18n/I18nProvider";

export function SharedConversationView({ token }: { token: string }) {
  const [data, setData] = useState<SharedConversation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ n: number; key: number } | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const t = useT();

  useEffect(() => {
    let cancelled = false;
    api
      .get<SharedConversation>(`/share/${encodeURIComponent(token)}`, { auth: false })
      .then((d) => !cancelled && setData(d))
      .catch((e) => {
        if (cancelled) return;
        setError(
          e instanceof ApiError && e.status === 404
            ? t("share.notFound")
            : errorMessage(e),
        );
      });
    return () => {
      cancelled = true;
    };
  }, [token, t]);

  const messages = useMemo(() => (data?.messages ?? []).map(fromServerMessage), [data]);
  const active =
    messages.find((m) => m.key === activeKey) ?? [...messages].reverse().find((m) => m.sources.length > 0) ?? null;

  return (
    <div className="mx-auto flex max-w-6xl gap-0 px-0 md:px-4">
      <div className="min-w-0 flex-1 px-4 py-8">
        <p className="badge mb-3 bg-surface-3 text-fg-muted">{t("share.badge")}</p>
        {error && <Alert tone="error">{error}</Alert>}
        {!data && !error && <Spinner />}
        {data && (
          <>
            <h1 className="mb-6 text-2xl font-semibold">{data.title || t("share.untitled")}</h1>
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
              <p className="font-medium">{t("share.ctaTitle")}</p>
              <p className="mt-1 text-sm text-fg-muted">{t("share.ctaBody")}</p>
              <Link href="/register" className="btn-primary mt-4">
                {t("nav.tryFree")}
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
          autoOpenN={active && !active.streaming ? firstCitedSource(active.content, active.sources) : null}
          listKey={active?.key}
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
          autoOpenN={active && !active.streaming ? firstCitedSource(active.content, active.sources) : null}
          listKey={active?.key}
          open={panelOpen && !!active}
          onClose={() => setPanelOpen(false)}
        />
      </div>
    </div>
  );
}
