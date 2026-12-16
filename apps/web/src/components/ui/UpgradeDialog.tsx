"use client";

import Link from "next/link";
import { Sparkles } from "lucide-react";
import { Modal } from "./Modal";

const FEATURE_LABELS: Record<string, string> = {
  export: "Xuất câu trả lời ra PDF/DOCX",
  watch_provisions: "Theo dõi thay đổi của điều khoản",
  private_docs: "Tải lên tài liệu riêng",
  api_keys: "Khóa API",
  members: "Thêm thành viên tổ chức",
  questions_per_day: "Thêm lượt hỏi mỗi ngày",
};

export function UpgradeDialog({
  open,
  onClose,
  feature,
  message,
}: {
  open: boolean;
  onClose: () => void;
  feature?: string | null;
  message?: string | null;
}) {
  const label = feature ? FEATURE_LABELS[feature] ?? feature : null;
  return (
    <Modal open={open} onClose={onClose} title="Nâng cấp để dùng tính năng này">
      <div className="space-y-3 text-sm">
        <div className="flex items-center gap-2 rounded-lg bg-brand-soft px-3 py-2 text-fg">
          <Sparkles className="h-4 w-4 text-brand" aria-hidden />
          <span>{label ? `“${label}” có trong gói Pro/Business.` : "Tính năng này có trong gói cao hơn."}</span>
        </div>
        {message && <p className="text-fg-muted">{message}</p>}
        <div className="flex justify-end gap-2 pt-1">
          <button className="btn-ghost" onClick={onClose}>
            Để sau
          </button>
          <Link href="/pricing" className="btn-primary" onClick={onClose}>
            Xem các gói
          </Link>
        </div>
      </div>
    </Modal>
  );
}
