import { expect, test } from "@playwright/test";
import { Q_NOTICE, waitAnswers } from "./helpers";

test.describe("Trang chủ", () => {
  test("ô hỏi ở trang chủ -> trang dùng thử trả lời ngay, câu hỏi không nằm trong URL", async ({ page }) => {
    const events: string[] = [];
    page.on("request", (r) => {
      if (r.url().endsWith("/api/v1/events") && r.method() === "POST") events.push(JSON.parse(r.postData() || "{}").name);
    });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Hỏi luật Việt Nam. Xem đúng điều khoản trả lời.");
    await page.getByLabel("Câu hỏi pháp luật của bạn").fill(Q_NOTICE);
    await page.getByRole("button", { name: "Đặt câu hỏi", exact: true }).click();

    await expect(page).toHaveURL(/\/try$/);
    await expect(page.locator("main")).toContainText(Q_NOTICE);
    await waitAnswers(page, 1);
    await expect(page.locator("main")).toContainText("45 ngày");
    expect(await page.evaluate(() => sessionStorage.getItem("lq_pending_q"))).toBeNull();
    expect(events).toEqual(expect.arrayContaining(["landing_view", "guest_question"]));
  });

  test("câu hỏi mẫu theo đối tượng và phạm vi lấy từ kho văn bản", async ({ page }) => {
    await page.goto("/");
    const coverage = page.getByTestId("coverage-supported");
    await expect(coverage.getByText("Văn bản", { exact: true })).toBeVisible();
    await expect(coverage.locator("dd").first()).toHaveText(/^\d+/);
    await expect(page.getByTestId("coverage-unsupported")).toContainText("Đất đai");
    await expect(page.getByRole("link", { name: "Đề xuất lĩnh vực" })).toHaveAttribute("href", "/pricing?contact=field");
    for (const id of ["employee", "hr", "tax", "legal"]) {
      expect(await page.getByTestId(`persona-${id}`).getByRole("button").count()).toBeGreaterThanOrEqual(2);
    }
    await expect(page.getByTestId("legal-disclaimer")).toContainText("không phải là tư vấn pháp lý");
  });

  test("đổi sang tiếng Anh -> URL /en và nội dung tiếng Anh; đổi lại -> /", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("language-switcher").first().selectOption("en");
    await expect(page).toHaveURL(/\/en$/);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Ask Vietnamese law. See the exact article.");
    await expect(page.getByRole("heading", { name: "What we cover today" })).toBeVisible();
    await expect(page.getByLabel("Your legal question")).toBeVisible();

    await page.getByTestId("language-switcher").first().selectOption("vi");
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("heading", { name: "Phạm vi hiện tại" })).toBeVisible();
  });

  test("SEO: meta, canonical, hreflang, Open Graph, JSON-LD, robots và sitemap", async ({ page, request }) => {
    for (const [path, lang, title] of [
      ["/", "vi", "Hỏi đáp pháp luật"],
      ["/en", "en", "Vietnamese legal Q&A"],
    ] as const) {
      await page.goto(path);
      await expect(page.locator("html")).toHaveAttribute("lang", lang);
      await expect(page).toHaveTitle(new RegExp(title));
      await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /.{40,}/);
      await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", path === "/" ? /^https?:\/\/[^/]+\/?$/ : /\/en$/);
      await expect(page.locator('link[rel="alternate"][hreflang="vi"]')).toHaveCount(1);
      await expect(page.locator('link[rel="alternate"][hreflang="en"]')).toHaveAttribute("href", /\/en$/);
      await expect(page.locator('link[rel="alternate"][hreflang="x-default"]')).toHaveCount(1);
      await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", new RegExp(`/og\\?lang=${lang}`));
      await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");

      const ld = await page.locator('script[type="application/ld+json"]').first().textContent();
      const types = (JSON.parse(ld || "[]") as { "@type": string }[]).map((x) => x["@type"]);
      expect(types).toEqual(["Organization", "WebApplication", "FAQPage"]);
    }

    const og = await request.get("/og?lang=en");
    expect(og.status()).toBe(200);
    expect(og.headers()["content-type"]).toContain("image/png");

    const robots = await (await request.get("/robots.txt")).text();
    for (const p of ["/chat", "/account", "/admin", "/api"]) expect(robots).toContain(`Disallow: ${p}`);
    expect(robots).toContain("Sitemap:");
    const sitemap = await (await request.get("/sitemap.xml")).text();
    expect(sitemap).toContain("/en</loc>");
    expect(sitemap).toContain('hreflang="en"');
  });
});
