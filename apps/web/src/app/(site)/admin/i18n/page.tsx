import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { TranslationEditor } from "./TranslationEditor";

export const generateMetadata = metaTitle("adminI18n.title", { robots: { index: false } });

export default function AdminI18nPage() {
  return (
    <RequireAuth>
      <TranslationEditor />
    </RequireAuth>
  );
}
