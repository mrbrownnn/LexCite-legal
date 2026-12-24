import { describe, expect, it } from "vitest";
import { createTranslator, MESSAGE_KEYS, SEED_MESSAGES } from "./i18n/core";
import { FALLBACK_PLANS } from "./plans";
import {
  buildJsonLd,
  FAQ_TEASER,
  jsonLdString,
  localeHome,
  parseCorpusMeta,
  PERSONAS,
  priceOffers,
  ROBOTS_DISALLOW,
  siteUrl,
  stripTags,
  landingDate,
  SCOPE,
  scopeView,
  type CorpusMeta,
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
    expect(FAQ_TEASER).toHaveLength(5);
  });

  it("parseCorpusMeta chặn dữ liệu sai, giữ đơn vị văn bản / điều / khoản", () => {
    expect(parseCorpusMeta(null)).toBeNull();
    expect(parseCorpusMeta({ documents: 0 })).toBeNull();
    expect(
      parseCorpusMeta({
        documents: 25, provisions: 900, articles: 400, clauses: 700, updated_at: "2026-12-01T00:00:00+00:00",
        fields: ["lao_dong", 3, ""], fields_detail: [{ field: "lao_dong", documents: 25, articles: 400 }, { x: 1 }],
        documents_list: [{ doc_id: "45/2019/QH14", title: "Bộ luật Lao động", legal_field: "lao_dong" }, null],
      }),
    ).toEqual({
      documents: 25, provisions: 900, articles: 400, clauses: 700, updated_at: "2026-12-01T00:00:00+00:00",
      fields: ["lao_dong"], fields_detail: [{ field: "lao_dong", documents: 25, articles: 400 }],
      documents_list: [{ doc_id: "45/2019/QH14", title: "Bộ luật Lao động", legal_field: "lao_dong" }],
    });
    // API cũ chưa có clauses -> null (trang chủ ẩn ô khoản thay vì hiện 0)
    expect(parseCorpusMeta({ documents: 3, articles: "x" })).toMatchObject({ articles: 0, clauses: null, updated_at: null, fields: [] });
  });

  it("ngày trên trang chủ: tiếng Việt dd/mm/yyyy, không lệch múi giờ", () => {
    expect(landingDate("vi", "2021-01-01")).toBe("01/01/2021");
    expect(landingDate("vi", "2026-12-19T05:36:11+00:00")).toBe("19/12/2026");
    expect(landingDate("en", "2021-01-01")).toBe("Jan 1, 2021");
    expect(landingDate("en", null)).toBe("—");
  });

  describe("phạm vi lấy từ dữ liệu", () => {
    const meta = (extra: Partial<CorpusMeta> = {}): CorpusMeta => ({
      documents: 10, provisions: 0, articles: 0, clauses: null, updated_at: null, fields: [],
      fields_detail: [
        { field: "lao_dong", documents: 9, articles: 528 },
        { field: "dan_su", documents: 4, articles: 983 },
        { field: "doanh_nghiep", documents: 4, articles: 367 },
      ],
      documents_list: [{ doc_id: "59/2020/QH14", title: "Luật Doanh nghiệp", legal_field: "doanh_nghiep" }],
      ...extra,
    });
    const view = (m: CorpusMeta | null, id: string) => scopeView(m).find((v) => v.row.id === id)!;

    it("mỗi lĩnh vực có nhãn và mô tả hai ngôn ngữ", () => {
      for (const r of SCOPE) for (const k of [r.label, r.texts]) expect(vi(k)).not.toBe(en(k));
    });

    it("có văn bản -> trạng thái đã quyết; không có -> Not yet", () => {
      expect(view(meta(), "labour")).toMatchObject({ status: "covered", documents: 9, articles: 528 });
      expect(view(meta(), "civil").status).toBe("partial");
      expect(view(meta(), "criminal")).toMatchObject({ status: "notYet", documents: 0 });
      expect(view(meta(), "traffic").status).toBe("notYet");
    });

    it("doanh nghiệp lên Covered khi có Luật Đầu tư và Luật Thương mại", () => {
      expect(view(meta(), "enterprise").status).toBe("partial");
      const more = meta().documents_list.concat(
        { doc_id: "61/2020/QH14", title: "Luật Đầu tư", legal_field: "doanh_nghiep" },
        { doc_id: "36/2005/QH11", title: "Luật Thương mại", legal_field: "doanh_nghiep" },
      );
      expect(view(meta({ documents_list: more }), "enterprise").status).toBe("covered");
    });

    it("không tải được số liệu -> giữ trạng thái đã quyết, hình sự vẫn Not yet", () => {
      expect(view(null, "labour").status).toBe("covered");
      expect(view(null, "criminal").status).toBe("notYet");
    });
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
