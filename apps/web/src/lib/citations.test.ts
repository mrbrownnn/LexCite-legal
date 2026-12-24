import { describe, expect, it } from "vitest";
import {
  citeNumberFromHref,
  displayCitation,
  extractCitedNumbers,
  linkifyCitations,
  parseCitationMarkers,
  splitCitedSources,
} from "./citations";

describe("parseCitationMarkers", () => {
  it("splits text and markers", () => {
    expect(parseCitationMarkers("Người lao động được nghỉ [1]. Xem thêm [2, 3].")).toEqual([
      { type: "text", text: "Người lao động được nghỉ " },
      { type: "cite", ns: [1], raw: "[1]" },
      { type: "text", text: ". Xem thêm " },
      { type: "cite", ns: [2, 3], raw: "[2, 3]" },
      { type: "text", text: "." },
    ]);
  });
  it("handles adjacent markers and ignores markdown links", () => {
    expect(parseCitationMarkers("a[1][2]")).toEqual([
      { type: "text", text: "a" },
      { type: "cite", ns: [1], raw: "[1]" },
      { type: "cite", ns: [2], raw: "[2]" },
    ]);
    expect(parseCitationMarkers("[1](http://x) [ab] [1]: def")).toEqual([{ type: "text", text: "[1](http://x) [ab] [1]: def" }]);
  });
  it("returns empty list for empty string", () => {
    expect(parseCitationMarkers("")).toEqual([]);
  });
});

describe("extractCitedNumbers", () => {
  it("dedupes in order and skips code", () => {
    expect(extractCitedNumbers("x [2] y [1; 2] `[9]`\n```\n[8]\n```")).toEqual([2, 1]);
  });
});

describe("linkifyCitations", () => {
  it("turns markers into cite links", () => {
    expect(linkifyCitations("Theo luật [1], [2,3].")).toBe("Theo luật [1](#cite-1), [2](#cite-2)[3](#cite-3).");
  });
  it("leaves code untouched", () => {
    expect(linkifyCitations("`[1]` and [1]\n```\n[2]\n```")).toBe("`[1]` and [1](#cite-1)\n```\n[2]\n```");
  });
  it("drops links for unknown source numbers", () => {
    const valid = new Set([1]);
    expect(linkifyCitations("a [1] b [5] c [1, 5]", valid)).toBe("a [1](#cite-1) b \\[5] c [1](#cite-1)");
  });
  it("parses href back to number", () => {
    expect(citeNumberFromHref("#cite-12")).toBe(12);
    expect(citeNumberFromHref("https://x")).toBeNull();
    expect(citeNumberFromHref(undefined)).toBeNull();
  });
});

describe("displayCitation", () => {
  const s = { citation: "Khoản 1 Điều 35 Bộ luật Lao động", citation_en: "Article 35.1, Labour Code (Khoản 1 Điều 35 Bộ luật Lao động)" };
  it("uses the English citation only for the English UI", () => {
    expect(displayCitation(s, "en")).toBe(s.citation_en);
    expect(displayCitation(s, "vi")).toBe(s.citation);
    expect(displayCitation({ citation: s.citation }, "en")).toBe(s.citation);
  });
});

describe("splitCitedSources", () => {
  const src = [1, 2, 3, 4, 5].map((n) => ({ n }));
  it("puts sources cited in the answer first, in order of appearance", () => {
    const { cited, related } = splitCitedSources(src, "A [1]. B [2][1].", [1, 2]);
    expect(cited.map((s) => s.n)).toEqual([1, 2]);
    expect(related.map((s) => s.n)).toEqual([3, 4, 5]);
  });
  it("counts only cited sources for legacy answers that were not renumbered", () => {
    const { cited, related } = splitCitedSources(src, "A [3]. B [2].", [3]);
    expect(cited.map((s) => s.n)).toEqual([3, 2]);
    expect(related).toHaveLength(3);
  });
  it("ignores markers that point outside the source list", () => {
    expect(splitCitedSources(src, "A [9].", []).cited).toEqual([]);
  });
});
