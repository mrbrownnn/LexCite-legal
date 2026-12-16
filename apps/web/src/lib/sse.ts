// Bộ phân tích Server-Sent Events chạy trên luồng fetch (POST nên không dùng được EventSource).
// Tuân theo đặc tả WHATWG: dòng kết thúc bằng \n, \r\n hoặc \r; nhiều dòng `data:` nối bằng \n;
// dòng bắt đầu bằng ":" là chú thích; sự kiện kết thúc bằng một dòng trống.

export type RawSSEEvent = { event: string; data: string; id?: string; retry?: number };

export class SSEParser {
  private buffer = "";
  private eventType = "";
  private dataLines: string[] = [];
  private lastId: string | undefined;
  private retry: number | undefined;
  private pendingCR = false;

  /** Nạp một đoạn văn bản (có thể bị cắt ở bất kỳ vị trí nào) và trả về các sự kiện hoàn chỉnh. */
  feed(chunk: string): RawSSEEvent[] {
    const out: RawSSEEvent[] = [];
    let text = chunk;
    // "\r" ở cuối đoạn trước + "\n" ở đầu đoạn này là một lần xuống dòng duy nhất.
    if (this.pendingCR) {
      this.pendingCR = false;
      if (text.startsWith("\n")) text = text.slice(1);
    }
    this.buffer += text;

    let start = 0;
    for (let i = 0; i < this.buffer.length; i++) {
      const ch = this.buffer[i];
      if (ch !== "\n" && ch !== "\r") continue;
      const line = this.buffer.slice(start, i);
      if (ch === "\r") {
        if (i + 1 < this.buffer.length) {
          if (this.buffer[i + 1] === "\n") i++;
        } else {
          this.pendingCR = true;
        }
      }
      start = i + 1;
      const ev = this.processLine(line);
      if (ev) out.push(ev);
    }
    this.buffer = this.buffer.slice(start);
    return out;
  }

  /** Gọi khi luồng kết thúc: phát sự kiện cuối nếu máy chủ quên dòng trống. */
  flush(): RawSSEEvent[] {
    const out: RawSSEEvent[] = [];
    if (this.buffer.length > 0) {
      const ev = this.processLine(this.buffer);
      this.buffer = "";
      if (ev) out.push(ev);
    }
    const ev = this.dispatch();
    if (ev) out.push(ev);
    return out;
  }

  private processLine(line: string): RawSSEEvent | null {
    if (line === "") return this.dispatch();
    if (line.startsWith(":")) return null; // chú thích / keep-alive
    const colon = line.indexOf(":");
    let field: string;
    let value: string;
    if (colon === -1) {
      field = line;
      value = "";
    } else {
      field = line.slice(0, colon);
      value = line.slice(colon + 1);
      if (value.startsWith(" ")) value = value.slice(1);
    }
    switch (field) {
      case "event":
        this.eventType = value;
        break;
      case "data":
        this.dataLines.push(value);
        break;
      case "id":
        if (!value.includes("\0")) this.lastId = value;
        break;
      case "retry":
        if (/^\d+$/.test(value)) this.retry = parseInt(value, 10);
        break;
      default:
        break; // trường không biết: bỏ qua
    }
    return null;
  }

  private dispatch(): RawSSEEvent | null {
    if (this.dataLines.length === 0) {
      this.eventType = "";
      return null;
    }
    const ev: RawSSEEvent = {
      event: this.eventType || "message",
      data: this.dataLines.join("\n"),
    };
    if (this.lastId !== undefined) ev.id = this.lastId;
    if (this.retry !== undefined) ev.retry = this.retry;
    this.eventType = "";
    this.dataLines = [];
    return ev;
  }
}

/** Các sự kiện của luồng trả lời (xem docs/api.md). */
export type ChatStreamEvent =
  | { type: "user_message"; data: { id: string } }
  | { type: "understanding"; data: import("./types").Understanding }
  | { type: "sources"; data: { sources: import("./types").Source[] } }
  | { type: "token"; data: { text: string } }
  | { type: "replace"; data: { text: string } }
  | { type: "final"; data: import("./types").FinalEvent }
  | { type: "error"; data: { error: string; message: string } }
  | { type: "unknown"; event: string; data: unknown };

const KNOWN = new Set(["user_message", "understanding", "sources", "token", "replace", "final", "error"]);

/** Chuyển sự kiện thô thành sự kiện có kiểu; JSON hỏng hoặc loại lạ trả về `unknown`. */
export function toChatEvent(raw: RawSSEEvent): ChatStreamEvent {
  let data: unknown;
  try {
    data = JSON.parse(raw.data);
  } catch {
    return { type: "unknown", event: raw.event, data: raw.data };
  }
  if (!KNOWN.has(raw.event) || data === null || typeof data !== "object") {
    return { type: "unknown", event: raw.event, data };
  }
  return { type: raw.event, data } as ChatStreamEvent;
}

/** Đọc toàn bộ luồng SSE từ một ReadableStream byte, gọi `onEvent` cho từng sự kiện. */
export async function readSSEStream(
  body: ReadableStream<Uint8Array>,
  onEvent: (ev: ChatStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8");
  const parser = new SSEParser();
  const onAbort = () => {
    reader.cancel().catch(() => undefined);
  };
  signal?.addEventListener("abort", onAbort);
  try {
    for (;;) {
      if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
      const { value, done } = await reader.read();
      if (done) break;
      // stream: true giữ lại byte UTF-8 bị cắt đôi (chữ tiếng Việt nhiều byte)
      for (const ev of parser.feed(decoder.decode(value, { stream: true }))) onEvent(toChatEvent(ev));
    }
    const tail = decoder.decode();
    if (tail) for (const ev of parser.feed(tail)) onEvent(toChatEvent(ev));
    for (const ev of parser.flush()) onEvent(toChatEvent(ev));
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
  } finally {
    signal?.removeEventListener("abort", onAbort);
    try {
      reader.releaseLock();
    } catch {
      /* đã hủy */
    }
  }
}
