import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { AdminDashboard } from "./AdminDashboard";

export const metadata: Metadata = { title: "Quản trị", robots: { index: false } };

export default function AdminPage() {
  return (
    <RequireAuth>
      <AdminDashboard />
    </RequireAuth>
  );
}
