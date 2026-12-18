import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { PaymentsAdmin } from "./PaymentsAdmin";

export const generateMetadata = metaTitle("adminPay.title", { robots: { index: false } });

export default function AdminPaymentsPage() {
  return (
    <RequireAuth>
      <PaymentsAdmin />
    </RequireAuth>
  );
}
