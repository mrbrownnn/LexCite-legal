import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { ask, composer, newUser, Q_NOTICE, registerFast, sourcesPanel, waitAnswers } from "./helpers";

/** Trang thanh toán: chọn thẻ quốc tế (mock Stripe) rồi bấm Thanh toán. */
async function payByCard(page: Page) {
  await expect(page.getByRole("heading", { name: "Thanh toán", exact: true })).toBeVisible();
  await page.getByRole("radio", { name: /Thẻ quốc tế/ }).check();
  await page.getByRole("button", { name: "Thanh toán", exact: true }).click();
}

test.describe("Gói Free, nâng cấp, tài liệu riêng", () => {
  test("Free: hỏi 4 câu liên tiếp -> thông báo giới hạn tốc độ có đếm ngược", async ({ page }) => {
    const user = newUser("rate");
    await registerFast(page, user);
    const qs = [
      Q_NOTICE,
      "Thời giờ làm việc bình thường tối đa bao nhiêu giờ một ngày?",
      "Người sử dụng lao động là ai?",
    ];
    for (const [i, q] of qs.entries()) {
      await ask(page, q, { waitFinal: false });
      await waitAnswers(page, i + 1);
    }
    const fourth = "Người lao động là ai theo Bộ luật Lao động?";
    const limited = page.waitForResponse((r) => /\/messages$/.test(r.url()) && r.request().method() === "POST");
    await ask(page, fourth, { waitFinal: false });
    const res = await limited;
    expect(res.status()).toBe(429);
    expect(res.headers()["retry-after"]).toMatch(/^\d+$/);

    const hint = page.getByText(/Bạn hỏi hơi nhanh\. Thử lại sau \d+ giây nhé\./).last();
    await expect(hint).toBeVisible();
    const n1 = Number(/(\d+) giây/.exec((await hint.innerText()) ?? "")![1]);
    expect(n1).toBeGreaterThan(0);
    // Câu hỏi bị từ chối vẫn nằm trong ô soạn thảo, nút gửi bị khóa
    await expect(composer(page)).toHaveValue(fourth);
    await expect(page.getByRole("button", { name: "Gửi câu hỏi" })).toBeDisabled();
    // Đếm ngược giảm dần
    await expect
      .poll(async () => Number(/(\d+) giây/.exec(await hint.innerText())?.[1] ?? "0"), { timeout: 5_000 })
      .toBeLessThan(n1);
    // Không có câu hỏi thứ 4 trong khung chat
    await expect(page.locator("main").getByText(fourth, { exact: true }).and(page.locator(":not(textarea)"))).toHaveCount(0);
  });

  test("Free: export -> gợi ý nâng cấp; mua Pro (mock) -> export tải PDF", async ({ page }) => {
    const user = newUser("upgrade");
    await registerFast(page, user);
    await ask(page, Q_NOTICE);

    // Export trên gói Free -> hộp thoại nâng cấp
    await page.getByRole("button", { name: "Xuất PDF" }).click();
    const dialog = page.getByRole("dialog", { name: "Nâng cấp để dùng tính năng này" });
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText(/Pro/);
    const chatUrl = page.url();

    // Bảng giá -> Nâng cấp lên Pro -> trang thanh toán thử nghiệm
    await page.goto("/pricing");
    // Business không mua trực tuyến: hiện "Liên hệ" thay vì giá 0 đ
    const business = page.locator("section", { has: page.getByRole("heading", { name: "Business", exact: true }) });
    await expect(business).toContainText("Liên hệ");
    await business.getByRole("button", { name: "Liên hệ tư vấn" }).click();
    const contact = page.getByRole("dialog", { name: "Liên hệ tư vấn gói Business" });
    await expect(contact.getByText(/được báo giá riêng/)).toBeVisible();
    await expect(page).toHaveURL(/\/pricing$/);
    await contact.getByRole("button", { name: "Đóng" }).click();
    await expect(contact).toBeHidden();
    await page.getByRole("button", { name: /Nâng cấp lên Pro/ }).click();
    await expect(page).toHaveURL(/\/checkout\?plan=pro/);
    await payByCard(page);
    await expect(page).toHaveURL(/\/billing\/mock\?plan=pro/);
    await expect(page.getByRole("heading", { name: "Thanh toán thử nghiệm" })).toBeVisible();
    await page.locator("button.btn-primary").first().click();
    await expect(page).toHaveURL(/\/account\/billing\?success=1/);
    await expect(page.getByText("Thanh toán thành công!")).toBeVisible();
    await expect(page.locator("dd").first()).toHaveText("Pro");

    // Bảng giá hiện "Gói hiện tại" cho Pro
    await page.goto("/pricing");
    await expect(page.locator("section", { has: page.getByRole("heading", { name: "Pro", exact: true }) }).getByRole("button")).toHaveText(
      "Gói hiện tại",
    );

    // Export giờ tải về PDF thật
    await page.goto(chatUrl);
    await waitAnswers(page, 1);
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Xuất PDF" }).click()]);
    expect(download.suggestedFilename()).toMatch(/\.pdf$/);
    const file = await download.path();
    expect(readFileSync(file).subarray(0, 5).toString()).toBe("%PDF-");
  });

  test("Pro: tải tài liệu riêng (.txt) rồi hỏi -> nội dung xuất hiện trong nguồn", async ({ page }) => {
    const user = newUser("docs");
    await registerFast(page, user, "/pricing");
    await page.getByRole("button", { name: /Nâng cấp lên Pro/ }).click();
    await payByCard(page);
    await expect(page).toHaveURL(/\/billing\/mock/);
    await page.locator("button.btn-primary").first().click();
    await expect(page).toHaveURL(/\/account\/billing/);

    await page.goto("/account/documents");
    const content = [
      "QUY CHẾ NỘI BỘ CÔNG TY TNHH SAO MAI",
      "",
      "Điều 1. Phụ cấp ăn trưa",
      "1. Mỗi nhân viên được hưởng phụ cấp ăn trưa 730.000 đồng mỗi tháng.",
      "2. Phụ cấp ăn trưa được trả cùng kỳ lương hằng tháng.",
      "",
      "Điều 2. Ngày nghỉ sinh nhật",
      "Nhân viên được nghỉ một ngày có hưởng lương vào dịp sinh nhật.",
      "",
    ].join("\n");
    const upload = page.waitForResponse((r) => r.url().endsWith("/api/v1/documents") && r.request().method() === "POST");
    await page.locator('input[type="file"]').setInputFiles({
      name: "quy-che-sao-mai.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(content, "utf8"),
    });
    expect((await upload).status()).toBe(201);
    await expect(page.getByText(/Đã tải lên/)).toBeVisible();

    await page.goto("/chat");
    await ask(page, "Phụ cấp ăn trưa của nhân viên Công ty Sao Mai là bao nhiêu mỗi tháng?");
    await expect(page.locator("main")).toContainText("730.000");
    await expect(sourcesPanel(page)).toContainText(/quy-che-sao-mai|QUY CHẾ NỘI BỘ|Sao Mai/i);
  });
});
