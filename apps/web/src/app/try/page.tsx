import type { Metadata } from "next";
import { GuestChat } from "@/components/chat/GuestChat";

export const metadata: Metadata = { title: "Dùng thử không cần đăng ký" };

export default function TryPage() {
  return <GuestChat />;
}
