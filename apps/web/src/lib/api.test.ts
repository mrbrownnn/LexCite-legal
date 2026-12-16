import { describe, expect, it, vi } from "vitest";
import { ApiClient, ApiError, NetworkError } from "./api";

function json(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

const user = { id: "u", email: "a@example.com", name: "A", email_verified: true, totp_enabled: false, is_admin: false };

describe("ApiClient", () => {
  it("single-flights concurrent refreshes and retries each 401 once", async () => {
    let refreshCalls = 0;
    let resolveRefresh!: () => void;
    const gate = new Promise<void>((r) => (resolveRefresh = r));
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/auth/refresh")) {
        refreshCalls++;
        await gate;
        return json(200, { access_token: "new", expires_in: 900, user });
      }
      const auth = new Headers(init?.headers).get("Authorization");
      if (auth === "Bearer new") return json(200, { ok: url });
      return json(401, { error: "unauthorized", message: "hết hạn" });
    });
    const client = new ApiClient({ fetch: fetchMock as unknown as typeof fetch });
    client.setAuth({ access_token: "old", expires_in: 900, user });

    const p = Promise.all([client.get("/a"), client.get("/b"), client.get("/c")]);
    await new Promise((r) => setTimeout(r, 10));
    resolveRefresh();
    const results = await p;
    expect(refreshCalls).toBe(1);
    expect(results).toEqual([{ ok: "/api/v1/a" }, { ok: "/api/v1/b" }, { ok: "/api/v1/c" }]);
    expect(client.getToken()).toBe("new");
  });

  it("does not refresh again if token changed while request was in flight", async () => {
    let refreshCalls = 0;
    const client = new ApiClient({
      fetch: (async (url: string, init?: RequestInit) => {
        if (url.endsWith("/auth/refresh")) {
          refreshCalls++;
          return json(200, { access_token: "t2", expires_in: 900, user });
        }
        const auth = new Headers(init?.headers).get("Authorization");
        if (auth === "Bearer t1") {
          // giả lập một refresh khác hoàn tất trong lúc chờ
          client.setAuth({ access_token: "t2", expires_in: 900, user });
          return json(401, { error: "unauthorized" });
        }
        return json(200, { auth });
      }) as unknown as typeof fetch,
    });
    client.setAuth({ access_token: "t1", expires_in: 900, user });
    expect(await client.get("/x")).toEqual({ auth: "Bearer t2" });
    expect(refreshCalls).toBe(0);
  });

  it("notifies unauthorized and throws when refresh fails", async () => {
    const onUnauth = vi.fn();
    const onAuth = vi.fn();
    const client = new ApiClient({
      fetch: (async (url: string) =>
        url.endsWith("/auth/refresh") ? json(401, { error: "unauthorized" }) : json(401, { error: "unauthorized", message: "Hết phiên" })) as unknown as typeof fetch,
    });
    client.onUnauthorized(onUnauth);
    client.onAuthChange(onAuth);
    await expect(client.get("/me")).rejects.toMatchObject({ status: 401, code: "unauthorized", message: "Hết phiên" });
    expect(onUnauth).toHaveBeenCalledTimes(1);
    expect(onAuth).toHaveBeenLastCalledWith(null);
  });

  it("retries only once even if the retry also 401s", async () => {
    let calls = 0;
    const onUnauth = vi.fn();
    const client = new ApiClient({
      fetch: (async (url: string) => {
        if (url.endsWith("/auth/refresh")) return json(200, { access_token: "n", expires_in: 900, user });
        calls++;
        return json(401, { error: "unauthorized" });
      }) as unknown as typeof fetch,
    });
    client.onUnauthorized(onUnauth);
    await expect(client.get("/x")).rejects.toBeInstanceOf(ApiError);
    expect(calls).toBe(2);
    expect(onUnauth).toHaveBeenCalledTimes(1);
  });

  it("does not refresh for auth:false requests", async () => {
    const fetchMock = vi.fn(async () => json(401, { error: "invalid_credentials", message: "Sai" }));
    const client = new ApiClient({ fetch: fetchMock as unknown as typeof fetch });
    await expect(client.post("/auth/login", { email: "x" }, { auth: false })).rejects.toMatchObject({ code: "invalid_credentials" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("parses rate limit errors with retry_after from header", async () => {
    const client = new ApiClient({
      fetch: (async () => json(429, { error: "rate_limited", message: "Chậm lại" }, { "Retry-After": "12" })) as unknown as typeof fetch,
    });
    const err = (await client.get("/x").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.retryAfter).toBe(12);
  });

  it("returns undefined for 204 and wraps network failures", async () => {
    const ok = new ApiClient({ fetch: (async () => new Response(null, { status: 204 })) as unknown as typeof fetch });
    expect(await ok.del("/x")).toBeUndefined();
    const down = new ApiClient({
      fetch: (async () => {
        throw new TypeError("fetch failed");
      }) as unknown as typeof fetch,
    });
    await expect(down.get("/x")).rejects.toBeInstanceOf(NetworkError);
    await expect(down.refresh()).rejects.toBeInstanceOf(NetworkError);
  });

  it("builds query strings and JSON bodies", async () => {
    const fetchMock = vi.fn(async (...args: [string, RequestInit?]) => (void args, json(200, {})));
    const client = new ApiClient({ fetch: fetchMock as unknown as typeof fetch });
    await client.get("/admin/users", { query: { q: "nguyễn", empty: "" } });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/admin/users?q=nguy%E1%BB%85n");
    await client.post("/x", { a: 1 });
    const init = fetchMock.mock.calls[1][1]!;
    expect(init.body).toBe('{"a":1}');
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });
});
