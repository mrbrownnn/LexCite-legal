import type { Entitlements, Plan } from "./types";
import { formatLimit } from "./format";

/** Bảng giá dự phòng khi không gọi được GET /plans (chỉ để hiển thị). */
export const FALLBACK_PLANS: Plan[] = [
  {
    id: "free",
    name: "Miễn phí",
    price_vnd: 0,
    price_usd_cents: 0,
    entitlements: {
      questions_per_day: 10,
      rate_per_minute: 3,
      history_days: 30,
      fallback_model: false,
      private_docs: 0,
      export: false,
      members: 1,
      api_keys: false,
      watch_provisions: false,
    },
  },
  {
    id: "pro",
    name: "Pro",
    price_vnd: 199000,
    price_usd_cents: 800,
    entitlements: {
      questions_per_day: 200,
      rate_per_minute: 10,
      history_days: null,
      fallback_model: true,
      private_docs: 20,
      export: true,
      members: 1,
      api_keys: false,
      watch_provisions: true,
    },
  },
  {
    id: "business",
    name: "Business",
    price_vnd: 0, // theo hợp đồng — khớp bảng plans trong DB (trang giá hiện "Liên hệ")
    price_usd_cents: 0,
    entitlements: {
      questions_per_day: null,
      rate_per_minute: 30,
      history_days: null,
      fallback_model: true,
      private_docs: 500,
      export: true,
      members: 20,
      api_keys: true,
      watch_provisions: true,
    },
  },
];

export const PLAN_TAGLINES: Record<string, string> = {
  free: "Dùng thử, hỏi nhanh các tình huống thường gặp.",
  pro: "Cho người làm nghề cần tra cứu thường xuyên.",
  business: "Cho văn phòng luật, doanh nghiệp và tích hợp API.",
};

type Row = { label: string; value: (e: Entitlements) => string | boolean };

export const ENTITLEMENT_ROWS: Row[] = [
  { label: "Lượt hỏi mỗi ngày", value: (e) => formatLimit(e.questions_per_day) },
  { label: "Tốc độ tối đa", value: (e) => `${e.rate_per_minute} câu/phút` },
  { label: "Lưu lịch sử", value: (e) => (e.history_days === null ? "Vĩnh viễn" : `${e.history_days} ngày`) },
  { label: "Kiểm tra lại bằng mô hình mạnh hơn", value: (e) => e.fallback_model },
  { label: "Tài liệu riêng", value: (e) => (e.private_docs > 0 ? `${e.private_docs} tài liệu` : false) },
  { label: "Xuất PDF/DOCX", value: (e) => e.export },
  { label: "Theo dõi thay đổi điều khoản", value: (e) => e.watch_provisions },
  { label: "Thành viên", value: (e) => formatLimit(e.members, " người") },
  { label: "Khóa API", value: (e) => e.api_keys },
];
