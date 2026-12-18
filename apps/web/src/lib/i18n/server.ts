// Phía server (layout, page, generateMetadata): xác định ngôn ngữ của request và nạp bản dịch từ API
// (GET /api/v1/i18n/{locale}, xác thực lại bằng ETag mỗi request), lỗi thì dùng bản đóng gói -> không bao giờ hiện key.

import type { Metadata } from "next";
import { cookies, headers } from "next/headers";
import {
  createTranslator,
  type Locale,
  LOCALE_COOKIE,
  mergeMessages,
  type Messages,
  type PlainKey,
  resolveLocale,
  SEED_MESSAGES,
  type Translator,
} from "./core";

const API = (process.env.API_INTERNAL_URL || "http://localhost:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 1500;

type Cached = { version: string; messages: Messages };
const cache = new Map<Locale, Cached>();
const warned = new Set<string>();

/** Header do src/proxy.ts đặt cho đường dẫn có tiền tố ngôn ngữ (/en): ưu tiên hơn cookie. */
export const LOCALE_HEADER = "x-lq-locale";

export async function getRequestLocale(): Promise<Locale> {
  const [c, h] = await Promise.all([cookies(), headers()]);
  return resolveLocale({
    profile: h.get(LOCALE_HEADER),
    cookie: c.get(LOCALE_COOKIE)?.value,
    acceptLanguage: h.get("accept-language"),
  });
}

export async function loadMessages(locale: Locale): Promise<{ messages: Messages; version: string }> {
  const hit = cache.get(locale);
  try {
    const res = await fetch(`${API}/api/v1/i18n/${locale}`, {
      cache: "no-store",
      headers: hit ? { "If-None-Match": `"${hit.version}"` } : {},
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (res.status === 304 && hit) return hit;
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = (await res.json()) as { version: string; messages: Messages };
    const { messages, missing } = mergeMessages(locale, data.messages);
    if (missing.length && !warned.has(`${locale}:${data.version}`)) {
      warned.add(`${locale}:${data.version}`);
      console.warn(`[i18n] API thiếu ${missing.length} key (${locale}), dùng bản đóng gói: ${missing.slice(0, 10).join(", ")}`);
    }
    const entry = { version: data.version, messages };
    cache.set(locale, entry);
    return entry;
  } catch (e) {
    if (hit) return hit;
    if (!warned.has(`offline:${locale}`)) {
      warned.add(`offline:${locale}`);
      console.warn(`[i18n] không tải được bản dịch từ API (${(e as Error).message}), dùng bản đóng gói`);
    }
    return { messages: SEED_MESSAGES[locale], version: "seed" };
  }
}

/** Bộ dịch cho server component / generateMetadata. */
export async function getServerI18n(): Promise<{ locale: Locale; t: Translator; messages: Messages }> {
  const locale = await getRequestLocale();
  const { messages } = await loadMessages(locale);
  return { locale, messages, t: createTranslator(locale, messages) };
}

/** `export const generateMetadata = metaTitle("nav.account")`: tiêu đề trang theo ngôn ngữ của request. */
export function metaTitle(key: PlainKey, extra: Metadata = {}) {
  return async (): Promise<Metadata> => {
    const { t } = await getServerI18n();
    return { ...extra, title: t(key) };
  };
}
