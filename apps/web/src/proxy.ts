// 1. Content-Security-Policy có nonce cho mọi trang HTML (src/lib/csp.ts): Next.js gắn nonce vào script của nó.
// 2. Trang chủ tiếng Anh có URL riêng (/en) để công cụ tìm kiếm lập chỉ mục cả hai ngôn ngữ (hreflang):
//    viết lại /en -> / kèm header x-lq-locale=en (bộ dịch phía server ưu tiên header này) và ghi nhớ lựa chọn
//    vào cookie ngôn ngữ để các trang tiếp theo cũng hiện tiếng Anh.
import { NextResponse, type NextRequest } from "next/server";
import { buildCsp, generateNonce } from "@/lib/csp";

export function proxy(request: NextRequest) {
  const nonce = generateNonce();
  const csp = buildCsp(nonce, process.env.NODE_ENV === "development");
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", csp);

  let res: NextResponse;
  if (request.nextUrl.pathname === "/en") {
    const url = request.nextUrl.clone();
    url.pathname = "/";
    headers.set("x-lq-locale", "en");
    res = NextResponse.rewrite(url, { request: { headers } });
    res.cookies.set("lq_locale", "en", { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "lax" });
  } else {
    res = NextResponse.next({ request: { headers } });
  }
  res.headers.set("Content-Security-Policy", csp);
  return res;
}

// Trang HTML; bỏ qua API (chuyển tiếp sang FastAPI), tài nguyên tĩnh, ảnh tối ưu và các file gốc.
export const config = {
  matcher: ["/((?!api/|_next/static|_next/image|favicon.ico|robots.txt|sitemap.xml|og$|\\.well-known/).*)"],
};
