import { describe, expect, it } from "vitest";
import { findHighlightRanges, highlightSegments } from "./highlight";

const ARTICLE =
  "Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động của người lao động\n" +
  "1. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước cho người sử dụng lao động như sau:\n" +
  "a) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn;";

describe("highlightSegments", () => {
  it("marks a Vietnamese substring", () => {
    const segs = highlightSegments(ARTICLE, ["Ít nhất 45 ngày"]);
    expect(segs.filter((s) => s.mark).map((s) => s.text)).toEqual(["Ít nhất 45 ngày"]);
    expect(segs.map((s) => s.text).join("")).toBe(ARTICLE);
  });

  it("is case-insensitive and whitespace-tolerant", () => {
    const segs = highlightSegments(ARTICLE, ["người lao động có quyền   đơn phương"]);
    expect(segs.filter((s) => s.mark).map((s) => s.text)).toEqual(["Người lao động có quyền đơn phương"]);
  });

  it("matches across a line break in the source", () => {
    const segs = highlightSegments("phải báo trước\ncho người sử dụng", ["báo trước cho người"]);
    expect(segs.filter((s) => s.mark).map((s) => s.text)).toEqual(["báo trước\ncho người"]);
  });

  it("normalizes NFD (decomposed) input to NFC", () => {
    const nfd = "Người lao động".normalize("NFD");
    const segs = highlightSegments(ARTICLE, [nfd]);
    expect(segs.filter((s) => s.mark).length).toBeGreaterThan(0);
  });

  it("merges overlapping and adjacent highlights", () => {
    const text = "abcdefghij";
    expect(findHighlightRanges(text, ["bcde", "defg", "gh"])).toEqual([[1, 8]]);
    expect(highlightSegments(text, ["bcde", "defg"])).toEqual([
      { text: "a", mark: false },
      { text: "bcdefg", mark: true },
      { text: "hij", mark: false },
    ]);
  });

  it("ignores missing, empty and too-short substrings", () => {
    expect(highlightSegments("Không có gì", ["không tồn tại", "", " ", "a"])).toEqual([{ text: "Không có gì", mark: false }]);
  });

  it("marks every occurrence", () => {
    const segs = highlightSegments("lao động và lao động", ["lao động"]);
    expect(segs.filter((s) => s.mark)).toHaveLength(2);
  });

  it("handles empty text", () => {
    expect(highlightSegments("", ["x"])).toEqual([{ text: "", mark: false }]);
  });
});

describe("point chunks (clause header + point)", () => {
  const ART48 =
    "Điều 48. Nguyên tắc giảm trừ gia cảnh\n" +
    "1. Giảm trừ gia cảnh cho bản thân người nộp thuế.\n" +
    "2. Giảm trừ gia cảnh cho người phụ thuộc\n" +
    "a) Người nộp thuế được tính giảm trừ cho người phụ thuộc;\n" +
    "b) Khi người nộp thuế đăng ký người phụ thuộc;\n" +
    "c) Trường hợp nhiều người nộp thuế có chung người phụ thuộc.";

  it("marks the clause header and the cited point, not the points in between", () => {
    const segs = highlightSegments(ART48, [
      "2. Giảm trừ gia cảnh cho người phụ thuộc\nc) Trường hợp nhiều người nộp thuế có chung người phụ thuộc.",
    ]);
    expect(segs.filter((s) => s.mark).map((s) => s.text)).toEqual([
      "2. Giảm trừ gia cảnh cho người phụ thuộc",
      "c) Trường hợp nhiều người nộp thuế có chung người phụ thuộc.",
    ]);
  });

  it("marks nothing when one line of the passage is not in the article", () => {
    const segs = highlightSegments(ART48, ["2. Giảm trừ gia cảnh cho người phụ thuộc\nd) Điểm không có trong Điều."]);
    expect(segs.some((s) => s.mark)).toBe(false);
  });

  it("does not match lines out of order", () => {
    const segs = highlightSegments(ART48, ["c) Trường hợp nhiều người nộp thuế\n2. Giảm trừ gia cảnh cho người phụ thuộc"]);
    expect(segs.some((s) => s.mark)).toBe(false);
  });
});
