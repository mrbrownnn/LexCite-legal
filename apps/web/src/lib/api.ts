// Client gọi API: access token chỉ nằm trong bộ nhớ; refresh token nằm trong cookie HttpOnly.
// - Refresh "single-flight": nhiều lời gọi 401 cùng lúc dùng chung một promise refresh.
// - Gặp 401: thử refresh đúng một lần rồi gọi lại; thất bại thì báo `onUnauthorized`.

import type { AuthResponse } from "./types";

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
  constructor(message = "Không kết nối được máy chủ. Bạn kiểm tra mạng rồi thử lại nhé.") {
    super(message);
    this.name = "NetworkError";
  }
}

const DEFAULT_MESSAGES: Record<string, string> = {
  invalid_credentials: "Email hoặc mật khẩu chưa đúng.",
  totp_required: "Vui lòng nhập mã xác thực 2 bước.",
  invalid_totp: "Mã xác thực chưa đúng, bạn thử lại nhé.",
  email_taken: "Email này đã được đăng ký.",
  weak_password: "Mật khẩu quá yếu (tối thiểu 8 ký tự).",
  unauthorized: "Phiên đăng nhập đã hết hạn, bạn đăng nhập lại nhé.",
  forbidden: "Bạn không có quyền thực hiện thao tác này.",
  plan_required: "Tính năng này cần gói cao hơn.",
  rate_limited: "Bạn thao tác hơi nhanh, chờ một chút rồi thử lại nhé.",
  quota_exceeded: "Bạn đã dùng hết lượt hỏi hôm nay.",
  not_found: "Không tìm thấy dữ liệu.",
  validation_error: "Dữ liệu chưa hợp lệ.",
  email_not_verified: "Bạn cần xác minh email trước.",
  invalid_token: "Liên kết không hợp lệ hoặc đã hết hạn.",
  payload_too_large: "Tệp quá lớn (tối đa 10 MB).",
  internal_error: "Máy chủ đang gặp sự cố, bạn thử lại sau ít phút nhé.",
};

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
  let message = typeof body.message === "string" && body.message ? body.message : DEFAULT_MESSAGES[code];
  if (!message) {
    message =
      res.status >= 500
        ? "Máy chủ đang gặp sự cố, bạn thử lại sau ít phút nhé."
        : `Có lỗi xảy ra (mã ${res.status}).`;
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
          headers: { Accept: "application/json" },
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
  if (e instanceof Error && e.message) return "Có lỗi xảy ra: " + e.message;
  return "Có lỗi xảy ra, bạn thử lại nhé.";
}
