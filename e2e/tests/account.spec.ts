import { expect, test } from "@playwright/test";
import {
  composer,
  freshTotp,
  loginUI,
  newPage,
  newUser,
  pathOf,
  registerFast,
  waitForEmailLink,
} from "./helpers";

test.describe("Tài khoản", () => {
  test("đổi tên; trang thiết bị liệt kê >= 2 phiên và thu hồi phiên khác", async ({ page, browser }) => {
    const user = newUser("acct");
    await registerFast(page, user, "/account");

    // Đổi tên
    await page.getByLabel("Tên hiển thị").fill("Nguyễn Văn Kiểm Thử");
    await page.getByRole("button", { name: "Lưu thay đổi" }).click();
    await expect(page.getByText("Đã lưu tên của bạn.")).toBeVisible();
    await page.reload();
    await expect(page.getByLabel("Tên hiển thị")).toHaveValue("Nguyễn Văn Kiểm Thử");

    // Thiết bị thứ hai đăng nhập
    const other = await newPage(browser);
    await loginUI(other.page, user);
    await expect(other.page).toHaveURL(/\/chat/);
    await expect(composer(other.page)).toBeVisible();

    await page.goto("/account/sessions");
    const revokeButtons = page.getByRole("button", { name: "Thu hồi", exact: true });
    await expect(page.getByText("Thiết bị này")).toBeVisible();
    await expect(revokeButtons).toHaveCount(1);
    const rows = await page.locator("li, tr").filter({ hasText: /Thiết bị này|Thu hồi/ }).count();
    expect(rows).toBeGreaterThanOrEqual(2);
    await revokeButtons.first().click();
    await expect(revokeButtons).toHaveCount(0);

    // Thiết bị kia bị đăng xuất: tải lại -> về trang đăng nhập
    await other.page.reload();
    await expect(other.page).toHaveURL(/\/login/);
    await other.context.close();

    // Thiết bị hiện tại vẫn đăng nhập
    await page.reload();
    await expect(page.getByText("Thiết bị này")).toBeVisible();
  });

  test("bật 2FA (TOTP) -> đăng xuất -> đăng nhập cần mã", async ({ page }) => {
    const user = newUser("totp");
    await registerFast(page, user, "/account");
    await page.getByRole("button", { name: "Thiết lập xác thực 2 bước" }).click();
    const secret = (await page.locator("code").filter({ hasText: /^[A-Z2-7]{16,}$/ }).first().innerText()).trim();
    expect(secret).toMatch(/^[A-Z2-7]{16,}$/);
    await expect(page.getByRole("img", { name: /Mã QR/ })).toBeVisible();

    // Mã sai bị từ chối
    await page.getByLabel("Mã xác thực").fill("000000");
    await page.getByRole("button", { name: "Bật 2FA" }).click();
    await expect(page.getByRole("alert").filter({ hasText: /Mã/ }).first()).toBeVisible();

    await page.getByLabel("Mã xác thực").fill(await freshTotp(secret));
    await page.getByRole("button", { name: "Bật 2FA" }).click();
    await expect(page.getByText("Xác thực 2 bước đang bật.")).toBeVisible();

    // Đăng xuất
    await page.goto("/chat");
    await page.getByRole("button", { name: "Đăng xuất" }).click();
    await expect(page).toHaveURL(/\/login/);

    // Đăng nhập: mật khẩu đúng nhưng cần mã
    await page.getByLabel("Email").fill(user.email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(user.password);
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    await expect(page.getByText("Tài khoản đã bật xác thực 2 bước.")).toBeVisible();
    await page.getByLabel("Mã xác thực").fill("123456" === (await freshTotp(secret)) ? "654321" : "123456");
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    await expect(page.getByText(/Mã xác thực chưa đúng|không đúng/)).toBeVisible();
    await page.getByLabel("Mã xác thực").fill(await freshTotp(secret));
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    await expect(page).toHaveURL(/\/chat/);
    await expect(composer(page)).toBeVisible();
  });

  test("quên mật khẩu -> link trong email (log console) -> đặt lại -> đăng nhập bằng mật khẩu mới", async ({ page }) => {
    const user = newUser("forgot");
    await registerFast(page, user);
    await expect(composer(page)).toBeVisible();
    await page.context().clearCookies();

    const since = new Date(Date.now() - 2000).toISOString();
    await page.goto("/forgot-password");
    await page.getByLabel("Email").fill(user.email);
    await page.getByRole("button", { name: "Gửi liên kết" }).click();
    await expect(page.getByRole("alert").or(page.getByText(/kiểm tra|hộp thư/i)).first()).toBeVisible();

    const link = await waitForEmailLink(since, "/reset-password");
    await page.goto(pathOf(link));
    const newPassword = "Mat-khau-moi-2026!";
    await page.getByLabel("Mật khẩu mới", { exact: true }).fill(newPassword);
    await page.getByLabel("Nhập lại mật khẩu mới").fill(newPassword);
    await page.getByRole("button", { name: "Đặt lại mật khẩu" }).click();
    await expect(page.getByText("Đã đặt lại mật khẩu.")).toBeVisible();

    // Link chỉ dùng được một lần
    const reuse = await page.request.post("/api/v1/auth/reset-password", {
      data: { token: new URL(link).searchParams.get("token"), new_password: "Another-pass-2026!" },
    });
    expect(reuse.status()).toBe(400);

    // Mật khẩu cũ không còn dùng được
    await loginUI(page, user);
    await expect(page.getByText(/Email hoặc mật khẩu (chưa|không) đúng/)).toBeVisible();
    await loginUI(page, { ...user, password: newPassword });
    await expect(page).toHaveURL(/\/chat/);
    await expect(composer(page)).toBeVisible();
  });
});
