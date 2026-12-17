import { getServerI18n, metaTitle } from "@/lib/i18n/server";
import { StatusChecks } from "./StatusChecks";

export const generateMetadata = metaTitle("footer.status");

export default async function StatusPage() {
  const { t } = await getServerI18n();
  return (
    <div className="mx-auto max-w-2xl px-4 py-14">
      <h1 className="text-3xl font-semibold">{t("footer.status")}</h1>
      <p className="mt-2 text-fg-muted">{t("status.subtitle")}</p>
      <StatusChecks />
    </div>
  );
}
