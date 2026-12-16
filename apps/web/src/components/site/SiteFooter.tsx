import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="mt-auto border-t border-line bg-surface-2">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 text-sm text-fg-muted md:flex-row md:items-center md:justify-between">
        <p>
          © {new Date().getFullYear()} Luật Dẫn Nguồn. Thông tin tham khảo, không thay thế tư vấn pháp lý.
        </p>
        <nav aria-label="Liên kết chân trang" className="flex flex-wrap gap-x-4 gap-y-2">
          <Link href="/pricing" className="hover:text-fg">Bảng giá</Link>
          <Link href="/faq" className="hover:text-fg">Câu hỏi thường gặp</Link>
          <Link href="/status" className="hover:text-fg">Trạng thái hệ thống</Link>
          <Link href="/terms" className="hover:text-fg">Điều khoản sử dụng</Link>
          <Link href="/privacy" className="hover:text-fg">Chính sách quyền riêng tư</Link>
        </nav>
      </div>
    </footer>
  );
}
