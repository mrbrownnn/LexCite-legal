import { GuestChat } from "@/components/chat/GuestChat";
import { metaTitle } from "@/lib/i18n/server";

export const generateMetadata = metaTitle("guest.metaTitle");

export default function TryPage() {
  return <GuestChat />;
}
