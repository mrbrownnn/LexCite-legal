// Chỉnh câu trả lời lúc hiển thị (không đổi nội dung đã lưu hay luồng RAG):
// - bỏ câu "This answer is based on Vietnamese legal texts…" mà prompt cũ yêu cầu model viết
//   (giờ dòng lưu ý duy nhất nằm dưới ô nhập; file xuất vẫn có lưu ý);
// - "06 months" -> "6 months", trừ trong trích nguyên văn “…” / "…", code, số hiệu văn bản và ngày tháng.

const LEGACY_DISCLAIMER = /^\s*(?:[-*]\s+)?_*this answer is based on vietnamese legal texts\b.*$/i;

const UNIT =
  "(?:months?|days?|working days?|years?|weeks?|hours?|times?|children|child|tháng|ngày|năm|tuần|giờ|lần|con)";
// Số có số 0 đứng đầu (01-09) đứng riêng, ngay trước đơn vị thời gian/đếm.
// Không đụng tới 45/2019/QH14, 01/07/2025, 1.000.000, 0,5…
// Không dùng lookbehind (Safari cũ không hỗ trợ): bắt ký tự đứng trước rồi trả lại nguyên.
const LEADING_ZERO = new RegExp(`(^|[^\\p{L}\\p{N}/.,:-])0(\\d)(?=\\s+${UNIT}(?![\\p{L}]))`, "gu");

function fixNumbers(plain: string): string {
  return plain.replace(LEADING_ZERO, "$1$2");
}

/** Áp dụng `fn` cho phần nằm ngoài trích dẫn nguyên văn và code nội dòng. */
function outsideQuotes(line: string, fn: (s: string) => string): string {
  const parts = line.split(/(“[^”]*”|"[^"\n]*"|`[^`]*`)/);
  return parts.map((p, i) => (i % 2 === 1 ? p : fn(p))).join("");
}

export function tidyAnswer(markdown: string): string {
  let inFence = false;
  const out: string[] = [];
  for (const line of markdown.split("\n")) {
    if (/^\s*(```|~~~)/.test(line)) {
      inFence = !inFence;
      out.push(line);
      continue;
    }
    if (inFence) {
      out.push(line);
      continue;
    }
    if (LEGACY_DISCLAIMER.test(line)) continue;
    // Dòng trích dẫn khối (> …) là nguyên văn: giữ nguyên.
    out.push(/^\s*>/.test(line) ? line : outsideQuotes(line, fixNumbers));
  }
  return out.join("\n").replace(/\n{3,}$/, "\n").trimEnd();
}
