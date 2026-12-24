"use client";

import Link from "next/link";
import { useState } from "react";
import { Check, LogOut, MessageSquarePlus, Pencil, Settings, Shield, Sparkles, Trash2, X } from "lucide-react";
import type { ConversationSummary } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { planName } from "@/lib/format";
import { LanguageSwitcher } from "@/components/site/LanguageSwitcher";
import { useT } from "@/lib/i18n/I18nProvider";

type Props = {
  conversations: ConversationSummary[] | null;
  error: string | null;
  activeId: string | null;
  onNew: () => void;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  onNavigate?: () => void;
};

export function ChatSidebar({ conversations, error, activeId, onNew, onRename, onDelete, onNavigate }: Props) {
  const { user, me, signOut } = useAuth();
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [confirmDel, setConfirmDel] = useState<string | null>(null);
  const t = useT();

  return (
    <div className="flex h-full flex-col bg-surface-2">
      <div className="p-3">
        <button className="btn-secondary w-full justify-start" onClick={onNew}>
          <MessageSquarePlus className="h-4 w-4" aria-hidden />
          {t("chat.newConversation")}
        </button>
      </div>
      <nav aria-label={t("sidebar.history")} className="flex-1 overflow-y-auto px-2 pb-2">
        <h2 className="px-2 pb-1 pt-2 text-xs font-medium uppercase tracking-wide text-fg-muted">{t("sidebar.recent")}</h2>
        {error && <p className="px-2 py-1 text-xs text-red-600 dark:text-red-400">{error}</p>}
        {conversations === null && !error && (
          <div className="space-y-1 px-2" aria-busy="true">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-7 animate-pulse rounded-md bg-surface-3" />
            ))}
          </div>
        )}
        {conversations?.length === 0 && <p className="px-2 py-1 text-sm text-fg-muted">{t("sidebar.empty")}</p>}
        <ul className="space-y-0.5">
          {conversations?.map((c) => {
            const active = c.id === activeId;
            if (editing === c.id) {
              return (
                <li key={c.id}>
                  <form
                    className="flex items-center gap-1 px-1"
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const title = draft.trim();
                      if (title && title !== c.title) await onRename(c.id, title);
                      setEditing(null);
                    }}
                  >
                    <label className="sr-only" htmlFor={`rename-${c.id}`}>
                      {t("sidebar.renameLabel")}
                    </label>
                    <input
                      id={`rename-${c.id}`}
                      autoFocus
                      className="input py-1"
                      value={draft}
                      maxLength={200}
                      onChange={(e) => setDraft(e.target.value)}
                      onKeyDown={(e) => e.key === "Escape" && setEditing(null)}
                    />
                    <button className="btn-icon" type="submit" aria-label={t("sidebar.saveName")}>
                      <Check className="h-4 w-4" />
                    </button>
                    <button className="btn-icon" type="button" aria-label={t("common.cancel")} onClick={() => setEditing(null)}>
                      <X className="h-4 w-4" />
                    </button>
                  </form>
                </li>
              );
            }
            if (confirmDel === c.id) {
              return (
                <li key={c.id} className="rounded-md bg-red-50 px-2 py-1.5 text-sm dark:bg-red-950/40">
                  <p className="mb-1">{t("sidebar.confirmDelete", { title: c.title || t("sidebar.untitled") })}</p>
                  <div className="flex gap-1">
                    <button
                      className="btn-danger px-2 py-1 text-xs"
                      onClick={async () => {
                        await onDelete(c.id);
                        setConfirmDel(null);
                      }}
                    >
                      {t("common.delete")}
                    </button>
                    <button className="btn-ghost px-2 py-1 text-xs" onClick={() => setConfirmDel(null)}>
                      {t("common.cancel")}
                    </button>
                  </div>
                </li>
              );
            }
            return (
              <li key={c.id} className="group relative">
                <Link
                  href={`/chat/${c.id}`}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={`block truncate rounded-md py-1.5 pl-2 pr-16 text-sm md:pr-2 md:group-focus-within:pr-16 md:group-hover:pr-16 focus-visible:outline-2 focus-visible:outline-brand ${
                    active ? "bg-surface-3 font-medium text-fg" : "text-fg hover:bg-surface-3"
                  }`}
                  title={c.title}
                >
                  {c.title || t("sidebar.untitled")}
                </Link>
                <div className="absolute right-1 top-1/2 flex -translate-y-1/2 opacity-100 md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100">
                  <button
                    className="btn-icon h-7 w-7"
                    aria-label={t("sidebar.rename", { title: c.title })}
                    onClick={() => {
                      setDraft(c.title);
                      setEditing(c.id);
                    }}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button className="btn-icon h-7 w-7" aria-label={t("sidebar.delete", { title: c.title })} onClick={() => setConfirmDel(c.id)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="border-t border-line p-2">
        {me && me.org.plan === "free" && (
          <Link href="/pricing" className="btn-ghost mb-1 w-full justify-start text-brand">
            <Sparkles className="h-4 w-4" aria-hidden /> {t("pricing.upgradeTo", { plan: planName(t, "pro") })}
          </Link>
        )}
        {user?.is_admin && (
          <Link href="/admin" className="btn-ghost w-full justify-start">
            <Shield className="h-4 w-4" aria-hidden /> {t("nav.admin")}
          </Link>
        )}
        <Link href="/account" className="btn-ghost w-full justify-start">
          <Settings className="h-4 w-4" aria-hidden />
          <span className="min-w-0 flex-1 truncate text-left">{user?.name || user?.email || t("nav.account")}</span>
          {me && <span className="badge bg-brand-soft text-brand">{planName(t, me.org.plan)}</span>}
        </Link>
        <button className="btn-ghost w-full justify-start" onClick={() => void signOut()}>
          <LogOut className="h-4 w-4" aria-hidden /> {t("nav.logout")}
        </button>
        <LanguageSwitcher className="mt-1 px-3" />
      </div>
    </div>
  );
}
