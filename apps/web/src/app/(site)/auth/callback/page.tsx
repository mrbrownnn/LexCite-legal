"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/components/auth/AuthProvider";
import { AuthCard } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { safeNext } from "@/lib/nav";

function Callback() {
  const params = useSearchParams();
  const router = useRouter();
  const { restore } = useAuth();
  const next = safeNext(params.get("next"));
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    // Sau khi Google chuyển về, cookie refresh đã được đặt: gọi refresh để lấy access token
    restore().then((ok) => {
      if (cancelled) return;
      if (ok) router.replace(next);
      else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [restore, router, next]);

  return (
    <AuthCard title="Đang đăng nhập…">
      {failed ? (
        <>
          <Alert tone="error">Đăng nhập bằng Google chưa thành công. Bạn thử lại nhé.</Alert>
          <Link href="/login" className="btn-primary mt-4 w-full">
            Quay lại đăng nhập
          </Link>
        </>
      ) : (
        <Spinner label="Đang hoàn tất đăng nhập với Google…" />
      )}
    </AuthCard>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense>
      <Callback />
    </Suspense>
  );
}
