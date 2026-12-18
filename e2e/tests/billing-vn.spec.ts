import { expect, test } from "@playwright/test";
import { apiLogs, newUser, registerFast } from "./helpers";

// Stack dev: BILLING_PROVIDER=mock, chưa có khóa PayOS/VNPay -> cổng giả lập đi đúng luồng đơn trả trước
// (đơn, trang QR hỏi trạng thái, kích hoạt gói, hóa đơn điện tử mock, email).
test.describe("Thanh toán trong nước (VietQR / VNPay, giả lập)", () => {
  test("VietQR 3 tháng + hóa đơn doanh nghiệp -> QR -> đã thanh toán -> lịch sử có hóa đơn", async ({ page }) => {
    const since = new Date().toISOString();
    const user = newUser("vnpay");
    await registerFast(page, user, "/pricing");
    await page.getByRole("button", { name: /Nâng cấp lên Pro/ }).click();
    await expect(page).toHaveURL(/\/checkout\?plan=pro/);
    await expect(page.getByText("Môi trường thử nghiệm")).toBeVisible();

    await expect(page.getByRole("radio", { name: /Chuyển khoản VietQR/ })).toBeChecked();
    await page.getByRole("radio", { name: /3 tháng/ }).check({ force: true });
    await expect(page.locator("aside")).toContainText("399.000");

    await page.getByLabel("Xuất hóa đơn cho doanh nghiệp / thông tin riêng").check();
    await page.getByRole("radio", { name: "Doanh nghiệp / tổ chức" }).check();
    await page.getByLabel(/Tên công ty/).fill("Công ty TNHH Sao Mai");
    await page.getByLabel(/Mã số thuế/).fill("0100109107");
    await page.getByLabel(/Địa chỉ/).fill("1 Tràng Tiền, Hoàn Kiếm, Hà Nội");
    await page.getByLabel(/Email nhận hóa đơn/).fill("ketoan@saomai.example.com");
    await page.getByRole("button", { name: "Thanh toán", exact: true }).click();
    await expect(page.getByText("Mã số thuế không hợp lệ")).toBeVisible();
    await page.getByLabel(/Mã số thuế/).fill("0100109106");
    await page.getByRole("button", { name: "Thanh toán", exact: true }).click();

    await expect(page).toHaveURL(/\/billing\/pay\/\d+/);
    const code = /\/billing\/pay\/(\d+)/.exec(page.url())![1];
    await expect(page.getByRole("heading", { name: "Quét mã để thanh toán" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Mã VietQR thanh toán" })).toBeVisible();
    await expect(page.getByText(/Đang chờ thanh toán/)).toBeVisible();
    await page.getByRole("button", { name: "Giả lập đã thanh toán" }).click();

    await expect(page).toHaveURL(new RegExp(`/billing/result\\?order=${code}`));
    await expect(page.getByRole("heading", { name: "Thanh toán thành công" })).toBeVisible();

    await page.getByRole("link", { name: "Xem thanh toán" }).click();
    await expect(page).toHaveURL(/\/account\/billing/);
    await expect(page.locator("dd").first()).toHaveText("Pro");
    const row = page.locator("tr", { hasText: `#${code}` });
    await expect(row).toContainText("Đã thanh toán");
    await expect(row).toContainText("399.000");
    // Hóa đơn phát hành nền ngay sau khi thanh toán (provider mock)
    await expect(async () => {
      await page.reload();
      await expect(page.locator("tr", { hasText: `#${code}` }).getByRole("link", { name: /Hóa đơn/ })).toBeVisible({
        timeout: 2_000,
      });
    }).toPass({ timeout: 20_000 });
    // Thông tin xuất hóa đơn được lưu cho lần sau
    await expect(page.getByLabel(/Mã số thuế/)).toHaveValue("0100109106");
    // Email hóa đơn gửi tới người mua (EMAIL_PROVIDER=console)
    await expect.poll(() => apiLogs(since).includes("Hóa đơn điện tử"), { timeout: 20_000 }).toBe(true);
  });

  test("Hủy đơn VNPay đang chờ -> trang kết quả báo không thành công", async ({ page }) => {
    const user = newUser("vnpaycancel");
    await registerFast(page, user, "/checkout?plan=pro");
    await page.getByRole("radio", { name: /VNPay/ }).check();
    await page.getByRole("button", { name: "Thanh toán", exact: true }).click();
    await expect(page).toHaveURL(/\/billing\/pay\/\d+/);
    await page.getByRole("button", { name: "Hủy đơn" }).click();
    await expect(page).toHaveURL(/\/billing\/result\?order=\d+/);
    await expect(page.getByRole("heading", { name: "Thanh toán không thành công" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Thử lại" })).toHaveAttribute("href", "/checkout?plan=pro");
  });
});
