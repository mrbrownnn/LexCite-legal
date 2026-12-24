import { expect, test } from "@playwright/test";
import {
  ask,
  composer,
  expectNoJwtInStorage,
  newUser,
  Q_NOTICE,
  registerFast,
  registerUI,
  sourcesPanel,
  waitAnswers,
} from "./helpers";

test.describe("Hỏi đáp", () => {
  test("đăng ký -> hỏi -> nguồn, trích dẫn, miễn trừ, góp ý", async ({ page }) => {
    const user = newUser("chat");
    await registerUI(page, user);
    await expect(page).toHaveURL(/\/chat$/);
    await expect(page.getByRole("heading", { name: "Bạn cần tìm hiểu quy định nào?" })).toBeVisible();

    // Theo dõi luồng SSE: câu trả lời đến dần (token) chứ không phải một cục
    const stream = page.waitForResponse(
      (r) => /\/conversations\/[^/]+\/messages$/.test(r.url()) && r.request().method() === "POST",
    );
    await ask(page, Q_NOTICE, { waitFinal: false });
    const res = await stream;
    expect(res.headers()["content-type"]).toContain("text/event-stream");
    const body = await res.text();
    expect(body).toContain("event: sources");
    expect(body.indexOf("event: sources")).toBeLessThan(body.indexOf("event: token"));
    expect(body.indexOf("event: token")).toBeLessThan(body.indexOf("event: final"));
    expect(body).toContain("event: final");

    await waitAnswers(page, 1);
    await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);

    // Bảng nguồn mở với Điều 35
    const panel = sourcesPanel(page);
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("heading", { name: /Điều 35/ }).first()).toBeVisible();
    await expect(page.locator("main")).toContainText("45 ngày");
    // Lưu ý pháp lý chỉ còn một dòng dưới ô nhập, không lặp dưới từng câu trả lời
    await expect(page.locator("main").getByText(/Chỉ để tham khảo, không thay thế tư vấn pháp lý/)).toHaveCount(1);

    // Chip [1] mở và tô sáng nguồn 1
    await page.locator("main").getByRole("button", { name: "Xem nguồn số 1" }).first().click();
    const card = panel.locator("#source-1");
    await expect(card.getByRole("button", { name: "Thu gọn" })).toBeVisible();
    await expect(card.locator("mark").first()).toContainText("45 ngày");
    await expect(card.locator(".flash")).toHaveCount(1);

    // Đóng bảng rồi bấm chip lần nữa: bảng mở lại
    await panel.getByRole("button", { name: "Đóng bảng nguồn" }).click();
    await expect(panel).toBeHidden();
    await page.locator("main").getByRole("button", { name: "Xem nguồn số 1" }).first().click();
    await expect(sourcesPanel(page)).toBeVisible();

    // Không thích + ghi chú
    const fb = page.waitForResponse((r) => /\/messages\/[^/]+\/feedback$/.test(r.url()));
    await page.getByRole("button", { name: "Câu trả lời chưa tốt" }).click();
    await page.getByLabel("Câu trả lời chưa ổn ở đâu? (không bắt buộc)").fill("Thiếu trường hợp hợp đồng thử việc");
    await page.getByRole("button", { name: "Gửi góp ý" }).click();
    expect((await fb).status()).toBe(204);
    await expect(page.getByText("Cảm ơn bạn đã góp ý!")).toBeVisible();
    await expect(page.getByRole("button", { name: "Câu trả lời chưa tốt" })).toHaveAttribute("aria-pressed", "true");
  });

  test("gợi ý tiếp theo, sửa câu hỏi, tạo lại, tải lại trang giữ hội thoại", async ({ page }) => {
    const user = newUser("chat2");
    await registerFast(page, user);
    await ask(page, Q_NOTICE);

    // Bấm gợi ý -> câu hỏi mới
    await expect(page.getByText("Bạn có thể hỏi tiếp")).toBeVisible();
    const chips = page.getByText("Bạn có thể hỏi tiếp").locator("xpath=..").getByRole("button");
    await expect(chips.first()).toBeVisible();
    const suggestion = (await chips.first().innerText()).trim();
    await chips.first().click();
    await waitAnswers(page, 2);
    await expect(page.locator("main").getByText(suggestion, { exact: true }).first()).toBeVisible();

    // Sửa câu hỏi đầu tiên -> các tin nhắn sau bị thay thế
    const firstQ = page.locator("main").getByText(Q_NOTICE, { exact: true });
    await firstQ.hover();
    await page.getByRole("button", { name: "Sửa câu hỏi" }).first().click();
    const edited = "Hợp đồng lao động xác định thời hạn 24 tháng nghỉ việc báo trước bao nhiêu ngày?";
    await page.getByRole("textbox", { name: "Sửa câu hỏi" }).fill(edited);
    await page.getByRole("button", { name: "Gửi lại" }).click();
    await waitAnswers(page, 1);
    await expect(page.locator("main").getByText(edited, { exact: true })).toBeVisible();
    // Chỉ còn một câu hỏi (câu hỏi gợi ý phía sau đã bị thay thế)
    await expect(page.getByRole("button", { name: "Sửa câu hỏi" })).toHaveCount(1);
    await expect(page.locator("main .rounded-tr-md").filter({ hasText: suggestion })).toHaveCount(0);

    // Rate limit gói Free là 3 câu/phút: đợi bucket hồi lại trước khi tạo lại
    await page.waitForTimeout(21_000);
    const regen = page.waitForResponse((r) => /\/messages$/.test(r.url()) && r.request().method() === "POST");
    await page.getByRole("button", { name: "Tạo lại câu trả lời" }).click();
    expect((await regen).status()).toBe(200);
    await waitAnswers(page, 1);
    await expect(page.locator("main")).toContainText("30 ngày");

    // Tải lại: phiên được khôi phục bằng cookie refresh, hội thoại còn nguyên
    const url = page.url();
    await page.reload();
    await expect(page).toHaveURL(url);
    await expect(page.locator("main").getByText(edited, { exact: true })).toBeVisible();
    await waitAnswers(page, 1);
    await expect(sourcesPanel(page)).toBeVisible();
    await expectNoJwtInStorage(page);

    // Cookie refresh là HttpOnly, access token không nằm trong cookie đọc được bằng JS
    const cookies = await page.context().cookies();
    const refresh = cookies.find((c) => c.name === "lq_refresh");
    expect(refresh?.httpOnly).toBe(true);
    expect(await page.evaluate(() => document.cookie)).not.toContain("lq_refresh");
  });

  test("hai tab cùng lúc vẫn giữ đăng nhập (refresh song song)", async ({ page, context }) => {
    const user = newUser("tabs");
    await registerFast(page, user);
    await expect(composer(page)).toBeVisible();

    // Hai tab mới cùng khởi động -> cùng gọi /auth/refresh với cùng cookie
    const [a, b] = await Promise.all([context.newPage(), context.newPage()]);
    await Promise.all([a.goto("/chat"), b.goto("/chat")]);
    for (const p of [a, b]) {
      await expect(composer(p)).toBeVisible();
      await expect(p).toHaveURL(/\/chat/);
    }
    // Tải lại lần nữa cả hai: phiên vẫn còn (không bị thu hồi do nghi dùng lại token)
    await Promise.all([a.reload(), b.reload()]);
    for (const p of [a, b]) {
      await expect(composer(p)).toBeVisible();
      await expect(p).toHaveURL(/\/chat/);
    }
    await page.reload();
    await expect(composer(page)).toBeVisible();
    await expectNoJwtInStorage(a);
  });

  test("ngày áp dụng: 2095-01-01 dùng mức phí đã sửa đổi 150.000", async ({ page }) => {
    const user = newUser("asof");
    await registerFast(page, user);
    await page.getByRole("button", { name: /Chọn ngày áp dụng/ }).click();
    await page.getByLabel("Ngày áp dụng pháp luật:").fill("2095-01-01");
    await ask(page, "Mức phí thử nghiệm là bao nhiêu?");
    const main = page.locator("main");
    await expect(main).toContainText("150.000");
    await expect(main).not.toContainText("100.000");
    const panel = sourcesPanel(page);
    await expect(panel).toBeVisible();
    await expect(panel.locator("#source-1")).toContainText("02/2094/QH99");
  });

  test("đăng xuất -> /chat chuyển về /login", async ({ page }) => {
    const user = newUser("logout");
    await registerFast(page, user);
    await expect(composer(page)).toBeVisible();
    await page.getByRole("button", { name: "Đăng xuất" }).click();
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/chat");
    await expect(page).toHaveURL(/\/login\?next=%2Fchat/);
    await expect(page.getByLabel("Email")).toBeVisible();
    // Phiên đã bị thu hồi phía máy chủ: refresh bằng cookie cũ (nếu còn) bị từ chối
    expect((await page.request.post("/api/v1/auth/refresh")).status()).toBe(401);
  });
});
