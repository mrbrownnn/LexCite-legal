import { Suspense } from "react";
import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { ResultClient } from "./ResultClient";

export const generateMetadata = metaTitle("result.metaTitle", { robots: { index: false } });

export default function BillingResultPage() {
  return (
    <div className="px-4 py-10">
      <RequireAuth>
        <Suspense>
          <ResultClient />
        </Suspense>
      </RequireAuth>
    </div>
  );
}
