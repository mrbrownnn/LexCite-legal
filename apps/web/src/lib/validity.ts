import type { PlainKey } from "@/lib/i18n/core";
import type { Source } from "@/lib/types";

export type ValidityCode = "valid" | "amended" | "valid_until" | "conditional" | "expired";
export type ValidityTone = "valid" | "amended" | "expired" | "unknown";

export const VALIDITY_CODES: readonly ValidityCode[] = ["valid", "amended", "valid_until", "conditional", "expired"];

export const VALIDITY_LABELS: Record<ValidityCode, PlainKey> = {
  valid: "validity.valid",
  amended: "validity.amended",
  valid_until: "validity.validUntil",
  conditional: "validity.conditional",
  expired: "validity.expired",
};

function isCode(v: unknown): v is ValidityCode {
  return typeof v === "string" && (VALIDITY_CODES as readonly string[]).includes(v);
}

/**
 * Mã hiệu lực của một nguồn. Ưu tiên `validity_code` do API trả về (không phụ thuộc ngôn ngữ);
 * chỉ tin nhắn cũ (lưu trước khi có mã) mới phải đoán từ nhãn tiếng Việt.
 */
export function validityCode(source: Pick<Source, "validity" | "validity_code">): ValidityCode | null {
  if (isCode(source.validity_code)) return source.validity_code;
  const v = (source.validity || "").normalize("NFC").toLocaleLowerCase("vi");
  if (!v) return null;
  if (v.includes("có điều kiện") || v.includes("conditionally")) return "conditional";
  if (v.includes("hết hiệu lực") || v.includes("expired")) return "expired";
  if (v.includes("sửa đổi") || v.includes("amended")) return "amended";
  if (v.includes("hiệu lực đến") || v.includes("in force until")) return "valid_until";
  if (v.includes("còn hiệu lực") || v.includes("có hiệu lực") || v.includes("in force")) return "valid";
  return null;
}

export function validityTone(code: ValidityCode | null): ValidityTone {
  if (!code) return "unknown";
  if (code === "conditional") return "amended"; // cùng màu cảnh báo: đọc lưu ý trước khi áp dụng
  return code === "valid_until" ? "valid" : code;
}
