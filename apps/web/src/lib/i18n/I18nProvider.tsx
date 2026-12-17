"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import {
  createTranslator,
  formatDate,
  formatNumber,
  formatUsd,
  formatVnd,
  type Locale,
  LOCALE_COOKIE,
  mergeMessages,
  type Messages,
  type Translator,
} from "./core";

type I18nValue = {
  locale: Locale;
  t: Translator;
  /** Đổi ngôn ngữ: tải bản dịch, ghi cookie, lưu vào hồ sơ nếu đã đăng nhập (persist), làm mới server component. */
  setLocale: (next: Locale, opts?: { persist?: boolean }) => Promise<void>;
  switching: boolean;
  fmt: {
    date: (iso: string | null | undefined, withTime?: boolean) => string;
    number: (n: number) => string;
    vnd: (n: number) => string;
    usd: (n: number, digits?: number) => string;
  };
};

const I18nContext = createContext<I18nValue | null>(null);

const ONE_YEAR = 60 * 60 * 24 * 365;

function writeCookie(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
}

async function fetchMessages(locale: Locale): Promise<Messages> {
  try {
    const res = await fetch(`/api/v1/i18n/${locale}`, { headers: { Accept: "application/json" } });
    if (!res.ok) throw new Error(String(res.status));
    const data = (await res.json()) as { messages: Messages };
    return mergeMessages(locale, data.messages).messages;
  } catch {
    return mergeMessages(locale, null).messages;
  }
}

export function I18nProvider({
  locale: initialLocale,
  messages: initialMessages,
  children,
}: {
  locale: Locale;
  messages: Messages;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [state, setState] = useState({ locale: initialLocale, messages: initialMessages });
  const [switching, setSwitching] = useState(false);
  const { locale, messages } = state;

  const t = useMemo(() => createTranslator(locale, messages), [locale, messages]);

  // Client API gửi Accept-Language theo ngôn ngữ giao diện; lỗi mặc định dùng bộ dịch hiện tại.
  useEffect(() => {
    api.setLocale(locale, t);
    document.documentElement.lang = locale;
  }, [locale, t]);

  const setLocale = useCallback(
    async (next: Locale, opts: { persist?: boolean } = {}) => {
      if (next === state.locale) return;
      setSwitching(true);
      try {
        const nextMessages = await fetchMessages(next);
        writeCookie(next);
        setState({ locale: next, messages: nextMessages });
        if (opts.persist !== false && api.getToken()) {
          try {
            await api.patch("/me", { locale: next });
          } catch {
            /* lưu hồ sơ lỗi: cookie vẫn giữ lựa chọn */
          }
        }
        router.refresh();
      } finally {
        setSwitching(false);
      }
    },
    [router, state.locale],
  );

  const value = useMemo<I18nValue>(
    () => ({
      locale,
      t,
      setLocale,
      switching,
      fmt: {
        date: (iso, withTime) => formatDate(locale, iso, withTime),
        number: (n) => formatNumber(locale, n),
        vnd: (n) => formatVnd(locale, n),
        usd: (n, digits) => formatUsd(locale, n, digits),
      },
    }),
    [locale, t, setLocale, switching],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}

export function useT(): Translator {
  return useI18n().t;
}
