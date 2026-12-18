import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { PayQrClient } from "./PayQrClient";

export const generateMetadata = metaTitle("payqr.title", { robots: { index: false } });

export default async function PayQrPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  return (
    <div className="px-4 py-10">
      <RequireAuth>
        <PayQrClient code={code} />
      </RequireAuth>
    </div>
  );
}
