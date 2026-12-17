import { metaTitle } from "@/lib/i18n/server";
import { RequireAuth } from "@/components/auth/RequireAuth";
import { ChatApp } from "@/components/chat/ChatApp";

export const generateMetadata = metaTitle("chat.metaTitle");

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
