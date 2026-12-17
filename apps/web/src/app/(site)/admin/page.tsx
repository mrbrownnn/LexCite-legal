import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { AdminDashboard } from "./AdminDashboard";

export const generateMetadata = metaTitle("nav.admin", { robots: { index: false } });

export default function AdminPage() {
  return (
    <RequireAuth>
      <AdminDashboard />
    </RequireAuth>
  );
}
