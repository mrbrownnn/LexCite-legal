import { describe, expect, it } from "vitest";
import { validityCode, validityTone } from "./validity";

describe("validityCode", () => {
  it("prefers the language-independent code from the API", () => {
    expect(validityCode({ validity: "Còn hiệu lực", validity_code: "expired" })).toBe("expired");
    expect(validityCode({ validity: "In force until 31/12/2025", validity_code: "valid_until" })).toBe("valid_until");
  });

  it("falls back to parsing legacy Vietnamese labels", () => {
    expect(validityCode({ validity: "Còn hiệu lực" })).toBe("valid");
    expect(validityCode({ validity: "Còn hiệu lực (đã sửa đổi bởi Luật số 12/2022/QH15)" })).toBe("amended");
    expect(validityCode({ validity: "Hết hiệu lực toàn bộ" })).toBe("expired");
    expect(validityCode({ validity: "Hết hiệu lực một phần".normalize("NFD") })).toBe("expired");
    expect(validityCode({ validity: "" })).toBeNull();
    expect(validityCode({ validity: "Chưa xác định", validity_code: "bogus" })).toBeNull();
  });

  it("never shows a conditional provision as simply in force", () => {
    expect(validityCode({ validity: "", validity_code: "conditional" })).toBe("conditional");
    expect(validityTone("conditional")).toBe("amended");
  });

  it("maps codes to badge tones", () => {
    expect(validityTone("valid_until")).toBe("valid");
    expect(validityTone("amended")).toBe("amended");
    expect(validityTone(null)).toBe("unknown");
  });
});
