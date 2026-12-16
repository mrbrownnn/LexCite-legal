import { expect, test } from "@playwright/test";
import {
  ask,
  composer,
  freshTotp,
  loginUI,
  newPage,
  newUser,
  pathOf,
  promoteAdmin,
  Q_NOTICE,
  registerFast,
  registerUI,
  setPlan,
} from "./helpers";

test.describe("Chia sẻ, quản trị, tổ chức", () => {
  test("link chia sẻ mở chỉ-xem trong ngữ cảnh mới không cần đăng nhập", async ({ page, browser }) => {
    const user = newUser("share");
    await registerFast(page, user);
    await ask(page, Q_NOTICE);
    const shared = page.waitForResponse((r) => /\/share$/.test(r.url()) && r.request().method() === "POST");
    await page.getByRole("button", { name: "Chia sẻ" }).click();
    const { url } = (await (await shared).json()) as { url: string };
    const modal = page.getByRole("dialog", { name: "Chia sẻ cuộc trò chuyện" });
    await expect(modal).toBeVisible();
    await expect(modal.locator("code")).toContainText("/share/");

    const anon = await newPage(browser);
    await anon.page.goto(pathOf(url));
    await expect(anon.page.getByText("Chỉ xem · được chia sẻ công khai")).toBeVisible();
    await expect(anon.page.getByText(Q_NOTICE).first()).toBeVisible();
    await expect(anon.page.getByText("45 ngày").first()).toBeVisible();
    // Không có ô soạn thảo, không có nút góp ý/tạo lại
    await expect(anon.page.locator("#composer-input")).toHaveCount(0);
    await expect(anon.page.getByRole("button", { name: "Tạo lại câu trả lời" })).toHaveCount(0);
    await expect(anon.page.getByRole("button", { name: "Câu trả lời chưa tốt" })).toHaveCount(0);
    // Không có phiên: API riêng tư vẫn bị chặn
    expect((await anon.page.request.get("/api/v1/conversations")).status()).toBe(401);

    // Tắt chia sẻ -> link chết
    await modal.getByRole("button", { name: "Tắt liên kết chia sẻ" }).click();
    await expect(page.getByText("Đã tắt liên kết chia sẻ.")).toBeVisible();
    const gone = await anon.page.request.get(`/api/v1/share/${pathOf(url).split("/").pop()}`);
    expect(gone.status()).toBe(404);
    await anon.context.close();
  });

  test("quản trị: chưa 2FA thấy thông báo bắt buộc 2FA, bật 2FA thì thấy thống kê", async ({ page }) => {
    const user = newUser("admin", "Quản trị E2E");
    await registerFast(page, user);
    await expect(composer(page)).toBeVisible();
    promoteAdmin(user.email);

    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: "Cần bật xác thực 2 bước" })).toBeVisible();
    await page.getByRole("link", { name: "Bật 2FA trong trang Tài khoản" }).click();
    await expect(page).toHaveURL(/\/account$/);

    await page.getByRole("button", { name: "Thiết lập xác thực 2 bước" }).click();
    const secret = (await page.locator("code").filter({ hasText: /^[A-Z2-7]{16,}$/ }).first().innerText()).trim();
    await page.getByLabel("Mã xác thực").fill(await freshTotp(secret));
    await page.getByRole("button", { name: "Bật 2FA" }).click();
    await expect(page.getByText("Xác thực 2 bước đang bật.")).toBeVisible();

    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: "Quản trị", exact: true })).toBeVisible();
    for (const label of ["Người dùng", "Tổ chức", "Tổ chức trả phí", "Câu hỏi hôm nay", "Chi phí hôm nay"]) {
      await expect(page.getByText(label, { exact: true }).first()).toBeVisible();
    }
    // Bảng người dùng tìm được chính mình
    await page.locator("#admin-q").fill(user.email);
    await page.getByRole("button", { name: "Tìm" }).click();
    await expect(page.getByRole("cell", { name: user.email, exact: true })).toBeVisible();

    // Đăng nhập lại cũng cần 2FA
    await page.goto("/chat");
    await page.getByRole("button", { name: "Đăng xuất" }).click();
    await loginUI(page, user, secret);
    await expect(page).toHaveURL(/\/chat/);
    await page.getByRole("link", { name: "Quản trị", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Quản trị", exact: true })).toBeVisible();
  });

  test("Business: mời thành viên -> người được mời chấp nhận qua /invite -> có trong danh sách", async ({
    page,
    browser,
  }) => {
    const owner = newUser("owner", "Chủ Doanh Nghiệp");
    await registerFast(page, owner);
    await expect(composer(page)).toBeVisible();
    await setPlan(owner.email, "business");

    const member = newUser("member", "Thành Viên Mới");
    await page.goto("/account/org");
    await expect(page.getByRole("heading", { name: "Mời thành viên" })).toBeVisible({ timeout: 20_000 });
    await page.getByLabel("Email").fill(member.email);
    await page.getByRole("button", { name: "Gửi lời mời" }).click();
    const link = (await page.locator("code").filter({ hasText: "/invite?token=" }).innerText()).trim();
    expect(link).toMatch(/\/invite\?token=[\w-]+/);

    // Người được mời chưa có tài khoản: mở link -> chuyển tới đăng nhập (giữ next) -> đăng ký -> chấp nhận
    const m = await newPage(browser);
    await m.page.goto(pathOf(link));
    await expect(m.page).toHaveURL(/\/login\?next=%2Finvite%3Ftoken%3D/);
    await m.page.getByRole("link", { name: "Đăng ký miễn phí" }).click();
    await expect(m.page).toHaveURL(/\/register\?next=%2Finvite%3Ftoken%3D/);
    await m.page.getByLabel("Tên của bạn").fill(member.name);
    await m.page.getByLabel("Email").fill(member.email);
    await m.page.getByLabel("Mật khẩu", { exact: true }).fill(member.password);
    await m.page.getByRole("checkbox").check();
    await m.page.getByRole("button", { name: "Đăng ký", exact: true }).click();
    await expect(m.page).toHaveURL(/\/invite\?token=/);
    await expect(m.page.getByText(/Chủ Doanh Nghiệp|tổ chức/).first()).toBeVisible();
    await m.page.getByRole("button", { name: "Tham gia tổ chức" }).click();
    await expect(m.page.getByText(/Bạn đã tham gia/)).toBeVisible();
    // Người được mời giờ thuộc tổ chức Business
    await m.page.goto("/account/org");
    await expect(m.page.getByRole("cell", { name: owner.email, exact: true })).toBeVisible();
    await expect(m.page.getByRole("cell", { name: member.email, exact: true })).toBeVisible();
    // Dùng lại link -> báo không hợp lệ
    await m.page.goto(pathOf(link));
    await m.page.getByRole("button", { name: "Tham gia tổ chức" }).click();
    await expect(m.page.getByText(/không hợp lệ hoặc đã hết hạn/)).toBeVisible();
    await m.context.close();

    // Chủ tổ chức thấy thành viên mới
    await page.reload();
    await expect(page.getByRole("cell", { name: member.email, exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Thành Viên Mới", exact: true })).toBeVisible();
  });

  test("lời mời dành cho email khác bị từ chối", async ({ page, browser }) => {
    const owner = newUser("owner2");
    await registerFast(page, owner);
    await expect(composer(page)).toBeVisible();
    await setPlan(owner.email, "business");
    const res = await page.evaluate(async () => {
      const r = await fetch("/api/v1/auth/refresh", { method: "POST" });
      const { access_token } = await r.json();
      const inv = await fetch("/api/v1/org/invites", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${access_token}` },
        body: JSON.stringify({ email: "someone-else@example.com", role: "member" }),
      });
      return { status: inv.status, body: await inv.json() };
    });
    expect(res.status).toBe(201);
    const other = await newPage(browser);
    await registerUI(other.page, newUser("wrong"), pathOf(res.body.invite_url));
    await expect(other.page).toHaveURL(/\/invite\?token=/);
    await other.page.getByRole("button", { name: "Tham gia tổ chức" }).click();
    await expect(other.page.getByText("Lời mời này dành cho một email khác.")).toBeVisible();
    await other.context.close();
  });
});
