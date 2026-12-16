import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { ChatApp } from "@/components/chat/ChatApp";

export const metadata: Metadata = { title: "Hỏi đáp" };

// Toàn bộ giao diện chat nằm ở layout để không bị gắn lại khi URL đổi từ /chat sang /chat/{id}
// trong lúc câu trả lời đang được truyền về.
export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <ChatApp />
      {children}
    </RequireAuth>
  );
}
