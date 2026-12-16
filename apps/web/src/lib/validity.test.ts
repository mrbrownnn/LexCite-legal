import { describe, expect, it } from "vitest";
import { validityTone } from "./validity";

describe("validityTone", () => {
  it("classifies validity strings", () => {
    expect(validityTone("Còn hiệu lực")).toBe("valid");
    expect(validityTone("Còn hiệu lực (đã sửa đổi bởi Luật số 12/2022/QH15)")).toBe("amended");
    expect(validityTone("Hết hiệu lực toàn bộ")).toBe("expired");
    expect(validityTone("Hết hiệu lực một phần".normalize("NFD"))).toBe("expired");
    expect(validityTone("")).toBe("unknown");
    expect(validityTone("Chưa xác định")).toBe("unknown");
  });
});
