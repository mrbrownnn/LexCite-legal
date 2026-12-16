export type ValidityTone = "valid" | "amended" | "expired" | "unknown";

/** Phân loại chuỗi hiệu lực: đỏ nếu "Hết hiệu lực", vàng nếu có "sửa đổi", xanh nếu "Còn hiệu lực". */
export function validityTone(validity: string | null | undefined): ValidityTone {
  const v = (validity || "").normalize("NFC").toLocaleLowerCase("vi");
  if (!v) return "unknown";
  if (v.includes("hết hiệu lực")) return "expired";
  if (v.includes("sửa đổi")) return "amended";
  if (v.includes("còn hiệu lực") || v.includes("có hiệu lực")) return "valid";
  return "unknown";
}
