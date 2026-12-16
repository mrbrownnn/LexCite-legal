import { describe, expect, it } from "vitest";
import { readSSEStream, SSEParser, toChatEvent, type ChatStreamEvent } from "./sse";

function feedAll(chunks: string[]) {
  const p = new SSEParser();
  const out = chunks.flatMap((c) => p.feed(c));
  return [...out, ...p.flush()];
}

describe("SSEParser", () => {
  it("parses a simple event", () => {
    expect(feedAll(['event: token\ndata: {"text":"Xin"}\n\n'])).toEqual([{ event: "token", data: '{"text":"Xin"}' }]);
  });

  it("handles every possible chunk boundary", () => {
    const stream =
      'event: user_message\ndata: {"id":"u1"}\n\n' +
      'event: token\ndata: {"text":"Người lao động"}\n\n' +
      ": keep-alive\n\n" +
      'event: final\ndata: {"message_id":"m1"}\n\n';
    const whole = feedAll([stream]);
    expect(whole.map((e) => e.event)).toEqual(["user_message", "token", "final"]);
    for (let i = 0; i <= stream.length; i++) {
      expect(feedAll([stream.slice(0, i), stream.slice(i)])).toEqual(whole);
    }
    // từng ký tự một
    expect(feedAll(stream.split(""))).toEqual(whole);
  });

  it("joins multi-line data with newlines", () => {
    expect(feedAll(["event: token\ndata: dòng 1\ndata: dòng 2\ndata:\n\n"])).toEqual([
      { event: "token", data: "dòng 1\ndòng 2\n" },
    ]);
  });

  it("supports CRLF and CR line endings, including CR split across chunks", () => {
    const crlf = 'event: token\r\ndata: {"text":"a"}\r\n\r\n';
    expect(feedAll([crlf])).toEqual([{ event: "token", data: '{"text":"a"}' }]);
    for (let i = 0; i <= crlf.length; i++) {
      expect(feedAll([crlf.slice(0, i), crlf.slice(i)])).toEqual([{ event: "token", data: '{"text":"a"}' }]);
    }
    expect(feedAll(["event: x\rdata: 1\r\r"])).toEqual([{ event: "x", data: "1" }]);
  });

  it("defaults event type to message, ignores comments and unknown fields, keeps id/retry", () => {
    expect(feedAll([": comment\nfoo: bar\nid: 7\nretry: 1000\ndata: hi\n\n"])).toEqual([
      { event: "message", data: "hi", id: "7", retry: 1000 },
    ]);
  });

  it("does not dispatch events without data and resets event type", () => {
    expect(feedAll(["event: ping\n\ndata: x\n\n"])).toEqual([{ event: "message", data: "x" }]);
  });

  it("only strips one leading space after colon", () => {
    expect(feedAll(["data:  two\n\n"])).toEqual([{ event: "message", data: " two" }]);
  });

  it("flushes a trailing event without blank line", () => {
    expect(feedAll(['event: final\ndata: {"a":1}'])).toEqual([{ event: "final", data: '{"a":1}' }]);
  });
});

describe("toChatEvent", () => {
  it("types known events", () => {
    expect(toChatEvent({ event: "token", data: '{"text":"x"}' })).toEqual({ type: "token", data: { text: "x" } });
  });
  it("maps unknown events and bad JSON to unknown", () => {
    expect(toChatEvent({ event: "metrics", data: '{"a":1}' })).toEqual({ type: "unknown", event: "metrics", data: { a: 1 } });
    expect(toChatEvent({ event: "token", data: "not json" })).toEqual({ type: "unknown", event: "token", data: "not json" });
  });
});

describe("readSSEStream", () => {
  it("decodes UTF-8 split across byte chunks", async () => {
    const text = 'event: token\ndata: {"text":"Điều 35 — hiệu lực"}\n\nevent: weird\ndata: {}\n\n';
    const bytes = new TextEncoder().encode(text);
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        for (let i = 0; i < bytes.length; i += 3) c.enqueue(bytes.slice(i, i + 3));
        c.close();
      },
    });
    const events: ChatStreamEvent[] = [];
    await readSSEStream(body, (e) => events.push(e));
    expect(events).toEqual([
      { type: "token", data: { text: "Điều 35 — hiệu lực" } },
      { type: "unknown", event: "weird", data: {} },
    ]);
  });

  it("rejects with AbortError when aborted", async () => {
    const ctrl = new AbortController();
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode('event: token\ndata: {"text":"a"}\n\n'));
      },
    });
    const p = readSSEStream(body, () => ctrl.abort(), ctrl.signal);
    await expect(p).rejects.toMatchObject({ name: "AbortError" });
  });
});
