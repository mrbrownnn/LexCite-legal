import { expect, test } from "@playwright/test";
import { ask, markVerified, newUser, psql, Q_NOTICE } from "./helpers";

test.describe("Dùng thử không cần đăng ký", () => {
  test("hỏi thử -> đăng ký -> cuộc trò chuyện được giữ lại", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: "Dùng thử không cần đăng ký" }).first().click();
    await expect(page).toHaveURL(/\/try$/);
    const banner = page.getByRole("status", { name: "Dùng thử" });
    await expect(banner).toContainText(/còn \d+\/\d+ câu hỏi/);

    await ask(page, Q_NOTICE);
    await expect(page.locator("main")).toContainText("45 ngày");
    // Khách không có góp ý / xuất file
    await expect(page.getByRole("button", { name: "Câu trả lời chưa tốt" })).toHaveCount(0);

    const convId = await page.evaluate(() => JSON.parse(localStorage.getItem("lq_guest") || "{}").convId as string);
    expect(convId).toMatch(/^[0-9a-f-]{36}$/);
    expect(psql(`SELECT count(*) FROM conversations WHERE id = '${convId}'`)).toBe("0");

    await banner.getByRole("link", { name: "Đăng ký miễn phí" }).click();
    await expect(page).toHaveURL(/\/register/);
    const user = newUser("guest");
    await page.getByLabel("Tên của bạn").fill(user.name);
    await page.getByLabel("Email").fill(user.email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(user.password);
    await page.getByRole("checkbox").check();
    await page.getByRole("button", { name: "Đăng ký", exact: true }).click();

    // Cùng cuộc trò chuyện, giờ thuộc tài khoản (chưa xác minh: vẫn ở Redis)
    await expect(page).toHaveURL(new RegExp(`/chat/${convId}$`));
    await expect(page.locator("main")).toContainText(Q_NOTICE);
    await expect(page.locator("main")).toContainText("45 ngày");
    expect(await page.evaluate(() => localStorage.getItem("lq_guest"))).toBeNull();

    // Xác minh email -> lần tải kế tiếp chuyển hội thoại vào Postgres, giữ nguyên id
    markVerified(user.email);
    await page.reload();
    await expect(page.locator("main")).toContainText("45 ngày");
    await expect.poll(() => psql(`SELECT count(*) FROM conversations WHERE id = '${convId}'`)).toBe("1");
  });
});
