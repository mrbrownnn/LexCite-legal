import path from "node:path";
import { expect, test } from "@playwright/test";
import {
  ask,
  freshTotp,
  newUser,
  promoteAdmin,
  Q_NOTICE,
  REPO_ROOT,
  registerFast,
  sourcesPanel,
} from "./helpers";

// Ảnh minh họa cho README (1440x900). Chạy: `npm run screenshots` trong e2e/ (stack compose phải đang chạy).
const OUT = path.join(REPO_ROOT, "docs", "screenshots");

test.describe.configure({ mode: "serial" });

test("chat: bảng nguồn mở, nguồn [1] được tô sáng", async ({ page }) => {
  await registerFast(page, newUser("shot", "Minh Anh"));
  await ask(page, Q_NOTICE);
  await page.locator("main").getByRole("button", { name: "Xem nguồn số 1" }).first().click();
  const card = sourcesPanel(page).locator("#source-1");
  await expect(card.locator("mark").first()).toBeVisible();
  // Cuộn khung hội thoại lên đầu để thấy cả câu hỏi
  await page.locator("main > div.overflow-y-auto").evaluate((el) => el.scrollTo({ top: 0 }));
  await page.mouse.move(0, 0);
  await page.waitForTimeout(1800); // đợi hiệu ứng nhấp nháy xong
  await page.screenshot({ path: path.join(OUT, "chat.png") });
});

test("trang chủ", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByLabel("Câu hỏi pháp luật của bạn")).toBeVisible();
  await page.mouse.move(0, 0);
  await page.screenshot({ path: path.join(OUT, "landing.png") });
});

test("bảng giá", async ({ page }) => {
  await page.goto("/pricing");
  await expect(page.getByRole("heading", { name: "Pro", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(OUT, "pricing.png") });
});

test("bảng điều khiển quản trị", async ({ page }) => {
  const user = newUser("shotadmin", "Quản trị viên");
  await registerFast(page, user, "/account");
  promoteAdmin(user.email);
  await page.getByRole("button", { name: "Thiết lập xác thực 2 bước" }).click();
  const secret = (await page.locator("code").filter({ hasText: /^[A-Z2-7]{16,}$/ }).first().innerText()).trim();
  await page.getByLabel("Mã xác thực").fill(await freshTotp(secret));
  await page.getByRole("button", { name: "Bật 2FA" }).click();
  await expect(page.getByText("Xác thực 2 bước đang bật.")).toBeVisible();
  await page.goto("/admin");
  await expect(page.getByText("Câu hỏi hôm nay", { exact: true })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: path.join(OUT, "admin.png") });
});
