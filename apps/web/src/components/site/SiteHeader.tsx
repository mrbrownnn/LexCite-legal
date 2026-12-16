"use client";

import Link from "next/link";
import { useState } from "react";
import { Menu, X } from "lucide-react";
import { Logo } from "./Logo";
import { useAuth } from "@/components/auth/AuthProvider";

const NAV = [
  { href: "/#cach-hoat-dong", label: "Cách hoạt động" },
  { href: "/pricing", label: "Bảng giá" },
  { href: "/faq", label: "Câu hỏi thường gặp" },
];

export function SiteHeader() {
  const { status, user } = useAuth();
  const [open, setOpen] = useState(false);
  const authed = status === "authenticated";
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4">
        <Logo />
        <nav aria-label="Điều hướng chính" className="hidden items-center gap-1 md:flex">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className="btn-ghost">
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          {authed ? (
            <>
              {user?.is_admin && (
                <Link href="/admin" className="btn-ghost">
                  Quản trị
                </Link>
              )}
              <Link href="/account" className="btn-ghost">
                Tài khoản
              </Link>
              <Link href="/chat" className="btn-primary">
                Vào hỏi đáp
              </Link>
            </>
          ) : (
            <>
              <Link href="/login" className="btn-ghost">
                Đăng nhập
              </Link>
              <Link href="/register" className="btn-primary">
                Dùng thử miễn phí
              </Link>
            </>
          )}
        </div>
        <button
          className="btn-icon md:hidden"
          aria-label={open ? "Đóng menu" : "Mở menu"}
          aria-expanded={open}
          aria-controls="mobile-nav"
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label="Điều hướng di động" className="border-t border-line px-4 py-3 md:hidden">
          <ul className="flex flex-col gap-1" onClick={() => setOpen(false)}>
            {NAV.map((n) => (
              <li key={n.href}>
                <Link href={n.href} className="btn-ghost w-full justify-start">
                  {n.label}
                </Link>
              </li>
            ))}
            {authed ? (
              <>
                <li>
                  <Link href="/account" className="btn-ghost w-full justify-start">
                    Tài khoản
                  </Link>
                </li>
                <li>
                  <Link href="/chat" className="btn-primary w-full">
                    Vào hỏi đáp
                  </Link>
                </li>
              </>
            ) : (
              <>
                <li>
                  <Link href="/login" className="btn-ghost w-full justify-start">
                    Đăng nhập
                  </Link>
                </li>
                <li>
                  <Link href="/register" className="btn-primary w-full">
                    Dùng thử miễn phí
                  </Link>
                </li>
              </>
            )}
          </ul>
        </nav>
      )}
    </header>
  );
}
