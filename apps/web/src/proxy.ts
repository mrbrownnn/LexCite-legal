// Trang chủ tiếng Anh có URL riêng (/en) để công cụ tìm kiếm lập chỉ mục cả hai ngôn ngữ (hreflang):
// viết lại /en -> / kèm header x-lq-locale=en (bộ dịch phía server ưu tiên header này) và ghi nhớ lựa chọn
// vào cookie ngôn ngữ để các trang tiếp theo cũng hiện tiếng Anh.
import { NextResponse, type NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  const url = request.nextUrl.clone();
  url.pathname = "/";
  const headers = new Headers(request.headers);
  headers.set("x-lq-locale", "en");
  const res = NextResponse.rewrite(url, { request: { headers } });
  res.cookies.set("lq_locale", "en", { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "lax" });
  return res;
}

export const config = { matcher: ["/en"] };
