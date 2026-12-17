import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  clearGuest,
  guestClaimField,
  guestConversationId,
  guestHeaders,
  guestNext,
  guestToken,
  rememberGuestConversation,
} from "./guest";

class MemoryStorage {
  data = new Map<string, string>();
  getItem(k: string) {
    return this.data.has(k) ? this.data.get(k)! : null;
  }
  setItem(k: string, v: string) {
    this.data.set(k, v);
  }
  removeItem(k: string) {
    this.data.delete(k);
  }
}

const g = globalThis as unknown as { window?: { localStorage: MemoryStorage } };

describe("guest session storage", () => {
  beforeEach(() => {
    g.window = { localStorage: new MemoryStorage() };
  });
  afterEach(() => {
    delete g.window;
  });

  it("has no token by default", () => {
    expect(guestToken()).toBeNull();
    expect(guestHeaders()).toEqual({});
    expect(guestClaimField()).toEqual({});
    expect(guestNext("/chat")).toBe("/chat");
  });

  it("keeps token and conversation for signup", () => {
    const exp = new Date(Date.now() + 3600_000).toISOString();
    g.window!.localStorage.setItem("lq_guest", JSON.stringify({ token: "g1:abc:1.sig", expiresAt: exp }));
    expect(guestHeaders()).toEqual({ "X-Guest-Token": "g1:abc:1.sig" });
    rememberGuestConversation("c-1");
    expect(guestConversationId()).toBe("c-1");
    expect(guestNext("/chat")).toBe("/chat/c-1");
    expect(guestClaimField()).toEqual({ guest_token: "g1:abc:1.sig" });
    clearGuest();
    expect(guestToken()).toBeNull();
  });

  it("drops expired tokens", () => {
    const exp = new Date(Date.now() - 1000).toISOString();
    g.window!.localStorage.setItem("lq_guest", JSON.stringify({ token: "old", expiresAt: exp }));
    expect(guestToken()).toBeNull();
    expect(g.window!.localStorage.getItem("lq_guest")).toBeNull();
  });
});
