import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { AccountNav } from "@/components/account/AccountNav";

export const metadata: Metadata = { title: "Tài khoản" };

export default function AccountLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 md:grid-cols-[220px_1fr] md:py-12">
        <aside>
          <AccountNav />
        </aside>
        <div className="min-w-0 space-y-6">{children}</div>
      </div>
    </RequireAuth>
  );
}
