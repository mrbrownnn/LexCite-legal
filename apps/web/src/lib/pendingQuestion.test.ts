import { describe, expect, it } from "vitest";
import { cleanQuestion, MAX_QUESTION_CHARS, setPendingQuestion, takePendingQuestion } from "./pendingQuestion";

function memory() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
    size: () => m.size,
  };
}

describe("pendingQuestion", () => {
  it("chuẩn hóa khoảng trắng, cắt độ dài, bỏ câu rỗng", () => {
    expect(cleanQuestion("  Nghỉ   việc\n báo trước? ")).toBe("Nghỉ việc báo trước?");
    expect(cleanQuestion("   ")).toBeNull();
    expect(cleanQuestion("a".repeat(MAX_QUESTION_CHARS + 50))).toHaveLength(MAX_QUESTION_CHARS);
  });

  it("chỉ lấy được một lần", () => {
    const s = memory();
    expect(setPendingQuestion("Thử việc tối đa bao lâu?", s)).toBe(true);
    expect(takePendingQuestion(s)).toBe("Thử việc tối đa bao lâu?");
    expect(takePendingQuestion(s)).toBeNull();
    expect(s.size()).toBe(0);
  });

  it("không lưu câu rỗng, không lỗi khi không có storage", () => {
    const s = memory();
    expect(setPendingQuestion("  ", s)).toBe(false);
    expect(setPendingQuestion("x", null)).toBe(false);
    expect(takePendingQuestion(null)).toBeNull();
  });

  it("storage ném lỗi (chế độ riêng tư) -> bỏ qua êm", () => {
    const broken = {
      getItem: () => {
        throw new Error("denied");
      },
      setItem: () => {
        throw new Error("denied");
      },
      removeItem: () => undefined,
    };
    expect(setPendingQuestion("x", broken)).toBe(false);
    expect(takePendingQuestion(broken)).toBeNull();
  });
});
