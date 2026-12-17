// Bộ dịch tự viết (không dùng thư viện i18n): key có kiểu sinh từ db/seed/ui_messages.json, tham số {tên} có kiểu
// theo từng key, thiếu bản dịch thì ở dev ném lỗi, ở production rơi về tiếng Việt và báo lỗi (một lần mỗi key).
// Dùng được ở cả server component và client component (không phụ thuộc React).

import catalog from "./catalog.gen.json";
import type { MessageKey, MessageParams } from "./keys.gen";

export type { MessageKey, MessageParams } from "./keys.gen";
export { MESSAGE_KEYS } from "./keys.gen";

export const LOCALES = ["vi", "en"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "vi";
export const LOCALE_COOKIE = "lq_locale";
/** Tên ngôn ngữ viết bằng chính ngôn ngữ đó (không dịch). */
export const LOCALE_NAMES: Record<Locale, string> = { vi: "Tiếng Việt", en: "English" };
/** Locale BCP 47 cho Intl (ngày, số, tiền). */
export const INTL_LOCALE: Record<Locale, string> = { vi: "vi-VN", en: "en-US" };

export type Messages = Record<string, string>;

type Seed = Record<string, Record<Locale, string>>;

/** Bản dịch đóng gói cùng web (dự phòng khi không gọi được API). */
export const SEED_MESSAGES: Record<Locale, Messages> = (() => {
  const out = { vi: {}, en: {} } as Record<Locale, Messages>;
  for (const [key, values] of Object.entries(catalog as Seed)) {
    for (const l of LOCALES) out[l][key] = values[l];
  }
  return out;
})();

export function isLocale(v: unknown): v is Locale {
  return typeof v === "string" && (LOCALES as readonly string[]).includes(v);
}

export function normalizeLocale(v: string | null | undefined): Locale | null {
  if (!v) return null;
  const base = v.trim().toLowerCase().replace("_", "-").split("-")[0];
  return isLocale(base) ? base : null;
}

/** Ngôn ngữ hỗ trợ có q cao nhất trong header Accept-Language. */
export function parseAcceptLanguage(header: string | null | undefined): Locale | null {
  let best: Locale | null = null;
  let bestQ = 0;
  (header || "").split(",").forEach((part, i) => {
    const [tag, ...params] = part.trim().split(";");
    const loc = normalizeLocale(tag);
    let q = 1;
    for (const p of params) {
      const m = /^\s*q=([0-9.]+)\s*$/.exec(p);
      if (m) q = Number(m[1]) || 0;
    }
    q -= i * 1e-6;
    if (loc && q > bestQ) {
      best = loc;
      bestQ = q;
    }
  });
  return best;
}

/** Thứ tự ưu tiên: hồ sơ người dùng -> cookie lq_locale -> Accept-Language -> tiếng Việt. */
export function resolveLocale(src: {
  profile?: string | null;
  cookie?: string | null;
  acceptLanguage?: string | null;
}): Locale {
  return (
    normalizeLocale(src.profile) ??
    normalizeLocale(src.cookie) ??
    parseAcceptLanguage(src.acceptLanguage) ??
    DEFAULT_LOCALE
  );
}

const PLACEHOLDER = /\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;

export function placeholders(text: string): string[] {
  return [...new Set([...text.matchAll(PLACEHOLDER)].map((m) => m[1]))].sort();
}

const MARKUP_TAG = /<\/?([a-z][a-z0-9]*)>/g;

/**
 * "Chữ ký" token của một chuỗi: {tham số} và <thẻ> định dạng. Hai ngôn ngữ của cùng một key phải có
 * chữ ký giống nhau (kiểm tra ở seed, ở API khi admin sửa và ở trang /admin/i18n trước khi lưu).
 */
export function tokenSignature(text: string): string[] {
  const names = placeholders(text).map((n) => `{${n}}`);
  const tags = [...new Set([...text.matchAll(MARKUP_TAG)].map((m) => `<${m[1]}>`))];
  return [...names, ...tags].sort();
}

/** Thay {tên} bằng tham số; tham số thiếu thì giữ nguyên `{tên}` để dễ phát hiện. */
export function interpolate(text: string, params?: Record<string, string | number> | null): string {
  if (!params) return text;
  return text.replace(PLACEHOLDER, (m, name: string) =>
    Object.prototype.hasOwnProperty.call(params, name) ? String(params[name]) : m,
  );
}

/** Key không có tham số (dùng cho bảng tra nhãn: `{ label: PlainKey }`). */
export type PlainKey = { [K in MessageKey]: MessageParams[K] extends null ? K : never }[MessageKey];

type ParamsArg<K extends MessageKey> = MessageParams[K] extends null ? [] : [params: MessageParams[K]];

export type Translator = <K extends MessageKey>(key: K, ...args: ParamsArg<K>) => string;

export class MissingTranslationError extends Error {
  constructor(
    public key: string,
    public locale: Locale,
  ) {
    super(`Thiếu bản dịch "${key}" (${locale})`);
    this.name = "MissingTranslationError";
  }
}

export type TranslatorOptions = {
  /** true: thiếu key thì ném lỗi (dev/test). false: rơi về tiếng Việt rồi tới chính key (production). */
  strict?: boolean;
  /** Bản dịch tiếng Việt để rơi về khi thiếu (mặc định: bản đóng gói). */
  fallback?: Messages;
  onMissing?: (key: string, locale: Locale) => void;
};

const reported = new Set<string>();

function defaultReport(key: string, locale: Locale) {
  const id = `${locale}:${key}`;
  if (reported.has(id)) return;
  reported.add(id);
  console.error(`[i18n] thiếu bản dịch "${key}" cho ${locale}`);
}

export function isStrictDefault(): boolean {
  return process.env.NODE_ENV !== "production";
}

export function createTranslator(locale: Locale, messages: Messages, opts: TranslatorOptions = {}): Translator {
  const strict = opts.strict ?? isStrictDefault();
  const fallback = opts.fallback ?? SEED_MESSAGES[DEFAULT_LOCALE];
  const report = opts.onMissing ?? defaultReport;
  return ((key: string, params?: Record<string, string | number>) => {
    let text = messages[key];
    if (text === undefined || text === "") {
      report(key, locale);
      if (strict) throw new MissingTranslationError(key, locale);
      text = fallback[key] ?? key;
    }
    return interpolate(text, params);
  }) as Translator;
}

/** Bản dịch đầy đủ cho một ngôn ngữ: giá trị từ API đè lên bản đóng gói; trả về các key API còn thiếu. */
export function mergeMessages(locale: Locale, fromApi: Messages | null | undefined): {
  messages: Messages;
  missing: string[];
} {
  const base = SEED_MESSAGES[locale];
  if (!fromApi) return { messages: { ...base }, missing: [] };
  const messages: Messages = { ...base };
  const missing: string[] = [];
  for (const key of Object.keys(base)) {
    const v = fromApi[key];
    if (typeof v === "string" && v) messages[key] = v;
    else missing.push(key);
  }
  return { messages, missing };
}

// ---------------------------------------------------------------------- định dạng (Intl có sẵn)
export function formatDate(locale: Locale, iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(
    INTL_LOCALE[locale],
    withTime ? { dateStyle: "short", timeStyle: "short" } : { dateStyle: "medium" },
  );
}

export function formatNumber(locale: Locale, n: number): string {
  return new Intl.NumberFormat(INTL_LOCALE[locale]).format(n);
}

export function formatVnd(locale: Locale, n: number): string {
  return new Intl.NumberFormat(INTL_LOCALE[locale], {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(n);
}

export function formatUsd(locale: Locale, n: number, digits = 2): string {
  return new Intl.NumberFormat(INTL_LOCALE[locale], {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(n);
}
