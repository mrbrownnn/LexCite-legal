// Kiểu dữ liệu theo hợp đồng API (docs/api.md)

export type User = {
  id: string;
  email: string;
  name: string;
  email_verified: boolean;
  totp_enabled: boolean;
  is_admin: boolean;
  locale?: "vi" | "en";
};

export type PlanId = "free" | "pro" | "business";

export type Org = {
  id: string;
  name: string;
  role: "owner" | "admin" | "member";
  plan: PlanId;
  personal: boolean;
};

export type Entitlements = {
  questions_per_day: number | null;
  rate_per_minute: number;
  history_days: number | null;
  fallback_model: boolean;
  private_docs: number;
  export: boolean;
  members: number | null;
  api_keys: boolean;
  watch_provisions: boolean;
};

export type AuthResponse = { access_token: string; expires_in: number; user: User };

export type Usage = {
  questions_today: number;
  questions_per_day: number | null;
  rate_per_minute: number;
  cost_today_usd: number;
};

export type MeResponse = { user: User; org: Org; entitlements: Entitlements; usage: Usage };

export type Source = {
  n: number;
  dieu_id: string;
  doc_id: string;
  citation: string;
  /** Trích dẫn kèm tên tiếng Anh, ví dụ "Article 35.1, Labour Code … (Khoản 1 Điều 35 …)". */
  citation_en?: string;
  doc_title: string;
  validity: string;
  /** Mã hiệu lực không phụ thuộc ngôn ngữ: valid | amended | valid_until | expired. */
  validity_code?: string;
  url: string;
  highlights: string[];
  provision_ids: string[];
  article_text: string;
  score: number;
  ocr: boolean;
};

export type AnswerStatus =
  | "ok"
  | "partially_verified"
  | "regenerated"
  | "no_basis"
  | "greeting"
  | "out_of_scope"
  | "llm_unavailable"
  | "refused"
  | "retrieval_only"
  | "blocked_injection";

export type FinalEvent = {
  message_id: string;
  answer: string;
  disclaimer: string;
  sources: Source[];
  cited: number[];
  suggestions: string[];
  clarify: { question: string; options: string[] } | null;
  status: AnswerStatus;
  verification?: { fail_ratio: number; failed: { text: string; reasons: string[] }[] };
  cost_usd: number;
  latency_ms: number;
  cached?: boolean;
  /** Ngôn ngữ của câu trả lời. */
  lang?: "vi" | "en";
  /** Ngôn ngữ người dùng đã viết câu hỏi (có thể khác ngôn ngữ giao diện). */
  detected_lang?: "vi" | "en";
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  payload: FinalEvent | null;
  feedback: -1 | 1 | null;
  created_at: string;
};

export type ConversationSummary = { id: string; title: string; updated_at: string };
export type Conversation = { id: string; title: string; messages: Message[] };
export type SharedConversation = { title: string; messages: Message[] };

export type Understanding = {
  standalone_question: string;
  intent: string;
  as_of_date: string | null;
  user_facts: unknown;
  lang?: "vi" | "en";
  detected_lang?: "vi" | "en";
};

export type SessionInfo = {
  id: string;
  user_agent: string;
  ip: string;
  created_at: string;
  last_used_at: string;
  current: boolean;
};

export type DocumentReviewStatus = "approved" | "pending" | "rejected";
export type PrivateDocument = {
  doc_id: string;
  title: string;
  chunks: number;
  created_at: string;
  injection_score?: number;
  review_status: DocumentReviewStatus;
};
export type DocumentUploadResult = PrivateDocument & {
  flagged_chunks: number;
  warning: { code: string; message: string } | null;
};
export type Watch = { provision_id: string; citation: string; created_at: string; changed: boolean };

export type Plan = {
  id: PlanId;
  name: string;
  price_vnd: number;
  price_usd_cents: number;
  entitlements: Entitlements;
};

export type Subscription = {
  plan_id: PlanId;
  status: string;
  current_period_end: string | null;
  grace_until: string | null;
  provider: string;
};

export type OrgMember = { user_id: string; email: string; name: string; role: Org["role"] };
export type ApiKey = {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
};

export type AdminStats = {
  /** Số liệu là dữ liệu mẫu (seed): hiện nhãn "Demo data". */
  demo_data?: boolean;
  users: number;
  orgs: number;
  paying_orgs: number;
  questions_today: number;
  cost_today_usd: number;
  cost_by_day: { day: string; cost_usd: number; questions: number }[];
};
export type AdminUser = {
  id: string;
  email: string;
  name: string;
  plan: PlanId;
  org_id: string;
  created_at: string;
  questions_30d: number;
  cost_30d_usd: number;
};
export type AdminCost = {
  org_id: string;
  org_name: string;
  plan: PlanId;
  questions: number;
  cost_usd: number;
  revenue_usd: number;
};
export type AdminFeedback = {
  message_id: string;
  question: string;
  answer: string;
  note: string | null;
  created_at: string;
};
export type AdminLead = {
  id: string;
  name: string;
  email: string;
  company: string;
  team_size: number;
  message: string;
  org_id: string | null;
  org_name: string | null;
  org_plan: PlanId | null;
  created_at: string;
};
export type AdminOrgPlan = {
  org_id: string;
  plan_id: PlanId;
  status: string;
  current_period_end: string | null;
  grace_until: string | null;
  provider: string;
};
export type EvalCandidate = { id: string; question: string; answer: string; note: string | null; status: string };

export type AdminTranslation = {
  key: string;
  values: Record<"vi" | "en", string | null>;
  seed: Record<"vi" | "en", string | null>;
  source: Record<"vi" | "en", "seed" | "admin" | null>;
  missing: ("vi" | "en")[];
  changed: ("vi" | "en")[];
  untranslated: boolean;
  placeholders: Record<"vi" | "en", string[]>;
  updated_at: string | null;
};

export type AdminTranslationList = {
  locales: ("vi" | "en")[];
  counts: { total: number; missing: number };
  items: AdminTranslation[];
};

export type AiTraceBrief = {
  id: string;
  created_at: string;
  status: string;
  source: string;
  lang: string | null;
  model: string | null;
  cost_usd: number | null;
  latency_ms: number | null;
  ttft_ms: number | null;
  top_score: number | null;
  cached: boolean;
  fallback: string | null;
  provider_failover: boolean;
  sample_reason: string;
  feedback: number | null;
  trace_id: string | null;
};
export type AiOverview = {
  days: number;
  demo_data?: boolean;
  questions: number;
  cost_usd: number;
  cost_by_day: { day: string; model: string; cost_usd: number; questions: number }[];
  status_mix: { status: string; count: number; ratio: number }[];
  stage_latency_ms: { stage: string; count: number; p50: number; p95: number }[];
  latency_ms: { p50: number | null; p95: number | null; ttft_p50: number | null };
  traces: number;
  verification_failure_rate: number | null;
  fallback_rate: number | null;
  thumbs_down: number;
  lowest_scoring: AiTraceBrief[];
  recent_problems: AiTraceBrief[];
};
export type AiTraceDetail = AiTraceBrief & {
  org_id: string;
  message_id: string | null;
  conversation_id: string | null;
  sample_weight: number;
  input_tokens: number;
  output_tokens: number;
  stage_ms: Record<string, number>;
  retrieved: { chunk_id: string; score: number; source: string }[];
  verification: { fail_ratio: number; failed: number; cited: number } | null;
  question_sha256: string | null;
  question_len: number | null;
  question: string | null;
  answer: string | null;
  feedback_note: string | null;
};
