import { describe, expect, it } from "vitest";
import { createTranslator, MESSAGE_KEYS, SEED_MESSAGES } from "./i18n/core";
import { FALLBACK_PLANS } from "./plans";
import {
  buildJsonLd,
  FAQ_TEASER,
  fieldLabel,
  jsonLdString,
  localeHome,
  parseCorpusMeta,
  PERSONAS,
  priceOffers,
  ROBOTS_DISALLOW,
  siteUrl,
  stripTags,
  UNSUPPORTED,
} from "./landing";

const vi = createTranslator("vi", SEED_MESSAGES.vi, { strict: true });
const en = createTranslator("en", SEED_MESSAGES.en, { strict: true });

describe("landing data", () => {
  it("mỗi đối tượng có 2–3 câu hỏi mẫu, đủ bản dịch hai ngôn ngữ và khác nhau", () => {
    expect(PERSONAS).toHaveLength(4);
    for (const p of PERSONAS) {
      expect(p.questions.length).toBeGreaterThanOrEqual(2);
      expect(p.questions.length).toBeLessThanOrEqual(3);
      for (const k of [p.title, p.body, ...p.questions]) {
        expect(MESSAGE_KEYS).toContain(k);
        expect(vi(k)).not.toBe(en(k));
      }
    }
    expect(UNSUPPORTED.length).toBeGreaterThan(0);
    expect(FAQ_TEASER).toHaveLength(5);
  });

  it("nhãn lĩnh vực theo ngôn ngữ, mã lạ giữ nguyên", () => {
    expect(fieldLabel(vi, "thue_tncn")).toBe("Thuế thu nhập cá nhân");
    expect(fieldLabel(en, "thue_tncn")).toBe("Personal income tax");
    expect(fieldLabel(en, "dat_dai")).toBe("dat_dai");
  });

  it("parseCorpusMeta chặn dữ liệu sai", () => {
    expect(parseCorpusMeta(null)).toBeNull();
    expect(parseCorpusMeta({ documents: 0 })).toBeNull();
    expect(
      parseCorpusMeta({ documents: 25, provisions: 900, articles: 400, updated_at: "2026-12-01T00:00:00+00:00", fields: ["lao_dong", 3, ""], documents_list: [] }),
    ).toEqual({ documents: 25, provisions: 900, articles: 400, updated_at: "2026-12-01T00:00:00+00:00", fields: ["lao_dong"] });
    expect(parseCorpusMeta({ documents: 3, articles: "x" })).toMatchObject({ articles: 0, updated_at: null, fields: [] });
  });

  it("URL trang chủ theo ngôn ngữ và SITE_URL", () => {
    expect(localeHome("vi")).toBe("/");
    expect(localeHome("en")).toBe("/en");
    expect(siteUrl({ SITE_URL: "https://luat.example/" })).toBe("https://luat.example");
    expect(siteUrl({})).toBe("http://localhost:3000");
    expect(ROBOTS_DISALLOW).toEqual(expect.arrayContaining(["/chat", "/account", "/admin", "/api"]));
  });
});

describe("JSON-LD", () => {
  it("Organization + WebApplication (offers từ gói) + FAQPage, câu trả lời không còn thẻ", () => {
    const ld = buildJsonLd({ base: "https://luat.example", locale: "en", t: en, plans: FALLBACK_PLANS }) as Record<string, unknown>[];
    expect(ld.map((x) => x["@type"])).toEqual(["Organization", "WebApplication", "FAQPage"]);
    const app = ld[1] as { url: string; offers: { price: string; priceCurrency: string }[] };
    expect(app.url).toBe("https://luat.example/en");
    // Business "liên hệ" (giá 0, không phải free) không có offer giá
    expect(app.offers.map((o) => o.price)).toEqual(["0", "199000"]);
    const faq = ld[2] as { mainEntity: { name: string; acceptedAnswer: { text: string } }[] };
    expect(faq.mainEntity).toHaveLength(5);
    for (const q of faq.mainEntity) expect(q.acceptedAnswer.text).not.toMatch(/<\/?[a-z]+>/);
  });

  it("priceOffers trỏ về trang giá", () => {
    expect(priceOffers(FALLBACK_PLANS, "https://x")[0]).toMatchObject({ url: "https://x/pricing", priceCurrency: "VND" });
  });

  it("chuỗi JSON-LD không thể đóng thẻ script", () => {
    expect(jsonLdString({ a: "</script><script>alert(1)</script>" })).not.toContain("</script>");
    expect(stripTags("Xem <privacy>chính sách</privacy>.")).toBe("Xem chính sách.");
  });
});
