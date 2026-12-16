import { AlertTriangle } from "lucide-react";

export function DraftNotice() {
  return (
    <div className="mb-8 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100" role="note">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <p>
        <strong>BẢN NHÁP – CHƯA CÓ HIỆU LỰC.</strong> Nội dung dưới đây là bản mẫu để tham khảo và{" "}
        <strong>phải được luật sư rà soát</strong> (bao gồm theo Luật Bảo vệ quyền lợi người tiêu dùng, Nghị định
        13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân và các quy định liên quan) trước khi thu phí người dùng thật.
      </p>
    </div>
  );
}
