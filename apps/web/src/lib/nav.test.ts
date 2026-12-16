import { describe, expect, it } from "vitest";
import { safeNext } from "./nav";

describe("safeNext", () => {
  it("allows internal paths only", () => {
    expect(safeNext("/chat/abc")).toBe("/chat/abc");
    expect(safeNext("https://evil.example")).toBe("/chat");
    expect(safeNext("//evil.example")).toBe("/chat");
    expect(safeNext("/\\evil")).toBe("/chat");
    expect(safeNext(null, "/x")).toBe("/x");
    expect(safeNext("/login?next=/a")).toBe("/chat");
  });
});
