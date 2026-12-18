import { Suspense } from "react";
import { getServerI18n, metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { CheckoutClient } from "./CheckoutClient";

export const generateMetadata = metaTitle("checkoutPage.title", { robots: { index: false } });

export default async function CheckoutPage() {
  const { t } = await getServerI18n();
  return (
    <div className="mx-auto max-w-5xl px-4 py-10">
      <h1 className="mb-6 text-2xl font-semibold">{t("checkoutPage.title")}</h1>
      <RequireAuth>
        <Suspense>
          <CheckoutClient />
        </Suspense>
      </RequireAuth>
    </div>
  );
}
