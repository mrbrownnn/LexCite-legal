import type { NextConfig } from "next";

// Địa chỉ API nội bộ (FastAPI). Trình duyệt chỉ gọi cùng origin `/api/*`,
// Next.js chuyển tiếp sang API nên cookie refresh `lq_refresh` hoạt động không cần CORS.
// Lưu ý: rewrites được tính lúc build, nên khi build Docker cần truyền API_INTERNAL_URL.
const API_INTERNAL_URL = (process.env.API_INTERNAL_URL || "http://localhost:8000").replace(/\/+$/, "");

// HSTS chỉ khi chạy bản build production (trình duyệt bỏ qua header này trên HTTP). Tắt bằng HSTS=0 nếu
// reverse proxy đã đặt. CSP có nonce đặt cho từng trang trong src/proxy.ts.
const HSTS = process.env.NODE_ENV === "production" && process.env.HSTS !== "0";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()",
  },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  ...(HSTS ? [{ key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" }] : []),
];

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  turbopack: {
    root: __dirname,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      // Kiểm tra sức khỏe dịch vụ cho trang /status
      { source: "/api/healthz", destination: `${API_INTERNAL_URL}/healthz` },
      { source: "/api/readyz", destination: `${API_INTERNAL_URL}/readyz` },
      { source: "/api/:path*", destination: `${API_INTERNAL_URL}/api/:path*` },
      { source: "/.well-known/:path*", destination: `${API_INTERNAL_URL}/.well-known/:path*` },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: securityHeaders,
      },
    ];
  },
};

export default nextConfig;
