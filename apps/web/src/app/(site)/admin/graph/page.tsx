import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { GraphReview } from "./GraphReview";

export const generateMetadata = metaTitle("adminGraph.title", { robots: { index: false } });

export default function AdminGraphPage() {
  return (
    <RequireAuth>
      <GraphReview />
    </RequireAuth>
  );
}
