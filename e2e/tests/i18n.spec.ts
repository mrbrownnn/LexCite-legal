import { expect, test } from "@playwright/test";
import { composer, freshTotp, newUser, promoteAdmin, registerFast } from "./helpers";

const EN_DISCLAIMER = /For reference only, not a substitute for legal advice/;

test.describe("Ngôn ngữ giao diện", () => {
  test("hỏi tiếng Anh trên giao diện tiếng Việt nhận câu trả lời tiếng Anh", async ({ page }) => {
    await registerFast(page, newUser("i18n-auto"));
    await expect(page.locator("html")).toHaveAttribute("lang", "vi");

    await composer(page).fill("How many days' notice must an employee give to quit an indefinite-term labour contract?");
    await page.getByRole("button", { name: "Gửi câu hỏi" }).click();
    await expect(page.locator("main").getByText(EN_DISCLAIMER)).toHaveCount(1, { timeout: 45_000 });
    await expect(page.locator("main [lang='en']").filter({ hasText: EN_DISCLAIMER })).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("lang", "vi");
    await expect(page.getByTestId("language-hint")).toContainText("Would you like to switch the interface to English too?");
    await expect(page.getByRole("complementary", { name: "Nguồn trích dẫn" }).locator("article").first()).toBeVisible();
  });

  test("chuyển sang tiếng Anh -> giao diện tiếng Anh, hỏi tiếng Anh -> trả lời kèm nguồn", async ({ page }) => {
    const user = newUser("i18n");
    await registerFast(page, user);
    await expect(composer(page)).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("lang", "vi");

    const saved = page.waitForResponse((r) => r.url().endsWith("/api/v1/me") && r.request().method() === "PATCH");
    await page.getByTestId("language-switcher").first().selectOption("en");
    expect((await saved).status()).toBe(200);

    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { name: "What would you like to know about the law?" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

    // Lưu vào hồ sơ: tải lại vẫn là tiếng Anh, kể cả trang render ở server
    await page.reload();
    await expect(page.getByRole("heading", { name: "What would you like to know about the law?" })).toBeVisible();
    await page.goto("/faq");
    await expect(page.getByRole("heading", { name: "FAQ", exact: true })).toBeVisible();
    await page.goto("/chat");

    await composer(page).fill("How many days' notice must an employee give to quit an indefinite-term labour contract?");
    await page.getByRole("button", { name: "Send question" }).click();
    await expect(page.locator("main").getByText(EN_DISCLAIMER)).toHaveCount(1, { timeout: 45_000 });
    await expect(page.locator("main [lang='en']").first()).toBeVisible();

    const panel = page.getByRole("complementary", { name: "Sources" });
    await expect(panel).toBeVisible();
    await expect(panel.locator("article").first()).toBeVisible();
    await expect(panel.locator("[data-validity]").first()).toBeVisible();

    // Chuyển lại tiếng Việt
    await page.getByTestId("language-switcher").first().selectOption("vi");
    await expect(page.locator("html")).toHaveAttribute("lang", "vi");
    await expect(page.getByRole("button", { name: "Đăng xuất" })).toBeVisible();
  });

  test("quản trị sửa bản dịch -> thấy sau khi tải lại; placeholder sai bị chặn", async ({ page }) => {
    const user = newUser("i18nadm", "Quản trị Bản dịch");
    await registerFast(page, user, "/account");
    promoteAdmin(user.email);
    await page.reload();
    await page.getByRole("button", { name: "Thiết lập xác thực 2 bước" }).click();
    const secret = (await page.locator("code").filter({ hasText: /^[A-Z2-7]{16,}$/ }).first().innerText()).trim();
    await page.getByLabel("Mã xác thực").fill(await freshTotp(secret));
    await page.getByRole("button", { name: "Bật 2FA" }).click();
    await expect(page.getByText("Xác thực 2 bước đang bật.")).toBeVisible();

    await page.goto("/admin");
    await page.getByRole("link", { name: "Bản dịch giao diện" }).click();
    await expect(page).toHaveURL(/\/admin\/i18n$/);
    await page.locator("#i18n-q").fill("landing.ctaTitle");
    await page.getByRole("button", { name: "Tìm", exact: true }).click();

    const key = "landing.ctaTitle";
    const marker = `Try it now (E2E ${Date.now()})`;
    await page.getByTestId(`i18n-cell-en-${key}`).click();
    const box = page.getByRole("textbox", { name: new RegExp(`${key.replace(".", "\\.")}.*English`) });

    // Thêm {tham số} lạ: bị chặn ngay trên giao diện
    await box.fill("Try {oops}");
    await expect(page.getByRole("alert").filter({ hasText: "token" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Lưu", exact: true })).toBeDisabled();

    const put = page.waitForResponse((r) => r.url().endsWith("/api/v1/admin/i18n") && r.request().method() === "PUT");
    await box.fill(marker);
    await page.getByRole("button", { name: "Lưu", exact: true }).click();
    expect((await put).status()).toBe(200);
    await expect(page.getByTestId(`i18n-cell-en-${key}`)).toContainText(marker);

    // Trang chủ tiếng Anh dùng giá trị mới sau khi tải lại
    await page.goto("/");
    await page.getByTestId("language-switcher").first().selectOption("en");
    await page.reload();
    await expect(page.getByRole("heading", { name: marker })).toBeVisible();

    // Khôi phục bản gốc để không ảnh hưởng lần chạy sau
    await page.goto("/admin/i18n");
    await page.locator("#i18n-q").fill(key);
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByTestId(`i18n-cell-en-${key}`).click();
    await page.getByRole("button", { name: "Restore original" }).click();
    await expect(page.getByTestId(`i18n-cell-en-${key}`)).toContainText("Try it with your own question");
  });
});
