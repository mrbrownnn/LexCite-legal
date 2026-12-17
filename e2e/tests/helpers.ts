import { execFileSync } from "node:child_process";
import { createHmac, randomBytes } from "node:crypto";
import path from "node:path";
import { expect, type Browser, type BrowserContext, type Page } from "@playwright/test";

export const REPO_ROOT = path.resolve(__dirname, "..", "..");
export const PASSWORD = "Luat-E2E-matkhau-2026!";

export const Q_NOTICE = "Hợp đồng không xác định thời hạn nghỉ việc báo trước bao nhiêu ngày?";

export function uniqueEmail(prefix = "e2e"): string {
  return `${prefix}-${Date.now().toString(36)}-${randomBytes(3).toString("hex")}@example.com`;
}

// ---------------------------------------------------------------- docker compose
function compose(args: string[], input?: string): string {
  return execFileSync("docker", ["compose", ...args], {
    cwd: REPO_ROOT,
    input,
    encoding: "utf8",
    stdio: ["pipe", "pipe", "pipe"],
    maxBuffer: 64 * 1024 * 1024,
  });
}

/** Chạy SQL trên postgres của compose (superuser của DB). Trả về kết quả dạng text không tiêu đề. */
export function psql(sql: string): string {
  const user = process.env.POSTGRES_USER || "legal";
  const db = process.env.POSTGRES_DB || "legal";
  return compose(["exec", "-T", "postgres", "psql", "-U", user, "-d", db, "-v", "ON_ERROR_STOP=1", "-At", "-c", sql]).trim();
}

const sqlStr = (s: string) => `'${s.replace(/'/g, "''")}'`;

export function promoteAdmin(email: string): void {
  psql(`UPDATE users SET is_admin = true WHERE email = ${sqlStr(email.toLowerCase())}`);
}

/**
 * Đặt gói cho tổ chức cá nhân (mặc định) của người dùng trực tiếp trong DB.
 * API cache gói của tổ chức 5 giây (ORG_TTL) nên đợi cache hết hạn trước khi dùng.
 */
export async function setPlan(email: string, plan: "free" | "pro" | "business"): Promise<void> {
  psql(
    `INSERT INTO subscriptions (org_id, plan_id, status, provider, current_period_end, updated_at)
     SELECT default_org_id, ${sqlStr(plan)}, 'active', 'mock', now() + interval '30 days', now()
     FROM users WHERE email = ${sqlStr(email.toLowerCase())}
     ON CONFLICT (org_id) DO UPDATE SET plan_id = EXCLUDED.plan_id, status = 'active', grace_until = NULL,
       updated_at = now()`,
  );
  await new Promise((r) => setTimeout(r, 5_500));
}

/** Log của api kể từ một thời điểm (ISO). Email ở chế độ EMAIL_PROVIDER=console được in ra đây. */
export function apiLogs(sinceIso: string): string {
  return compose(["logs", "--no-color", "--no-log-prefix", "--since", sinceIso, "api"]);
}

/** Đợi một liên kết có dạng `<WEB_URL><pathPrefix>?token=...` xuất hiện trong log email (console). */
export async function waitForEmailLink(sinceIso: string, pathPrefix: string, timeoutMs = 20_000): Promise<string> {
  const re = new RegExp(`https?://[^\\s]+${pathPrefix.replace(/[/?]/g, (c) => "\\" + c)}\\?token=[A-Za-z0-9_\\-.%]+`, "g");
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const found = apiLogs(sinceIso).match(re);
    if (found?.length) return found[found.length - 1];
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`Không thấy liên kết ${pathPrefix} trong log api`);
}

/** Bỏ phần origin của URL do API sinh (WEB_URL) để luôn mở trên baseURL của test. */
export function pathOf(url: string): string {
  const u = new URL(url);
  return u.pathname + u.search;
}

// ---------------------------------------------------------------- TOTP (RFC 6238, SHA-1, 30 giây, 6 số)
function base32Decode(s: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const clean = s.replace(/=+$/, "").replace(/\s+/g, "").toUpperCase();
  let bits = 0;
  let value = 0;
  const out: number[] = [];
  for (const ch of clean) {
    const idx = alphabet.indexOf(ch);
    if (idx < 0) throw new Error(`Ký tự base32 không hợp lệ: ${ch}`);
    value = (value << 5) | idx;
    bits += 5;
    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return Buffer.from(out);
}

export function totp(secret: string, at = Date.now(), step = 30, digits = 6): string {
  const counter = Math.floor(at / 1000 / step);
  const buf = Buffer.alloc(8);
  buf.writeBigUInt64BE(BigInt(counter));
  const h = createHmac("sha1", base32Decode(secret)).update(buf).digest();
  const off = h[h.length - 1] & 0x0f;
  const code = (h.readUInt32BE(off) & 0x7fffffff) % 10 ** digits;
  return code.toString().padStart(digits, "0");
}

const lastStep = new Map<string, number>();

/**
 * Mã TOTP còn ít nhất vài giây hiệu lực và thuộc bước thời gian chưa dùng với secret này
 * (máy chủ chặn dùng lại cùng một mã: chống replay).
 */
export async function freshTotp(secret: string): Promise<string> {
  for (;;) {
    const now = Date.now();
    const step = Math.floor(now / 30_000);
    const left = 30 - (Math.floor(now / 1000) % 30);
    if (left >= 4 && step > (lastStep.get(secret) ?? -1)) {
      lastStep.set(secret, step);
      return totp(secret, now);
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
}

// ---------------------------------------------------------------- người dùng
export type TestUser = { name: string; email: string; password: string };

export function newUser(prefix = "e2e", name = "Người dùng E2E"): TestUser {
  return { name, email: uniqueEmail(prefix), password: PASSWORD };
}

/**
 * Đánh dấu email đã xác minh thẳng trong DB. Tài khoản chưa xác minh chỉ lưu hội thoại trong Redis và không
 * chia sẻ / góp ý / xuất file được, nên các test chức năng dùng tài khoản đã xác minh.
 */
export function markVerified(email: string): void {
  psql(`UPDATE users SET email_verified_at = now() WHERE email = ${sqlStr(email.toLowerCase())}`);
}

/** Đăng ký qua giao diện; kết thúc khi đã vào /chat. */
export async function registerUI(
  page: Page,
  user: TestUser,
  next?: string,
  opts: { verify?: boolean } = {},
): Promise<void> {
  await page.goto(next ? `/register?next=${encodeURIComponent(next)}` : "/register");
  await page.getByLabel("Tên của bạn").fill(user.name);
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(user.password);
  await page.getByRole("checkbox").check();
  const done = page.waitForResponse((r) => r.url().endsWith("/api/v1/auth/register") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Đăng ký", exact: true }).click();
  const res = await done;
  if (res.status() === 201 && opts.verify !== false) markVerified(user.email);
}

/**
 * Đăng ký nhanh bằng API trong ngữ cảnh trình duyệt (cookie refresh lưu vào context),
 * rồi mở `/chat` để giao diện tự khôi phục phiên. Thử thách chống bot lấy từ GET /auth/challenge.
 */
export async function registerFast(
  page: Page,
  user: TestUser,
  landing = "/chat",
  opts: { verify?: boolean } = {},
): Promise<void> {
  const ch = await page.request.get("/api/v1/auth/challenge");
  expect(ch.status(), await ch.text()).toBe(200);
  const { challenge } = (await ch.json()) as { challenge: string };
  const res = await page.request.post("/api/v1/auth/register", {
    data: { email: user.email, password: user.password, name: user.name, challenge },
  });
  expect(res.status(), await res.text()).toBe(201);
  if (opts.verify !== false) markVerified(user.email);
  await page.goto(landing);
}

export async function loginUI(page: Page, user: TestUser, totpSecret?: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  if (totpSecret) {
    const code = page.getByLabel("Mã xác thực");
    await expect(code).toBeVisible();
    await code.fill(await freshTotp(totpSecret));
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  }
}

export async function newPage(browser: Browser): Promise<{ context: BrowserContext; page: Page }> {
  const context = await browser.newContext();
  const page = await context.newPage();
  return { context, page };
}

// ---------------------------------------------------------------- chat
export const composer = (page: Page) => page.locator("#composer-input");

/** Gửi câu hỏi và đợi câu trả lời kết thúc (hiện dòng miễn trừ). */
export async function ask(page: Page, question: string, opts: { waitFinal?: boolean } = {}): Promise<void> {
  const before = await page.getByText("Thông tin tham khảo, không thay thế tư vấn pháp lý.", { exact: true }).count();
  await composer(page).fill(question);
  await page.getByRole("button", { name: "Gửi câu hỏi" }).click();
  if (opts.waitFinal !== false) await waitAnswers(page, before + 1);
}

/** Đợi đủ `n` câu trả lời hoàn tất (mỗi câu trả lời có một dòng miễn trừ trách nhiệm). */
export async function waitAnswers(page: Page, n: number): Promise<void> {
  await expect(page.getByText("Thông tin tham khảo, không thay thế tư vấn pháp lý.", { exact: true })).toHaveCount(n, {
    timeout: 45_000,
  });
}

export const sourcesPanel = (page: Page) => page.getByRole("complementary", { name: "Nguồn trích dẫn" });

/** Kiểm tra không có JWT nào trong localStorage/sessionStorage. */
export async function expectNoJwtInStorage(page: Page): Promise<void> {
  const dump = await page.evaluate(() => {
    const all: string[] = [];
    for (const s of [window.localStorage, window.sessionStorage]) {
      for (let i = 0; i < s.length; i++) {
        const k = s.key(i)!;
        all.push(k, s.getItem(k) ?? "");
      }
    }
    return all.join("\n");
  });
  expect(dump).not.toMatch(/eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\./);
  expect(dump.toLowerCase()).not.toContain("access_token");
}
