// Dữ liệu và logic thuần của trang chủ (dùng được ở server lẫn client, không phụ thuộc React).

import type { Plan } from "./types";
import type { Locale, PlainKey, Translator } from "./i18n/core";

export type CorpusMeta = {
  documents: number;
  provisions: number;
  articles: number;
  updated_at: string | null;
  fields: string[];
};

export type Persona = { id: string; title: PlainKey; body: PlainKey; questions: PlainKey[] };

export const PERSONAS: Persona[] = [
  {
    id: "employee",
    title: "landing.persona.employee.title",
    body: "landing.persona.employee.body",
    questions: ["landing.persona.employee.q1", "landing.persona.employee.q2", "landing.persona.employee.q3"],
  },
  {
    id: "hr",
    title: "landing.persona.hr.title",
    body: "landing.persona.hr.body",
    questions: ["landing.persona.hr.q1", "landing.persona.hr.q2", "landing.persona.hr.q3"],
  },
  {
    id: "tax",
    title: "landing.persona.tax.title",
    body: "landing.persona.tax.body",
    questions: ["landing.persona.tax.q1", "landing.persona.tax.q2", "landing.persona.tax.q3"],
  },
  {
    id: "legal",
    title: "landing.persona.legal.title",
    body: "landing.persona.legal.body",
    questions: ["landing.persona.legal.q1", "landing.persona.legal.q2", "landing.persona.legal.q3"],
  },
];

/** Three sample questions under the hero ask box (one per audience, from different fields). */
export const HERO_EXAMPLES: { q: PlainKey; persona: string }[] = [
  { q: "landing.persona.hr.q1", persona: "hr" },
  { q: "landing.persona.tax.q1", persona: "tax" },
  { q: "landing.persona.legal.q1", persona: "legal" },
];

/** Nhãn lĩnh vực theo mã legal_field của kho văn bản; mã lạ -> null (hiện nguyên mã). */
const FIELD_LABELS: Record<string, PlainKey> = {
  lao_dong: "landing.field.lao_dong",
  thue_tncn: "landing.field.thue_tncn",
  bhxh: "landing.field.bhxh",
  mau: "landing.field.mau",
};

export function fieldLabel(t: Translator, field: string): string {
  const key = FIELD_LABELS[field];
  return key ? t(key) : field;
}

/** Lĩnh vực chưa hỗ trợ (nói rõ để người dùng không hỏi nhầm). */
export const UNSUPPORTED: PlainKey[] = [
  "landing.unsupported.land",
  "landing.unsupported.criminal",
  "landing.unsupported.family",
  "landing.unsupported.enterprise",
  "landing.unsupported.otherTax",
];

export const FAQ_TEASER: { q: PlainKey; a: PlainKey }[] = [
  { q: "faq.q1", a: "faq.a1" },
  { q: "faq.q2", a: "faq.a2" },
  { q: "faq.q3", a: "faq.a3" },
  { q: "faq.q6", a: "faq.a6" },
  { q: "faq.q7", a: "faq.a7" },
];

/** Chuẩn hóa phản hồi /corpus/meta (bỏ trường thừa, chặn giá trị sai kiểu). */
export function parseCorpusMeta(raw: unknown): CorpusMeta | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? Math.floor(v) : 0);
  const documents = num(r.documents);
  if (!documents) return null;
  return {
    documents,
    provisions: num(r.provisions),
    articles: num(r.articles),
    updated_at: typeof r.updated_at === "string" ? r.updated_at : null,
    fields: Array.isArray(r.fields) ? r.fields.filter((f): f is string => typeof f === "string" && !!f) : [],
  };
}

/** Bỏ thẻ định dạng (<privacy>…</privacy>) để dùng trong JSON-LD / meta. */
export function stripTags(text: string): string {
  return text.replace(/<\/?[a-z][a-z0-9]*>/g, "");
}

// ---------------------------------------------------------------------- SEO
export const SITE_NAME = "LexCite VN";

/** Trang riêng tư / cần đăng nhập: không cho lập chỉ mục. */
export const ROBOTS_DISALLOW = ["/chat", "/account", "/admin", "/api", "/share", "/billing", "/auth"];

export function siteUrl(env: Record<string, string | undefined> = process.env): string {
  const raw = env.SITE_URL || env.WEB_URL || "http://localhost:3000";
  return raw.replace(/\/+$/, "");
}

/** Đường dẫn trang chủ theo ngôn ngữ: tiếng Việt ở "/", tiếng Anh ở "/en". */
export function localeHome(locale: Locale): string {
  return locale === "en" ? "/en" : "/";
}

export function priceOffers(plans: Plan[], base: string) {
  return plans
    .filter((p) => p.id === "free" || p.price_vnd > 0)
    .map((p) => ({
      "@type": "Offer",
      name: p.name,
      price: String(p.price_vnd),
      priceCurrency: "VND",
      url: `${base}/pricing`,
      category: p.price_vnd ? "subscription" : "free",
    }));
}

export function buildJsonLd(opts: { base: string; locale: Locale; t: Translator; plans: Plan[] }): object[] {
  const { base, locale, t, plans } = opts;
  const url = `${base}${localeHome(locale)}`;
  return [
    {
      "@context": "https://schema.org",
      "@type": "Organization",
      "@id": `${base}/#organization`,
      name: SITE_NAME,
      url: `${base}/`,
      logo: `${base}/favicon.ico`,
    },
    {
      "@context": "https://schema.org",
      "@type": "WebApplication",
      name: SITE_NAME,
      url,
      applicationCategory: "BusinessApplication",
      operatingSystem: "Web",
      inLanguage: ["vi", "en"],
      description: t("meta.description"),
      publisher: { "@id": `${base}/#organization` },
      offers: priceOffers(plans, base),
    },
    {
      "@context": "https://schema.org",
      "@type": "FAQPage",
      inLanguage: locale,
      mainEntity: FAQ_TEASER.map((f) => ({
        "@type": "Question",
        name: t(f.q),
        acceptedAnswer: { "@type": "Answer", text: stripTags(t(f.a)) },
      })),
    },
  ];
}

/** JSON an toàn để nhúng trong <script type="application/ld+json"> (chặn `</script>`). */
export function jsonLdString(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
