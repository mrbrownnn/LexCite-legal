"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, RotateCcw, Search } from "lucide-react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { AdminTranslation, AdminTranslationList } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { LOCALE_NAMES, LOCALES, tokenSignature, type Locale, type PlainKey } from "@/lib/i18n/core";
import { useI18n } from "@/lib/i18n/I18nProvider";

type Filter = "all" | "missing" | "untranslated" | "changed";
const FILTERS: { id: Filter; label: PlainKey }[] = [
  { id: "all", label: "adminI18n.filter.all" },
  { id: "missing", label: "adminI18n.filter.missing" },
  { id: "untranslated", label: "adminI18n.filter.untranslated" },
  { id: "changed", label: "adminI18n.filter.changed" },
];

/** Token ({tham số}, <thẻ>) mà bản dịch phải giữ nguyên: lấy từ ngôn ngữ còn lại. */
function expectedTokens(item: AdminTranslation, locale: Locale): string[] {
  const other = LOCALES.find((l) => l !== locale)!;
  return tokenSignature(item.values[other] ?? item.seed[other] ?? "");
}

function Cell({
  item,
  locale,
  onSaved,
}: {
  item: AdminTranslation;
  locale: Locale;
  onSaved: (next: AdminTranslation) => void;
}) {
  const { t } = useI18n();
  const value = item.values[locale] ?? "";
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const editing = draft !== null;
  const expected = expectedTokens(item, locale);
  const got = editing ? tokenSignature(draft) : [];
  const mismatch = editing && got.join(" ") !== expected.join(" ");
  const changed = item.changed.includes(locale);

  async function save(body: { value?: string; reset?: boolean }) {
    setBusy(true);
    setErr(null);
    try {
      const next = await api.put<AdminTranslation>("/admin/i18n", { locale, key: item.key, value: body.value ?? "", reset: !!body.reset });
      onSaved(next);
      setDraft(null);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  if (!editing) {
    return (
      <td className="align-top py-2 pr-3" lang={locale}>
        <button
          className="w-full rounded-md px-2 py-1 text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-brand"
          onClick={() => setDraft(value)}
          aria-label={t("adminI18n.edit", { key: item.key, locale: LOCALE_NAMES[locale] })}
          data-testid={`i18n-cell-${locale}-${item.key}`}
        >
          {value ? (
            <span className="whitespace-pre-wrap break-words">{value}</span>
          ) : (
            <span className="italic text-red-600">{t("adminI18n.missing")}</span>
          )}
        </button>
        {changed && (
          <span className="ml-2 badge bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-200">
            {t("adminI18n.edited")}
          </span>
        )}
      </td>
    );
  }
  return (
    <td className="align-top py-2 pr-3" lang={locale}>
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!mismatch && draft.trim()) void save({ value: draft });
        }}
      >
        <textarea
          className="input min-h-20 text-sm"
          value={draft}
          autoFocus
          aria-label={t("adminI18n.edit", { key: item.key, locale: LOCALE_NAMES[locale] })}
          aria-invalid={mismatch}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setDraft(null);
          }}
        />
        {mismatch && (
          <p className="text-xs text-red-600" role="alert">
            {t("adminI18n.tokensMismatch", { expected: expected.join(" ") || "—" })}
          </p>
        )}
        {err && <Alert tone="error">{err}</Alert>}
        <div className="flex flex-wrap gap-2">
          <button className="btn-primary px-3 py-1 text-xs" disabled={busy || mismatch || !draft.trim()}>
            {t("common.save")}
          </button>
          <button type="button" className="btn-ghost px-3 py-1 text-xs" onClick={() => setDraft(null)}>
            {t("common.cancel")}
          </button>
          {item.source[locale] === "admin" && (
            <button type="button" className="btn-ghost px-3 py-1 text-xs" disabled={busy} onClick={() => void save({ reset: true })}>
              <RotateCcw className="h-3 w-3" aria-hidden /> {t("adminI18n.reset")}
            </button>
          )}
        </div>
      </form>
    </td>
  );
}

export function TranslationEditor() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const list = useApiData<AdminTranslationList>(user?.is_admin ? "/admin/i18n" : null, { filter, q: query || undefined });

  if (!user?.is_admin) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Alert tone="error">{t("admin.noAccess")}</Alert>
      </div>
    );
  }

  const replace = (next: AdminTranslation) =>
    list.setData((d) => (d ? { ...d, items: d.items.map((i) => (i.key === next.key ? next : i)) } : d));

  return (
    <div className="mx-auto max-w-7xl space-y-5 px-4 py-8">
      <div className="flex flex-wrap items-center gap-3">
        <Link href="/admin" className="btn-icon" aria-label={t("adminI18n.back")}>
          <ArrowLeft className="h-4 w-4" />
        </Link>
        <h1 className="text-2xl font-semibold">{t("adminI18n.title")}</h1>
        {list.data && (
          <span className="text-sm text-fg-muted">
            {t("adminI18n.counts", { total: list.data.counts.total, missing: list.data.counts.missing })}
          </span>
        )}
      </div>
      <p className="text-sm text-fg-muted">{t("adminI18n.help")}</p>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1" role="group" aria-label={t("adminI18n.filterLabel")}>
          {FILTERS.map((f) => (
            <button
              key={f.id}
              className={`chip ${filter === f.id ? "border-brand bg-brand-soft text-brand" : ""}`}
              aria-pressed={filter === f.id}
              onClick={() => setFilter(f.id)}
            >
              {t(f.label)}
            </button>
          ))}
        </div>
        <form
          role="search"
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(q.trim());
          }}
        >
          <label htmlFor="i18n-q" className="sr-only">
            {t("adminI18n.search")}
          </label>
          <input id="i18n-q" className="input w-64 py-1.5" placeholder={t("adminI18n.search")} value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="btn-secondary px-2.5 py-1.5" aria-label={t("admin.search")}>
            <Search className="h-4 w-4" />
          </button>
        </form>
      </div>

      {list.error && <Alert tone="error">{list.error.message}</Alert>}
      {!list.data && !list.error && <Spinner />}
      {list.data && (
        <div className="card overflow-x-auto p-0">
          <table className="w-full min-w-[900px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-fg-muted">
                <th className="w-60 px-3 py-2 font-medium">{t("adminI18n.key")}</th>
                {list.data.locales.map((l) => (
                  <th key={l} className="py-2 pr-3 font-medium">
                    {LOCALE_NAMES[l]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((item) => (
                <tr key={item.key} className="border-b border-line">
                  <td className="px-3 py-2 align-top">
                    <code className="break-all text-xs">{item.key}</code>
                    {tokenSignature(item.seed.vi ?? "").length > 0 && (
                      <p className="mt-1 text-[11px] text-fg-muted">{tokenSignature(item.seed.vi ?? "").join(" ")}</p>
                    )}
                  </td>
                  {list.data!.locales.map((l) => (
                    <Cell key={l} item={item} locale={l} onSaved={replace} />
                  ))}
                </tr>
              ))}
              {list.data.items.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-3 py-4 text-fg-muted">
                    {t("admin.noResults")}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
