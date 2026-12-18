import { describe, expect, it } from "vitest";
import { buyerErrors, EMPTY_BUYER, isValidTaxCode, orderCodeFromParams, periodSummary } from "./billing";

describe("isValidTaxCode", () => {
  it("kiểm tra chữ số kiểm tra của MST 10 số", () => {
    expect(isValidTaxCode("0100109106")).toBe(true);
    expect(isValidTaxCode("0101243150")).toBe(true);
    expect(isValidTaxCode("0100109107")).toBe(false);
  });
  it("chi nhánh và số định danh cá nhân", () => {
    expect(isValidTaxCode("0100109106-001")).toBe(true);
    expect(isValidTaxCode("0100109106-000")).toBe(false);
    expect(isValidTaxCode("001099012345")).toBe(true);
    expect(isValidTaxCode("12345")).toBe(false);
  });
});

describe("buyerErrors", () => {
  it("cá nhân: không bắt buộc, nhưng có thì phải hợp lệ", () => {
    expect(buyerErrors(EMPTY_BUYER)).toEqual({});
    expect(buyerErrors({ ...EMPTY_BUYER, email: "sai" })).toEqual({ email: "invalid" });
  });
  it("doanh nghiệp: bắt buộc tên, MST, địa chỉ, email", () => {
    expect(buyerErrors({ ...EMPTY_BUYER, type: "company" })).toEqual({
      company_name: "required",
      tax_code: "required",
      address: "required",
      email: "required",
    });
    expect(
      buyerErrors({ type: "company", name: "", company_name: "A", tax_code: "0100109107", address: "HN", email: "a@b.vn" }),
    ).toEqual({ tax_code: "invalid" });
  });
});

describe("periodSummary", () => {
  const periods = [
    { plan_id: "pro", months: 1, price_vnd: 149000 },
    { plan_id: "pro", months: 3, price_vnd: 399000 },
    { plan_id: "pro", months: 12, price_vnd: 1490000 },
  ];
  it("giá mỗi tháng và phần trăm tiết kiệm", () => {
    expect(periodSummary(periods, "pro", 1)).toEqual({ price: 149000, perMonth: 149000, savePct: 0 });
    expect(periodSummary(periods, "pro", 3)).toEqual({ price: 399000, perMonth: 133000, savePct: 11 });
    expect(periodSummary(periods, "pro", 12)?.savePct).toBe(17);
    expect(periodSummary(periods, "pro", 6)).toBeNull();
  });
});

describe("orderCodeFromParams", () => {
  it("đọc mã đơn từ PayOS hoặc VNPay", () => {
    expect(orderCodeFromParams(new URLSearchParams("order=100001&code=00"))).toBe(100001);
    expect(orderCodeFromParams(new URLSearchParams("provider=vnpay&vnp_TxnRef=100002&vnp_ResponseCode=00"))).toBe(100002);
    expect(orderCodeFromParams(new URLSearchParams("order=abc"))).toBeNull();
  });
});
