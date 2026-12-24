import { describe, expect, it } from "vitest";
import { rehypeCiteNowrap } from "./rehypeCiteNowrap";

const cite = (n: number) => ({ type: "element", tagName: "a", properties: { href: `#cite-${n}` }, children: [{ type: "text", value: String(n) }] });
const text = (value: string) => ({ type: "text", value });

function run(children: object[]) {
  const tree = { type: "root", children: [{ type: "element", tagName: "p", properties: {}, children }] };
  rehypeCiteNowrap()(tree as never);
  return (tree.children[0] as { children: { type: string; tagName?: string; value?: string; children?: { value?: string; type: string }[] }[] }).children;
}

describe("rehypeCiteNowrap", () => {
  it("keeps the full stop with the chip", () => {
    const out = run([text("45 days "), cite(1), text(". Next sentence")]);
    expect(out[0]).toEqual(text("45 "));
    expect(out[1].tagName).toBe("span");
    expect(out[1].children?.map((c) => c.value ?? "chip")).toEqual(["days ", "chip", "."]);
    expect(out[2]).toEqual(text(" Next sentence"));
  });

  it("groups consecutive chips and trailing punctuation", () => {
    const out = run([text("as noted, see "), cite(1), cite(3), text("),")]);
    expect(out).toHaveLength(2);
    expect(out[1].children).toHaveLength(4);
    expect(out[1].children?.[3]).toEqual(text("),"));
  });

  it("wraps a chip with no punctuation after it", () => {
    const out = run([cite(2), text(" and more")]);
    expect(out[0].tagName).toBe("span");
    expect(out[1]).toEqual(text(" and more"));
  });

  it("leaves paragraphs without chips alone", () => {
    const out = run([text("plain")]);
    expect(out).toEqual([text("plain")]);
  });
});
