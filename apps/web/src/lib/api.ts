// Client gọi API: access token chỉ nằm trong bộ nhớ; refresh token nằm trong cookie HttpOnly.
// - Refresh "single-flight": nhiều lời gọi 401 cùng lúc dùng chung một promise refresh.
// - Gặp 401: thử refresh đúng một lần rồi gọi lại; thất bại thì báo `onUnauthorized`.

import type { AuthResponse } from "./types";
import { createTranslator, DEFAULT_LOCALE, type Locale, SEED_MESSAGES, type Translator } from "./i18n/core";

// Bộ dịch hiện tại cho thông báo lỗi mặc định (I18nProvider cập nhật qua api.setLocale).
let tr: Translator = createTranslator(DEFAULT_LOCALE, SEED_MESSAGES[DEFAULT_LOCALE]);

export const API_PREFIX = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  data: Record<string, unknown>;
  constructor(status: number, code: string, message: string, data: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.data = data;
  }
  get retryAfter(): number | null {
    const v = this.data.retry_after;
    return typeof v === "number" ? v : typeof v === "string" && v ? Number(v) : null;
  }
  get feature(): string | null {
    return typeof this.data.feature === "string" ? this.data.feature : null;
  }
}

export class NetworkError extends Error {
  constructor(message = tr("error.network")) {
    super(message);
    this.name = "NetworkError";
  }
}

/** Thông báo mặc định theo mã lỗi (khi máy chủ không gửi kèm message). */
function defaultMessage(code: string): string | null {
  switch (code) {
    case "invalid_credentials": return tr("error.code.invalid_credentials");
    case "totp_required": return tr("error.code.totp_required");
    case "invalid_totp": return tr("error.code.invalid_totp");
    case "email_taken": return tr("error.code.email_taken");
    case "weak_password": return tr("error.code.weak_password");
    case "unauthorized": return tr("error.code.unauthorized");
    case "forbidden": return tr("error.code.forbidden");
    case "plan_required": return tr("error.code.plan_required");
    case "rate_limited": return tr("error.code.rate_limited");
    case "quota_exceeded": return tr("error.code.quota_exceeded");
    case "not_found": return tr("error.code.not_found");
    case "validation_error": return tr("error.code.validation_error");
    case "email_not_verified": return tr("error.code.email_not_verified");
    case "invalid_token": return tr("error.code.invalid_token");
    case "payload_too_large": return tr("error.code.payload_too_large");
    case "internal_error": return tr("error.code.internal_error");
    default: return null;
  }
}

/** Đọc phản hồi lỗi dạng `{error, message, ...}` thành ApiError. */
export async function toApiError(res: Response): Promise<ApiError> {
  let body: Record<string, unknown> = {};
  try {
    const text = await res.text();
    body = text ? JSON.parse(text) : {};
    if (body === null || typeof body !== "object") body = {};
  } catch {
    body = {};
  }
  let code = typeof body.error === "string" ? body.error : "";
  if (!code) {
    code =
      res.status === 401 ? "unauthorized"
      : res.status === 403 ? "forbidden"
      : res.status === 404 ? "not_found"
      : res.status === 413 ? "payload_too_large"
      : res.status === 422 ? "validation_error"
      : res.status === 429 ? "rate_limited"
      : "server_error";
  }
  let message = typeof body.message === "string" && body.message ? body.message : defaultMessage(code);
  if (!message) {
    message = res.status >= 500 ? tr("error.code.internal_error") : tr("error.withStatus", { status: res.status });
  }
  if (body.retry_after === undefined) {
    const h = res.headers.get("Retry-After");
    if (h && /^\d+$/.test(h)) body.retry_after = Number(h);
  }
  return new ApiError(res.status, code, message, body);
}

export type ApiClientOptions = {
  baseUrl?: string;
  fetch?: typeof fetch;
};

export type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown; // object -> JSON; FormData/Blob/string giữ nguyên
  auth?: boolean; // gửi kèm access token và tự refresh khi 401 (mặc định true)
  query?: Record<string, string | number | undefined | null>;
};

type AuthListener = (auth: AuthResponse | null) => void;

export class ApiClient {
  private baseUrl: string;
  private fetchImpl: typeof fetch;
  private token: string | null = null;
  private locale: Locale = DEFAULT_LOCALE;
  private refreshing: Promise<AuthResponse | null> | null = null;
  private authListeners = new Set<AuthListener>();
  private unauthorizedListeners = new Set<() => void>();

  constructor(opts: ApiClientOptions = {}) {
    this.baseUrl = opts.baseUrl ?? API_PREFIX;
    this.fetchImpl = opts.fetch ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  }

  getToken(): string | null {
    return this.token;
  }

  /** Ngôn ngữ giao diện: gửi Accept-Language để máy chủ trả thông báo lỗi đúng ngôn ngữ. */
  setLocale(locale: Locale, translator?: Translator): void {
    this.locale = locale;
    if (translator) tr = translator;
  }

  getLocale(): Locale {
    return this.locale;
  }

  /** Đặt token (sau đăng nhập/đăng ký) và thông báo cho các listener. */
  setAuth(auth: AuthResponse | null): void {
    this.token = auth?.access_token ?? null;
    this.authListeners.forEach((l) => l(auth));
  }

  onAuthChange(l: AuthListener): () => void {
    this.authListeners.add(l);
    return () => this.authListeners.delete(l);
  }

  onUnauthorized(l: () => void): () => void {
    this.unauthorizedListeners.add(l);
    return () => this.unauthorizedListeners.delete(l);
  }

  url(path: string, query?: RequestOptions["query"]): string {
    let u = path.startsWith("http") || path.startsWith(this.baseUrl + "/") ? path : this.baseUrl + path;
    if (query) {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      const s = qs.toString();
      if (s) u += (u.includes("?") ? "&" : "?") + s;
    }
    return u;
  }

  /**
   * Làm mới access token bằng cookie. Single-flight: nếu đang refresh thì dùng chung promise.
   * Trả về null nếu phiên không còn hợp lệ (401/403); ném NetworkError nếu không kết nối được.
   */
  refresh(): Promise<AuthResponse | null> {
    if (this.refreshing) return this.refreshing;
    const p = (async () => {
      let res: Response;
      try {
        res = await this.fetchImpl(this.url("/auth/refresh"), {
          method: "POST",
          credentials: "same-origin",
          headers: { Accept: "application/json", "Accept-Language": this.locale },
        });
      } catch {
        throw new NetworkError();
      }
      if (res.ok) {
        const auth = (await res.json()) as AuthResponse;
        this.setAuth(auth);
        return auth;
      }
      if (res.status === 401 || res.status === 403 || res.status === 400) {
        this.setAuth(null);
        return null;
      }
      throw await toApiError(res);
    })();
    this.refreshing = p;
    const clear = () => {
      if (this.refreshing === p) this.refreshing = null;
    };
    p.then(clear, clear);
    return p;
  }

  /** Gọi API và trả về Response thô (dùng cho SSE, tải file). Tự refresh một lần khi 401. */
  async raw(path: string, opts: RequestOptions = {}): Promise<Response> {
    const { body, auth = true, query, headers, ...rest } = opts;
    const doFetch = (token: string | null) => {
      const h = new Headers(headers);
      let payload: BodyInit | undefined;
      if (body !== undefined && body !== null) {
        if (
          body instanceof FormData ||
          body instanceof Blob ||
          typeof body === "string" ||
          body instanceof URLSearchParams
        ) {
          payload = body as BodyInit;
        } else {
          payload = JSON.stringify(body);
          if (!h.has("Content-Type")) h.set("Content-Type", "application/json");
        }
      }
      if (!h.has("Accept")) h.set("Accept", "application/json");
      if (!h.has("Accept-Language")) h.set("Accept-Language", this.locale);
      if (auth && token) h.set("Authorization", `Bearer ${token}`);
      return this.fetchImpl(this.url(path, query), {
        credentials: "same-origin",
        ...rest,
        headers: h,
        body: payload,
      });
    };

    const tokenUsed = this.token;
    let res: Response;
    try {
      res = await doFetch(tokenUsed);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") throw e;
      throw new NetworkError();
    }
    if (res.status !== 401 || !auth) return res;

    // 401: nếu token đã được làm mới trong lúc chờ thì dùng luôn, không refresh thêm
    // (tránh dùng lại refresh token cũ -> máy chủ thu hồi cả phiên).
    let next: string | null = null;
    if (this.token && this.token !== tokenUsed) {
      next = this.token;
    } else {
      try {
        const a = await this.refresh();
        next = a?.access_token ?? null;
      } catch {
        next = null;
      }
    }
    if (!next) {
      this.unauthorizedListeners.forEach((l) => l());
      return res;
    }
    try {
      res = await doFetch(next);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") throw e;
      throw new NetworkError();
    }
    if (res.status === 401) this.unauthorizedListeners.forEach((l) => l());
    return res;
  }

  /** Gọi API JSON. Ném ApiError nếu status không 2xx. 204 trả về undefined. */
  async request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    const res = await this.raw(path, opts);
    if (!res.ok) throw await toApiError(res);
    if (res.status === 204 || res.status === 202) {
      const t = await res.text().catch(() => "");
      return (t ? JSON.parse(t) : undefined) as T;
    }
    const text = await res.text();
    return (text ? JSON.parse(text) : undefined) as T;
  }

  get<T>(path: string, opts: RequestOptions = {}) {
    return this.request<T>(path, { ...opts, method: "GET" });
  }
  post<T>(path: string, body?: unknown, opts: RequestOptions = {}) {
    return this.request<T>(path, { ...opts, method: "POST", body });
  }
  patch<T>(path: string, body?: unknown, opts: RequestOptions = {}) {
    return this.request<T>(path, { ...opts, method: "PATCH", body });
  }
  put<T>(path: string, body?: unknown, opts: RequestOptions = {}) {
    return this.request<T>(path, { ...opts, method: "PUT", body });
  }
  del<T>(path: string, body?: unknown, opts: RequestOptions = {}) {
    return this.request<T>(path, { ...opts, method: "DELETE", body });
  }

  /** Tải file (export, dữ liệu cá nhân) và kích hoạt lưu về máy. */
  async download(path: string, fallbackName: string, opts: RequestOptions = {}): Promise<void> {
    const res = await this.raw(path, { ...opts, headers: { Accept: "*/*" } });
    if (!res.ok) throw await toApiError(res);
    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition") || "";
    const m = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(cd);
    const name = m ? decodeURIComponent(m[1] || m[2]) : fallbackName;
    const href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }
}

/** Client dùng chung cho toàn ứng dụng (trình duyệt). */
export const api = new ApiClient();

/** Thông báo lỗi thân thiện từ mọi loại lỗi. */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError || e instanceof NetworkError) return e.message;
  if (e instanceof Error && e.message) return tr("error.withDetail", { detail: e.message });
  return tr("error.generic");
}
