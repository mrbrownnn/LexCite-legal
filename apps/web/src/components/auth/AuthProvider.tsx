"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, ApiError, NetworkError } from "@/lib/api";
import type { AuthResponse, MeResponse, User } from "@/lib/types";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { isLocale } from "@/lib/i18n/core";
import { clearGuest, guestToken } from "@/lib/guest";

export type AuthStatus = "loading" | "authenticated" | "anonymous" | "offline";

type AuthContextValue = {
  status: AuthStatus;
  user: User | null;
  me: MeResponse | null;
  /** Gọi lại /me (ví dụ sau khi gửi câu hỏi để cập nhật hạn mức). */
  reloadMe: () => Promise<void>;
  /** Thử khôi phục phiên (dùng ở /auth/callback và nút "Thử lại"). */
  restore: () => Promise<boolean>;
  /** Đặt phiên sau khi đăng nhập/đăng ký. */
  signIn: (auth: AuthResponse) => void;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

// Làm mới token trước khi hết hạn 60 giây (tối thiểu 10 giây).
const REFRESH_MARGIN_S = 60;

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<User | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pathRef = useRef(pathname);
  const { locale, setLocale } = useI18n();
  const profileLocale = useRef<string | null>(null);
  useEffect(() => {
    pathRef.current = pathname;
  }, [pathname]);

  const loadMe = useCallback(async () => {
    try {
      const data = await api.get<MeResponse>("/me");
      setMe(data);
      setUser(data.user);
    } catch {
      /* /me lỗi không làm mất phiên */
    }
  }, []);

  // Theo dõi mọi thay đổi token (đăng nhập, refresh, đăng xuất) và hẹn giờ refresh im lặng
  useEffect(() => {
    function schedule(expiresIn: number) {
      if (timer.current) clearTimeout(timer.current);
      const ms = Math.max(10, expiresIn - REFRESH_MARGIN_S) * 1000;
      timer.current = setTimeout(() => {
        api.refresh().catch(() => {
          // mạng lỗi: thử lại sau 30 giây
          schedule(REFRESH_MARGIN_S + 30);
        });
      }, ms);
    }
    return api.onAuthChange((auth) => {
      if (auth) {
        setUser(auth.user);
        setStatus("authenticated");
        schedule(auth.expires_in);
        // Đăng nhập bằng Google từ phiên dùng thử: giữ lại hội thoại dùng thử (đăng ký/đăng nhập bằng mật khẩu
        // đã gửi kèm token trong body và xóa token trước khi tới đây).
        const gt = guestToken();
        if (gt) {
          clearGuest();
          void api.post("/guest/claim", { guest_token: gt }).catch(() => undefined);
        }
      } else {
        if (timer.current) clearTimeout(timer.current);
        setUser(null);
        setMe(null);
        setStatus("anonymous");
      }
    });
  }, []);

  // 401 sau khi đã thử refresh: về trang đăng nhập
  useEffect(() => {
    return api.onUnauthorized(() => {
      setStatus("anonymous");
      const p = (pathRef.current || "/") + window.location.search;
      if (!p.startsWith("/login")) router.replace(`/login?next=${encodeURIComponent(p)}`);
    });
  }, [router]);

  const restore = useCallback(async () => {
    try {
      const auth = await api.refresh();
      if (auth) {
        await loadMe();
        return true;
      }
      setStatus("anonymous");
      return false;
    } catch (e) {
      // Máy chủ không phản hồi (mạng lỗi hoặc proxy trả 5xx): không coi là đăng xuất
      const down = e instanceof NetworkError || (e instanceof ApiError && e.status >= 500);
      setStatus(down ? "offline" : "anonymous");
      return false;
    }
  }, [loadMe]);

  // Khôi phục phiên khi tải ứng dụng
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (api.getToken()) {
        setStatus("authenticated");
        await loadMe();
        return;
      }
      await restore();
      if (cancelled) return;
    })();
    return () => {
      cancelled = true;
    };
  }, [restore, loadMe]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  // Ngôn ngữ trong hồ sơ được ưu tiên hơn cookie: áp dụng khi giá trị trong hồ sơ thay đổi (đăng nhập, tải /me).
  useEffect(() => {
    const pl = user?.locale ?? null;
    if (!pl || pl === profileLocale.current) return;
    profileLocale.current = pl;
    if (isLocale(pl) && pl !== locale) void setLocale(pl, { persist: false });
  }, [user?.locale, locale, setLocale]);

  const signIn = useCallback(
    (auth: AuthResponse) => {
      api.setAuth(auth);
      void loadMe();
    },
    [loadMe],
  );

  const signOut = useCallback(async () => {
    try {
      await api.post("/auth/logout", undefined, { auth: true });
    } catch {
      /* vẫn đăng xuất phía trình duyệt */
    }
    api.setAuth(null);
    router.push("/login");
  }, [router]);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, me, reloadMe: loadMe, restore, signIn, signOut }),
    [status, user, me, loadMe, restore, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
