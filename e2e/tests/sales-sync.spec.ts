import { randomBytes } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";
import {
  ask,
  composer,
  expectNoJwtInStorage,
  freshTotp,
  newPage,
  newUser,
  promoteAdmin,
  Q_NOTICE,
  registerFast,
  type TestUser,
} from "./helpers";

/** Quản trị viên đã bật 2FA (qua API trong ngữ cảnh trình duyệt), đang ở /admin. */
async function openAdmin(page: Page, admin: TestUser): Promise<void> {
  await registerFast(page, admin);
  await expect(composer(page)).toBeVisible();
  promoteAdmin(admin.email);
  const auth = await page.request.post("/api/v1/auth/refresh");
  expect(auth.status()).toBe(200);
  const headers = { Authorization: `Bearer ${(await auth.json()).access_token}` };
  const setup = await page.request.post("/api/v1/auth/2fa/setup", { headers });
  const { secret } = (await setup.json()) as { secret: string };
  const enable = await page.request.post("/api/v1/auth/2fa/enable", { headers, data: { code: await freshTotp(secret) } });
  expect(enable.status(), await enable.text()).toBe(204);
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Quản trị", exact: true })).toBeVisible();
}

const history = (page: Page) => page.getByRole("navigation", { name: "Lịch sử trò chuyện" });

test.describe("Gói Business, đồng bộ nhiều tab", () => {
  test("liên hệ tư vấn Business -> quản trị thấy yêu cầu, đặt gói -> tổ chức thành Business", async ({ page, browser }) => {
    const customer = newUser("lead", "Khách Business");
    const company = `Công ty Luật E2E ${randomBytes(3).toString("hex")}`;
    await registerFast(page, customer);
    await expect(composer(page)).toBeVisible();

    await page.goto("/pricing");
    await page.getByRole("button", { name: "Liên hệ tư vấn" }).click();
    const dialog = page.getByRole("dialog", { name: "Liên hệ tư vấn gói Business" });
    await expect(dialog).toBeVisible();
    await dialog.getByLabel("Họ và tên").fill(customer.name);
    await dialog.getByLabel("Email công việc").fill(customer.email);
    await dialog.getByLabel("Công ty / tổ chức").fill(company);
    await dialog.getByLabel("Số thành viên").fill("15");
    await dialog.getByLabel("Nhu cầu của bạn (không bắt buộc)").fill("Cần dùng chung cho 15 luật sư và API.");
    await dialog.getByRole("button", { name: "Gửi yêu cầu tư vấn" }).click();
    await expect(dialog.getByText("Đã gửi yêu cầu tư vấn.")).toBeVisible();

    // Trước khi được đặt gói: trang tổ chức mời nâng cấp
    await page.goto("/account/org");
    await expect(page.getByRole("link", { name: "Xem gói Business" })).toBeVisible();

    const admin = await newPage(browser);
    await openAdmin(admin.page, newUser("sales-admin", "Quản trị Bán hàng"));
    const lead = admin.page.getByRole("listitem").filter({ hasText: company });
    await expect(lead).toBeVisible();
    await expect(lead).toContainText("15 thành viên");
    await expect(lead).toContainText(customer.email);
    await lead.getByRole("button", { name: "Đặt gói" }).click();
    const setPlan = admin.page.getByRole("dialog", { name: "Đặt gói cho tổ chức" });
    await expect(setPlan.getByLabel("Gói")).toHaveValue("business");
    await setPlan.getByRole("button", { name: "Xác nhận đặt gói" }).click();
    await expect(admin.page.getByText(/^Đã đặt gói Business/)).toBeVisible();
    await expect(lead.getByText("Business", { exact: true })).toBeVisible();
    await admin.context.close();

    // Áp dụng ngay cho khách: trang tổ chức mở tính năng Business
    await expect(async () => {
      await page.goto("/account/org");
      await expect(page.getByRole("heading", { name: "Mời thành viên" })).toBeVisible({ timeout: 3_000 });
    }).toPass({ timeout: 20_000 });
  });

  test("hai tab: tạo, đổi tên, xóa hội thoại được đồng bộ sang tab kia", async ({ page }) => {
    const user = newUser("tabs");
    await registerFast(page, user);
    await expect(composer(page)).toBeVisible();
    const tab2 = await page.context().newPage();
    await tab2.goto("/chat");
    await expect(composer(tab2)).toBeVisible();
    await expect(history(tab2).getByText("Chưa có cuộc trò chuyện nào.")).toBeVisible();

    // Tạo ở tab 1 -> tab 2 thấy ngay, không tải lại
    await ask(page, Q_NOTICE);
    const created = history(tab2).getByRole("link", { name: /Hợp đồng không xác định thời hạn/ });
    await expect(created).toBeVisible();
    await created.click();
    await expect(tab2).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);

    // Đổi tên ở tab 1
    await history(page).getByRole("button", { name: /^Đổi tên/ }).click();
    await history(page).getByLabel("Tên cuộc trò chuyện").fill("Báo trước khi nghỉ việc");
    await history(page).getByRole("button", { name: "Lưu tên" }).click();
    await expect(history(tab2).getByRole("link", { name: "Báo trước khi nghỉ việc" })).toBeVisible();

    // Xóa ở tab 1 -> tab 2 bỏ khỏi danh sách và rời hội thoại đã xóa
    await history(page).getByRole("button", { name: "Xóa “Báo trước khi nghỉ việc”" }).click();
    await history(page).getByRole("button", { name: "Xóa", exact: true }).click();
    await expect(history(tab2).getByText("Chưa có cuộc trò chuyện nào.")).toBeVisible();
    await expect(tab2).toHaveURL(/\/chat$/);

    // Không có token nào bị ghi ra storage để đồng bộ
    await expectNoJwtInStorage(page);
    await expectNoJwtInStorage(tab2);
  });
});
