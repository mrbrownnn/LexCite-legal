import type { Entitlements, Plan } from "./types";
import { formatLimit } from "./format";
import type { Locale, PlainKey, Translator } from "./i18n/core";

/** Bảng giá dự phòng khi không gọi được GET /plans (chỉ để hiển thị). */
export const FALLBACK_PLANS: Plan[] = [
  {
    id: "free",
    name: "Free",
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

export function planTagline(t: Translator, id: string): string {
  switch (id) {
    case "free":
      return t("plan.free.tagline");
    case "pro":
      return t("plan.pro.tagline");
    case "business":
      return t("plan.business.tagline");
    default:
      return "";
  }
}

type Row = {
  label: PlainKey;
  value: (e: Entitlements, t: Translator, locale: Locale) => string | boolean;
  /** Giá trị tự đủ nghĩa, hiện một mình trên thẻ gói. */
  standalone?: boolean;
};

export const ENTITLEMENT_ROWS: Row[] = [
  { label: "plan.row.questionsPerDay", value: (e, t, l) => formatLimit(t, l, e.questions_per_day) },
  { label: "plan.row.rate", value: (e, t) => t("plan.value.perMinute", { n: e.rate_per_minute }) },
  {
    label: "plan.row.history",
    value: (e, t) => (e.history_days === null ? t("plan.value.forever") : t("plan.value.days", { n: e.history_days })),
  },
  { label: "plan.row.fallbackModel", value: (e) => e.fallback_model },
  {
    label: "plan.row.privateDocs",
    value: (e, t) => (e.private_docs > 0 ? t("plan.value.documents", { n: e.private_docs }) : false),
  },
  { label: "plan.row.export", value: (e) => e.export },
  { label: "plan.row.watch", value: (e) => e.watch_provisions },
  {
    label: "plan.row.members",
    value: (e, t, l) =>
      e.members === null
        ? t("plan.value.unlimitedUsers")
        : e.members === 1
          ? t("plan.value.oneUser")
          : t("plan.value.users", { n: formatLimit(t, l, e.members) }),
    // Trên thẻ gói chỉ hiện giá trị ("1 user"), không kèm nhãn "Members:".
    standalone: true,
  },
  { label: "plan.row.apiKeys", value: (e) => e.api_keys },
];
