import { afterEach, describe, expect, it } from "vitest";
import { applyConvEvent, CHANNEL_NAME, createConvSync, STORAGE_KEY, type ConvEvent, type ConvSync } from "./convSync";

const A = { id: "a", title: "Hợp đồng lao động", updated_at: "2026-12-01T00:00:00Z" };
const B = { id: "b", title: "Thuế TNCN", updated_at: "2026-12-02T00:00:00Z" };

const tick = () => new Promise((r) => setTimeout(r, 20));

describe("applyConvEvent", () => {
  it("adds, renames and deletes", () => {
    expect(applyConvEvent([A], { type: "created", conv: B })).toEqual([B, A]);
    expect(applyConvEvent([B, A], { type: "created", conv: { ...B, title: "mới" } })).toEqual([{ ...B, title: "mới" }, A]);
    expect(applyConvEvent([A, B], { type: "renamed", id: "b", title: "Đổi tên" })).toEqual([A, { ...B, title: "Đổi tên" }]);
    expect(applyConvEvent([A, B], { type: "deleted", id: "a" })).toEqual([B]);
    expect(applyConvEvent(null, { type: "deleted", id: "a" })).toBeNull();
  });
});

describe("createConvSync (BroadcastChannel)", () => {
  const open: ConvSync[] = [];
  afterEach(() => {
    open.splice(0).forEach((s) => s.close());
  });

  it("delivers events to other tabs of the same user only, never to itself", async () => {
    const got1: ConvEvent[] = [];
    const got2: ConvEvent[] = [];
    const other: ConvEvent[] = [];
    open.push(createConvSync("u1", (e) => got1.push(e)));
    const tab2 = createConvSync("u1", (e) => got2.push(e));
    open.push(tab2, createConvSync("u2", (e) => other.push(e)));

    tab2.publish({ type: "renamed", id: "a", title: "Tên mới" });
    await tick();
    expect(got1).toEqual([{ type: "renamed", id: "a", title: "Tên mới" }]);
    expect(got2).toEqual([]);
    expect(other).toEqual([]);
  });

  it("strips unknown fields (no token can leak) and ignores malformed messages", async () => {
    const got: ConvEvent[] = [];
    const seen: unknown[] = [];
    const spy = new BroadcastChannel(CHANNEL_NAME);
    spy.onmessage = (e) => seen.push(e.data);
    open.push(createConvSync("u1", (e) => got.push(e)));
    const tab2 = createConvSync("u1", () => {});
    open.push(tab2);

    const ev = { type: "created", conv: { ...A, access_token: "eyJsecret" } } as unknown as ConvEvent;
    tab2.publish(ev);
    spy.postMessage({ uid: "u1", nonce: "x", ev: { type: "deleted" } });
    spy.postMessage("rác");
    await tick();
    spy.close();
    expect(got).toEqual([{ type: "created", conv: A }]);
    expect(JSON.stringify(seen)).not.toContain("eyJ");
    expect(JSON.stringify(seen)).not.toContain("token");
  });
});

describe("createConvSync (storage fallback)", () => {
  function fakeWindow() {
    const listeners = new Set<(e: Event) => void>();
    return {
      target: {
        addEventListener: (_: string, l: EventListenerOrEventListenerObject) => listeners.add(l as (e: Event) => void),
        removeEventListener: (_: string, l: EventListenerOrEventListenerObject) =>
          listeners.delete(l as (e: Event) => void),
      } as unknown as Window,
      fire: (key: string, newValue: string | null) =>
        listeners.forEach((l) => l({ key, newValue } as unknown as Event)),
      count: () => listeners.size,
    };
  }

  it("writes then removes the key, and other tabs receive the storage event", () => {
    const writes: [string, string][] = [];
    const store = new Map<string, string>();
    const storage = {
      setItem: (k: string, v: string) => {
        writes.push([k, v]);
        store.set(k, v);
      },
      removeItem: (k: string) => store.delete(k),
    };
    const w1 = fakeWindow();
    const w2 = fakeWindow();
    const got: ConvEvent[] = [];
    const tab1 = createConvSync("u1", () => {}, { createChannel: null, storage, target: w1.target });
    const tab2 = createConvSync("u1", (e) => got.push(e), { createChannel: null, storage, target: w2.target });

    tab1.publish({ type: "deleted", id: "a" });
    expect(store.size).toBe(0); // không để lại dữ liệu
    expect(writes).toHaveLength(1);
    expect(writes[0][0]).toBe(STORAGE_KEY);
    // trình duyệt phát sự kiện storage ở tab khác
    w2.fire(STORAGE_KEY, writes[0][1]);
    w2.fire("other-key", writes[0][1]);
    w2.fire(STORAGE_KEY, "{hỏng");
    expect(got).toEqual([{ type: "deleted", id: "a" }]);

    tab2.close();
    expect(w2.count()).toBe(0);
    tab1.close();
  });
});
