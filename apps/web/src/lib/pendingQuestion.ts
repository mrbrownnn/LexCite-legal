// Câu hỏi gõ ở trang chủ được chuyển sang trang dùng thử / chat qua sessionStorage (không đưa vào URL để câu hỏi
// không nằm trong log máy chủ, lịch sử trình duyệt hay header Referer). Chỉ dùng một lần.

const KEY = "lq_pending_q";
export const MAX_QUESTION_CHARS = 2000;

type Storage = Pick<globalThis.Storage, "getItem" | "setItem" | "removeItem">;

function store(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

/** Chuẩn hóa câu hỏi: bỏ khoảng trắng thừa, cắt theo giới hạn; rỗng -> null. */
export function cleanQuestion(text: string): string | null {
  const q = text.replace(/\s+/g, " ").trim().slice(0, MAX_QUESTION_CHARS);
  return q ? q : null;
}

export function setPendingQuestion(text: string, s: Storage | null = store()): boolean {
  const q = cleanQuestion(text);
  if (!q || !s) return false;
  try {
    s.setItem(KEY, q);
    return true;
  } catch {
    return false;
  }
}

/** Lấy rồi xóa câu hỏi đang chờ (gọi đúng một lần khi giao diện chat sẵn sàng). */
export function takePendingQuestion(s: Storage | null = store()): string | null {
  if (!s) return null;
  try {
    const q = s.getItem(KEY);
    s.removeItem(KEY);
    return q ? cleanQuestion(q) : null;
  } catch {
    return null;
  }
}
