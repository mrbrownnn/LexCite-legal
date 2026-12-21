// Content-Security-Policy cho các trang HTML (đặt trong src/proxy.ts vì cần nonce mới cho mỗi request).
// Next.js App Router đọc nonce từ header CSP của request và gắn vào mọi <script> nó sinh ra; 'strict-dynamic'
// cho phép các chunk mà script có nonce nạp tiếp. Không có nguồn bên ngoài: API, ảnh QR (data:), font đều cùng
// origin. style-src cần 'unsafe-inline' cho thuộc tính style của React. Dev cần 'unsafe-eval' (React dev tools,
// HMR) và ws: cho HMR.

export function generateNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin);
}

export function buildCsp(nonce: string, dev = false): string {
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'", ...(dev ? ["'unsafe-eval'"] : [])],
    "style-src": ["'self'", "'unsafe-inline'"],
    "img-src": ["'self'", "data:", "blob:"],
    "font-src": ["'self'", "data:"],
    "connect-src": ["'self'", ...(dev ? ["ws:", "wss:"] : [])],
    "worker-src": ["'self'", "blob:"],
    "manifest-src": ["'self'"],
    "media-src": ["'self'"],
    "frame-src": ["'none'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  return Object.entries(directives)
    .map(([k, v]) => `${k} ${v.join(" ")}`)
    .join("; ");
}
