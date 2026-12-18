// Thanh toán trong nước (PayOS VietQR, VNPay) theo kỳ trả trước + thẻ quốc tế (Stripe). Hàm thuần, có test.

export type PayMethod = "payos" | "vnpay" | "card";
export type Period = { plan_id: string; months: number; price_vnd: number };
export type BillingOptions = {
  methods: { id: PayMethod; available: boolean }[];
  periods: Period[];
  currency: "VND";
  vat_rate: string;
  sandbox: boolean;
};

export type Buyer = {
  type: "company" | "personal";
  name: string;
  company_name: string;
  tax_code: string;
  address: string;
  email: string;
};

export type InvoiceSummary = {
  status: "pending" | "processing" | "issued" | "failed" | "skipped";
  invoice_number: string | null;
  lookup_code: string | null;
  pdf_url: string | null;
  issued_at: string | null;
  vat_rate: string;
  vat_vnd: number;
  subtotal_vnd: number;
};

export type OrderStatus = "pending" | "paid" | "failed" | "canceled" | "expired" | "refunded";

export type PaymentOrder = {
  order_code: number;
  status: OrderStatus;
  method: "payos" | "vnpay";
  provider: "payos" | "vnpay" | "mock";
  plan_id: string;
  months: number;
  amount_vnd: number;
  refunded_vnd: number;
  created_at: string;
  expires_at: string;
  paid_at: string | null;
  period_end: string | null;
  qr_code: string | null;
  checkout_url: string | null;
  invoice: InvoiceSummary | null;
};

export type CheckoutResponse = {
  url: string;
  order_code?: number;
  method?: PayMethod;
  provider?: string;
  amount_vnd?: number;
};

export const EMPTY_BUYER: Buyer = { type: "personal", name: "", company_name: "", tax_code: "", address: "", email: "" };

const WEIGHTS = [31, 29, 23, 19, 17, 13, 7, 5, 3];

/** MST: 10 số (chữ số kiểm tra N10), 10 số + "-" + 3 số (chi nhánh), hoặc 12 số (định danh cá nhân).
 *  Cùng quy tắc với apps/api/billing/mst.py — máy chủ vẫn kiểm tra lại. */
export function isValidTaxCode(raw: string): boolean {
  const s = raw.replace(/[\s.]/g, "");
  const ten = (v: string) => {
    if (!/^\d{10}$/.test(v)) return false;
    const sum = WEIGHTS.reduce((acc, w, i) => acc + w * Number(v[i]), 0);
    const r = 10 - (sum % 11);
    return r !== 10 && r === Number(v[9]);
  };
  if (/^\d{10}$/.test(s)) return ten(s);
  const m = /^(\d{10})-(\d{3})$/.exec(s);
  if (m) return ten(m[1]) && m[2] !== "000";
  return /^\d{12}$/.test(s);
}

export type BuyerField = "company_name" | "tax_code" | "address" | "email";

/** Trường còn thiếu / sai của thông tin xuất hóa đơn (rỗng = hợp lệ). */
export function buyerErrors(b: Buyer): Partial<Record<BuyerField, "required" | "invalid">> {
  const out: Partial<Record<BuyerField, "required" | "invalid">> = {};
  if (b.type === "company") {
    for (const f of ["company_name", "tax_code", "address", "email"] as const) {
      if (!b[f].trim()) out[f] = "required";
    }
  }
  if (b.tax_code.trim() && !isValidTaxCode(b.tax_code)) out.tax_code = "invalid";
  if (b.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(b.email.trim())) out.email = "invalid";
  return out;
}

/** Giá mỗi tháng và % tiết kiệm so với kỳ 1 tháng. */
export function periodSummary(periods: Period[], plan: string, months: number) {
  const base = periods.find((p) => p.plan_id === plan && p.months === 1);
  const p = periods.find((x) => x.plan_id === plan && x.months === months);
  if (!p) return null;
  const perMonth = Math.round(p.price_vnd / months);
  const savePct = base && months > 1 ? Math.max(0, Math.round((1 - p.price_vnd / (base.price_vnd * months)) * 100)) : 0;
  return { price: p.price_vnd, perMonth, savePct };
}

/** Trang kết quả: mã đơn từ tham số PayOS (?order= / orderCode=) hoặc VNPay (vnp_TxnRef). */
export function orderCodeFromParams(params: URLSearchParams): number | null {
  const raw = params.get("order") ?? params.get("orderCode") ?? params.get("vnp_TxnRef");
  if (!raw || !/^\d+$/.test(raw)) return null;
  return Number(raw);
}

export function isFinal(status: OrderStatus): boolean {
  return status !== "pending";
}
