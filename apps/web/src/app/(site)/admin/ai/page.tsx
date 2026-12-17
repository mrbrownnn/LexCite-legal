import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { AiDashboard } from "./AiDashboard";

export const generateMetadata = metaTitle("adminAi.title", { robots: { index: false } });

export default function AdminAiPage() {
  return (
    <RequireAuth>
      <AiDashboard />
    </RequireAuth>
  );
}
