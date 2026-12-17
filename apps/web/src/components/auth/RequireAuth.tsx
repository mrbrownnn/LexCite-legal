"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { WifiOff } from "lucide-react";
import { useAuth } from "./AuthProvider";
import { Spinner } from "@/components/ui/Spinner";
import { useT } from "@/lib/i18n/I18nProvider";

/** Chỉ hiển thị nội dung khi đã đăng nhập; chưa đăng nhập thì chuyển tới /login. */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { status, restore } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const t = useT();

  useEffect(() => {
    // Giữ cả query (vd. /invite?token=..., /billing/mock?plan=pro) để quay lại đúng chỗ sau khi đăng nhập
    if (status === "anonymous") {
      const here = (pathname || "/chat") + (typeof window !== "undefined" ? window.location.search : "");
      router.replace(`/login?next=${encodeURIComponent(here)}`);
    }
  }, [status, router, pathname]);

  if (status === "authenticated") return <>{children}</>;
  if (status === "offline") {
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 p-6 text-center">
        <WifiOff className="h-8 w-8 text-fg-muted" aria-hidden />
        <h1 className="text-lg font-semibold">{t("offline.title")}</h1>
        <p className="max-w-sm text-sm text-fg-muted">
          {t("offline.body")}
        </p>
        <button className="btn-primary" onClick={() => void restore()}>
          {t("common.retry")}
        </button>
      </div>
    );
  }
  return (
    <div className="flex min-h-[60vh] items-center justify-center" role="status">
      <Spinner label={t("auth.loadingSession")} />
    </div>
  );
}
