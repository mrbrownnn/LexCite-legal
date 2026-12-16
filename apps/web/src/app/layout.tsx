import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AuthProvider } from "@/components/auth/AuthProvider";

export const metadata: Metadata = {
  title: {
    default: "Luật Dẫn Nguồn — Hỏi đáp pháp luật có dẫn nguồn",
    template: "%s · Luật Dẫn Nguồn",
  },
  description:
    "Hỏi đáp pháp luật Việt Nam bằng tiếng Việt, mỗi câu trả lời đều dẫn nguồn tới Điều, Khoản, Điểm và kiểm tra hiệu lực văn bản.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#1a1a19" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className="h-full">
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-brand focus:px-3 focus:py-2 focus:text-brand-fg"
        >
          Bỏ qua tới nội dung chính
        </a>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
