import type { Metadata } from "next";
import { SharedConversationView } from "./SharedConversationView";

export const metadata: Metadata = { title: "Cuộc trò chuyện được chia sẻ", robots: { index: false } };

export default async function SharePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <SharedConversationView token={token} />;
}
