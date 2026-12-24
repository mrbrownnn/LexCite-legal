// Dữ liệu và logic thuần của trang chủ (dùng được ở server lẫn client, không phụ thuộc React).

import type { Plan } from "./types";
import content from "./landingContent.json";
import type { Locale, PlainKey, Translator } from "./i18n/core";

export type FieldDetail = { field: string; documents: number; articles: number };
export type CorpusDoc = { doc_id: string; title: string; legal_field: string };

/** GET /corpus/meta: the single source for landing numbers. Units: documents (văn bản), articles (điều),
 *  clauses (khoản; null when the API predates the field). `provisions` is the indexed-chunk count, not shown. */
export type CorpusMeta = {
  documents: number;
  provisions: number;
  articles: number;
  clauses: number | null;
  updated_at: string | null;
  fields: string[];
  fields_detail: FieldDetail[];
  documents_list: CorpusDoc[];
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

/** Verbatim law text for the feature rows (checked against the corpus by tests/test_hero_demo.py). */
export const LANDING_CONTENT: {
  answersGenerated: string;
  cite: { provision_id: string; point: string; breadcrumb: string };
  validity: {
    dates: string[];
    versions: { id: string; provision_id: string; valid_from: string; valid_to: string | null; text: string }[];
  };
} = content;

export type Audience = {
  id: string;
  title: PlainKey;
  body: PlainKey;
  question: PlainKey;
  answer: PlainKey;
  sources: PlainKey;
  more: PlainKey[];
};

/** Audience tabs: one real question per audience with an excerpt of the product's answer (generated 2026-12-24). */
export const AUDIENCES: Audience[] = [
  {
    id: "employee",
    title: "landing.persona.employee.title",
    body: "landing.persona.employee.body",
    question: "landing.persona.employee.q2",
    answer: "landing.aud.employee.a",
    sources: "landing.aud.employee.src",
    more: ["landing.persona.employee.q1", "landing.persona.employee.q3"],
  },
  {
    id: "hr",
    title: "landing.persona.hr.title",
    body: "landing.persona.hr.body",
    question: "landing.persona.hr.q1",
    answer: "landing.aud.hr.a",
    sources: "landing.aud.hr.src",
    more: ["landing.persona.hr.q2", "landing.persona.hr.q3"],
  },
  {
    id: "tax",
    title: "landing.persona.tax.title",
    body: "landing.persona.tax.body",
    question: "landing.persona.tax.q1",
    answer: "landing.aud.tax.a",
    sources: "landing.aud.tax.src",
    more: ["landing.persona.tax.q2", "landing.persona.tax.q3"],
  },
  {
    id: "legal",
    title: "landing.persona.legal.title",
    body: "landing.persona.legal.body",
    question: "landing.persona.legal.q1",
    answer: "landing.aud.legal.a",
    sources: "landing.aud.legal.src",
    more: ["landing.persona.legal.q2", "landing.persona.legal.q3"],
  },
];

// ---------------------------------------------------------------------- scope
export type ScopeStatus = "covered" | "partial" | "notYet";

export type ScopeRow = {
  id: string;
  label: PlainKey;
  texts: PlainKey;
  /** legal_field codes of the corpus that make up this area. */
  fields: string[];
  /** Status while the area has documents. */
  status: Exclude<ScopeStatus, "notYet">;
  /** Partial areas that become Covered once every listed law title is in the corpus. */
  coveredWhen?: string[];
  /** No documents loaded today (used when the corpus stats are unavailable). */
  empty?: boolean;
};

/** Areas shown in the Scope table. Status comes from the corpus: no documents -> Not yet; a Partial area flips to
 *  Covered once the laws in `coveredWhen` are loaded. Decided with the product owner on 2026-12-24. */
export const SCOPE: ScopeRow[] = [
  { id: "labour", label: "landing.scope.labour", texts: "landing.scope.labour.texts", fields: ["lao_dong"], status: "covered" },
  { id: "insurance", label: "landing.scope.insurance", texts: "landing.scope.insurance.texts", fields: ["bao_hiem"], status: "covered" },
  { id: "tax", label: "landing.scope.tax", texts: "landing.scope.tax.texts", fields: ["thue"], status: "covered" },
  { id: "land", label: "landing.scope.land", texts: "landing.scope.land.texts", fields: ["bat_dong_san"], status: "covered" },
  { id: "data", label: "landing.scope.data", texts: "landing.scope.data.texts", fields: ["du_lieu_ca_nhan"], status: "covered" },
  { id: "consumer", label: "landing.scope.consumer", texts: "landing.scope.consumer.texts", fields: ["nguoi_tieu_dung"], status: "covered" },
  { id: "traffic", label: "landing.scope.traffic", texts: "landing.scope.traffic.texts", fields: ["giao_thong"], status: "covered" },
  { id: "civil", label: "landing.scope.civil", texts: "landing.scope.civil.texts", fields: ["dan_su"], status: "partial" },
  {
    id: "enterprise",
    label: "landing.scope.enterprise",
    texts: "landing.scope.enterprise.texts",
    fields: ["doanh_nghiep"],
    status: "partial",
    coveredWhen: ["Luật Đầu tư", "Luật Thương mại"],
  },
  { id: "criminal", label: "landing.scope.criminal", texts: "landing.scope.criminal.texts", fields: ["hinh_su"], status: "partial", empty: true },
];

export type ScopeView = { row: ScopeRow; status: ScopeStatus; documents: number; articles: number };

/** Status and evidence per area from /corpus/meta. Without meta, areas keep their decided status (counts 0). */
export function scopeView(meta: CorpusMeta | null): ScopeView[] {
  return SCOPE.map((row) => {
    if (!meta) return { row, status: row.empty ? "notYet" : row.status, documents: 0, articles: 0 };
    const detail = meta.fields_detail.filter((d) => row.fields.includes(d.field));
    const documents = detail.reduce((n, d) => n + d.documents, 0);
    const articles = detail.reduce((n, d) => n + d.articles, 0);
    let status: ScopeStatus = documents > 0 ? row.status : "notYet";
    if (status === "partial" && row.coveredWhen) {
      const titles = meta.documents_list.filter((d) => row.fields.includes(d.legal_field)).map((d) => d.title);
      if (row.coveredWhen.every((law) => titles.some((title) => title === law || title.startsWith(`${law} `)))) {
        status = "covered";
      }
    }
    return { row, status, documents, articles };
  });
}

/** Landing dates: "Dec 19, 2026" in English, "19/12/2026" in Vietnamese; calendar days do not drift by time zone. */
export function landingDate(locale: Locale, iso: string | null | undefined): string {
  if (!iso) return "—";
  const day = iso.slice(0, 10);
  const d = new Date(`${day}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return locale === "vi"
    ? d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" })
    : d.toLocaleDateString("en-US", { dateStyle: "medium", timeZone: "UTC" });
}

export const FAQ_TEASER: { q: PlainKey; a: PlainKey }[] = [
  { q: "faq.q1", a: "faq.a1" },
  { q: "faq.q2", a: "faq.a2" },
  { q: "faq.q3", a: "faq.a3" },
  { q: "landing.faq.data.q", a: "landing.faq.data.a" },
  { q: "faq.q7", a: "faq.a7" },
];

/** Chuẩn hóa phản hồi /corpus/meta (bỏ trường thừa, chặn giá trị sai kiểu). */
export function parseCorpusMeta(raw: unknown): CorpusMeta | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? Math.floor(v) : 0);
  const str = (v: unknown) => (typeof v === "string" ? v : "");
  const list = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is Record<string, unknown> => !!x && typeof x === "object") : []);
  const documents = num(r.documents);
  if (!documents) return null;
  return {
    documents,
    provisions: num(r.provisions),
    articles: num(r.articles),
    clauses: typeof r.clauses === "number" && r.clauses > 0 ? Math.floor(r.clauses) : null,
    updated_at: typeof r.updated_at === "string" ? r.updated_at : null,
    fields: Array.isArray(r.fields) ? r.fields.filter((f): f is string => typeof f === "string" && !!f) : [],
    fields_detail: list(r.fields_detail)
      .map((d) => ({ field: str(d.field), documents: num(d.documents), articles: num(d.articles) }))
      .filter((d) => d.field),
    documents_list: list(r.documents_list)
      .map((d) => ({ doc_id: str(d.doc_id), title: str(d.title), legal_field: str(d.legal_field) }))
      .filter((d) => d.doc_id),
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
