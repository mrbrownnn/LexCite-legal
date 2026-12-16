"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Building2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { AuthCard } from "@/components/auth/AuthCard";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";

// Trang chấp nhận lời mời tham gia tổ chức: /invite?token=...
// Cần đăng nhập (RequireAuth chuyển tới /login?next=/invite?token=... và quay lại sau khi đăng nhập/đăng ký).
function AcceptInvite() {
  const token = useSearchParams().get("token") || "";
  const { user, me, reloadMe } = useAuth();
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState<string | null>(null);

  if (!token) {
    return (
      <AuthCard title="Lời mời tham gia tổ chức">
        <Alert tone="error">Liên kết mời không hợp lệ hoặc thiếu mã. Bạn nhờ người mời gửi lại liên kết nhé.</Alert>
      </AuthCard>
    );
  }

  async function accept() {
    setState("busy");
    setError(null);
    try {
      await api.post("/org/invites/accept", { token });
      // Phiên đã được chuyển sang tổ chức mới phía máy chủ: lấy access token mới (org_id, vai trò, gói) rồi tải lại /me.
      await api.refresh();
      await reloadMe();
      setState("done");
    } catch (e) {
      setError(errorMessage(e));
      setState("idle");
    }
  }

  if (state === "done") {
    return (
      <AuthCard title="Đã tham gia tổ chức">
        <Alert tone="success">
          Bạn đã tham gia {me?.org.name ? <strong>{me.org.name}</strong> : "tổ chức"}. Từ giờ bạn dùng quyền lợi của gói tổ chức.
        </Alert>
        <div className="mt-4 flex gap-2">
          <Link href="/chat" className="btn-primary flex-1">
            Bắt đầu hỏi đáp
          </Link>
          <Link href="/account/org" className="btn-secondary flex-1">
            Xem thành viên
          </Link>
        </div>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Lời mời tham gia tổ chức"
      subtitle="Bạn được mời tham gia một tổ chức trên Hỏi Luật để dùng chung gói, tài liệu riêng và lịch sử làm việc."
    >
      {error && (
        <Alert tone="error" className="mb-4">
          {error}
        </Alert>
      )}
      <div className="flex items-start gap-3 rounded-lg bg-surface-2 p-3 text-sm">
        <Building2 className="mt-0.5 h-5 w-5 shrink-0 text-brand" aria-hidden />
        <p>
          Bạn đang đăng nhập bằng <strong>{user?.email}</strong>. Lời mời chỉ dùng được với đúng email đã được mời.
        </p>
      </div>
      <button className="btn-primary mt-5 w-full py-2.5" onClick={() => void accept()} disabled={state === "busy"}>
        {state === "busy" ? "Đang tham gia…" : "Tham gia tổ chức"}
      </button>
    </AuthCard>
  );
}

export default function InvitePage() {
  return (
    <RequireAuth>
      <Suspense>
        <AcceptInvite />
      </Suspense>
    </RequireAuth>
  );
}
