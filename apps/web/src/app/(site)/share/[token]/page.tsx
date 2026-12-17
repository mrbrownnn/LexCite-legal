import { metaTitle } from "@/lib/i18n/server";
import { SharedConversationView } from "./SharedConversationView";

export const generateMetadata = metaTitle("share.metaTitle", { robots: { index: false } });

export default async function SharePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <SharedConversationView token={token} />;
}
