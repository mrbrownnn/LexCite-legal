import { describe, expect, it } from "vitest";
import { sourceLabel } from "./sourceLabel";

const LC = "Bộ luật Lao động số 45/2019/QH14";

describe("sourceLabel", () => {
  it("one clause of a law with an English name", () => {
    const s = {
      citation: `Khoản 1 Điều 35 ${LC}`,
      citation_en: "Article 35.1, Labour Code No. 45/2019/QH14 (Khoản 1 Điều 35 Bộ luật Lao động)",
      doc_title: LC,
    };
    expect(sourceLabel(s, "en")).toEqual({
      title: "Article 35.1, Labour Code 2019",
      subtitle: `Khoản 1 Điều 35 · ${LC}`,
    });
    expect(sourceLabel(s, "vi")).toEqual({ title: "Khoản 1 Điều 35, Bộ luật Lao động 2019", subtitle: LC });
  });

  it("merges several clauses of one article into a range", () => {
    const s = {
      citation:
        `Khoản 2 Điều 139 ${LC}; Khoản 1 Điều 139 ${LC} (được sửa đổi, bổ sung bởi Luật Dân số số 113/2025/QH15); ` +
        `Khoản 4 Điều 139 ${LC}; Khoản 3 Điều 139 ${LC}`,
      citation_en:
        "Article 139.2, Labour Code No. 45/2019/QH14 (Khoản 2 Điều 139 Bộ luật Lao động); Article 139.1, Labour Code No. 45/2019/QH14 (as amended by 113/2025/QH15) (…)",
      doc_title: LC,
    };
    expect(sourceLabel(s, "en").title).toBe("Article 139 (1-4), Labour Code 2019");
    expect(sourceLabel(s, "vi").title).toBe("Điều 139 (khoản 1-4), Bộ luật Lao động 2019");
  });

  it("comma list of clauses and parenthesised clause lists", () => {
    expect(
      sourceLabel(
        {
          citation: "Khoản 1, 3, 4 Điều 10 Luật Thuế thu nhập cá nhân số 109/2025/QH15",
          citation_en: "Article 10.1, 10.3, 10.4, Law on Personal Income Tax No. 109/2025/QH15 (…)",
        },
        "en",
      ).title,
    ).toBe("Article 10 (1, 3, 4), Law on Personal Income Tax 2025");
    expect(
      sourceLabel(
        {
          citation: `Điều 36 ${LC} (khoản 2; điểm b khoản 1; khoản 3)`,
          citation_en: "Article 36, Labour Code No. 45/2019/QH14 (…)",
        },
        "en",
      ).title,
    ).toBe("Article 36 (1-3), Labour Code 2019");
  });

  it("documents without an English name fall back to type and number", () => {
    const decree =
      "Nghị định quy định chi tiết và hướng dẫn thi hành một số điều của Bộ luật Lao động về điều kiện lao động và quan hệ lao động số 145/2020/NĐ-CP";
    const s = {
      citation: `Khoản 2 Điều 7 ${decree}`,
      citation_en: "Article 7.2, Decree No. 145/2020/NĐ-CP (Khoản 2 Điều 7 Nghị định số 145/2020/NĐ-CP)",
      doc_title: decree,
    };
    expect(sourceLabel(s, "en").title).toBe("Article 7.2, Decree No. 145/2020/NĐ-CP");
    expect(sourceLabel(s, "vi")).toEqual({ title: "Khoản 2 Điều 7, Nghị định số 145/2020/NĐ-CP", subtitle: decree });
  });

  it("points within one clause", () => {
    const d = "Nghị định quy định chi tiết số 253/2026/NĐ-CP";
    expect(
      sourceLabel({ citation: `Điểm c Khoản 2 Điều 48 ${d}`, citation_en: "Article 48.2(c), Decree No. 253/2026/NĐ-CP" }, "en")
        .title,
    ).toBe("Article 48.2(c), Decree No. 253/2026/NĐ-CP");
    expect(sourceLabel({ citation: `Điều 48 ${d} (điểm c khoản 2; điểm b khoản 2)` }, "vi").title).toBe(
      "Khoản 2 Điều 48 (điểm b, c), Nghị định số 253/2026/NĐ-CP",
    );
  });

  it("number-only document names", () => {
    const s = {
      citation: "Điểm c Khoản 3 Điều 11 88/2020/NĐ-CP (được sửa đổi, bổ sung bởi Nghị định số 158/2025/NĐ-CP)",
      doc_title: "88/2020/NĐ-CP",
    };
    expect(sourceLabel(s, "en").title).toBe("Article 11.3(c), Decree No. 88/2020/NĐ-CP");
  });

  it("whole article", () => {
    expect(
      sourceLabel({ citation: `Điều 140 ${LC}`, citation_en: "Article 140, Labour Code No. 45/2019/QH14 (…)" }, "en").title,
    ).toBe("Article 140, Labour Code 2019");
  });

  it("keeps unrecognised citations as they are", () => {
    const s = { citation: "Đoạn 3 tài liệu Nội quy công ty", citation_en: "Paragraph 3, document Nội quy công ty", doc_title: "Nội quy" };
    expect(sourceLabel(s, "en")).toEqual({ title: "Paragraph 3, document Nội quy công ty", subtitle: "Nội quy" });
    expect(sourceLabel(s, "vi").title).toBe("Đoạn 3 tài liệu Nội quy công ty");
  });

  it("does not merge different articles", () => {
    const s = { citation: `Khoản 1 Điều 35 ${LC}; Khoản 1 Điều 36 ${LC}`, doc_title: LC };
    expect(sourceLabel(s, "vi").title).toBe(s.citation);
  });
});
