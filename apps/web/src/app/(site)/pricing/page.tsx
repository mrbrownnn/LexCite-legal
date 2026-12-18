import { getServerI18n, metaTitle } from "@/lib/i18n/server";
import { PricingClient } from "./PricingClient";

export const generateMetadata = metaTitle("nav.pricing");

export default async function PricingPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { contact } = await searchParams;
  const { t } = await getServerI18n();
  return (
    <div className="mx-auto max-w-6xl px-4 py-14">
      <div className="mx-auto max-w-2xl text-center">
        <h1 className="text-3xl font-semibold md:text-4xl">{t("pricing.title")}</h1>
        <p className="mt-3 text-fg-muted">{t("pricing.subtitle")}</p>
      </div>
      <PricingClient contact={contact === "field" ? "field" : null} />
    </div>
  );
}
