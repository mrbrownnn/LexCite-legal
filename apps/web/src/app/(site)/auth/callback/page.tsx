"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/components/auth/AuthProvider";
import { AuthCard } from "@/components/auth/AuthCard";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { safeNext } from "@/lib/nav";
import { useT } from "@/lib/i18n/I18nProvider";

function Callback() {
  const params = useSearchParams();
  const router = useRouter();
  const { restore } = useAuth();
  const next = safeNext(params.get("next"));
  const [failed, setFailed] = useState(false);
  const t = useT();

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
    <AuthCard title={t("auth.callback.title")}>
      {failed ? (
        <>
          <Alert tone="error">{t("auth.callback.failed")}</Alert>
          <Link href="/login" className="btn-primary mt-4 w-full">
            {t("auth.backToLogin")}
          </Link>
        </>
      ) : (
        <Spinner label={t("auth.callback.finishing")} />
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
