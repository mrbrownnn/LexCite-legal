# Hợp đồng API (v1)

Nguồn sự thật chung giữa backend (`apps/api`) và frontend (`apps/web`). Mọi đường dẫn có tiền tố `/api/v1`.
Frontend gọi qua rewrite của Next.js (`/api/*` -> API) nên cùng origin; cookie refresh hoạt động không cần CORS.

## Quy ước chung

- Xác thực: `Authorization: Bearer <access_token>` (JWT EdDSA, sống 15 phút). Refresh token nằm trong cookie
  `lq_refresh` (HttpOnly, Secure ở production, SameSite=Lax, Path=`/api/v1/auth`), sống 30 ngày, xoay vòng mỗi lần dùng.
- Lỗi luôn có dạng `{"error": "<mã>", "message": "<thông điệp cho người dùng>", ...}`. `error` là mã ổn định để
  code xử lý; `message` theo ngôn ngữ của yêu cầu (xem "Ngôn ngữ" bên dưới).
  Mã: `invalid_credentials`, `totp_required`, `invalid_totp`, `email_taken`, `weak_password`, `unauthorized`,
  `forbidden`, `plan_required` (403, kèm `feature`), `rate_limited` (429, kèm `retry_after`, header `Retry-After`),
  `quota_exceeded` (429, kèm `limit`, `reset_at`), `not_found`, `validation_error` (422), `email_not_verified`,
  `invalid_token` (400, link xác minh/đặt lại/lời mời sai hoặc hết hạn), `payload_too_large` (413), `internal_error` (500).
- Mọi phản hồi của endpoint có giới hạn tốc độ có header `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- Mọi phản hồi có header `X-Trace-Id` (OpenTelemetry trace id, 32 hex). Gửi kèm khi báo lỗi để tra log / trace / `rag_traces`.
- Giới hạn theo IP (trước khi chạm DB) cho mọi request, chia nhóm: `auth`, `register`, `public` (GET /plans, /share/*,
  /corpus/*), `sales`, `guest`, `anon` (không token), `authed` (trần thô khi có token). Vượt -> 429 `rate_limited`
  + `Retry-After`. Mỗi IP tối đa `SSE_MAX_CONCURRENT_PER_IP` luồng trả lời (SSE) cùng lúc. IPv6 tính theo dải /64.
  Mặc định xem `docs/operations.md` mục 12.
- Mã lỗi thêm: `challenge_failed` (400, đăng ký thiếu/sai thử thách), `email_unverified` (403, tài khoản chưa xác minh
  dùng chia sẻ/góp ý/xuất file; kèm `feature`), `conversation_limit` / `conversation_full` (409, giới hạn hội thoại
  tạm), `guest_token_invalid` / `guest_claimed` (401), `guest_unavailable` (503).
- Thời gian ISO 8601 UTC. Id là UUID.

### Ngôn ngữ (vi | en)

- Ngôn ngữ của một yêu cầu: header `Accept-Language` (q cao nhất trong `vi`/`en`) -> claim `locale` trong access
  token (ngôn ngữ hồ sơ) -> `vi`. Áp dụng cho `message` của lỗi, email gửi trong yêu cầu đó, file export.
- Email gửi ngoài yêu cầu (lời mời, theo dõi văn bản) dùng `users.locale` của người nhận; thông báo lead cho đội bán
  hàng luôn bằng tiếng Việt.
- Bản dịch giao diện lưu trong DB (`ui_messages`, mỗi `(locale, key)` một dòng), nạp từ `db/seed/ui_messages.json`
  khi migrate (không ghi đè dòng admin đã sửa). Hai ngôn ngữ của một key phải có cùng `{tham_số}` và `<thẻ>`.

## Kiểu dữ liệu

```ts
type Locale = "vi" | "en";
type User = { id: string; email: string; name: string; email_verified: boolean; totp_enabled: boolean; is_admin: boolean;
  locale: Locale };
type Org = { id: string; name: string; role: "owner" | "admin" | "member"; plan: "free" | "pro" | "business"; personal: boolean };
type Entitlements = { questions_per_day: number | null; rate_per_minute: number; history_days: number | null;
  fallback_model: boolean; private_docs: number; export: boolean; members: number | null; api_keys: boolean; watch_provisions: boolean };
type AuthResponse = { access_token: string; expires_in: number; user: User };

type Source = {
  n: number;                 // số [n] trong câu trả lời
  dieu_id: string; doc_id: string;
  citation: string;          // "Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14"
  citation_en?: string;      // "Article 35.1, Labour Code No. 45/2019/QH14 (Khoản 1 Điều 35 ...)" — hiện khi giao diện là en
  doc_title: string;
  validity: string;          // nhãn theo ngôn ngữ câu trả lời, chỉ để hiển thị chi tiết
  validity_code?: "valid" | "amended" | "valid_until" | "expired";  // dùng mã này cho badge, không phân tích nhãn
  url: string;               // link bản gốc (có thể rỗng)
  highlights: string[];      // đoạn khoản/điểm cần tô sáng bên trong article_text
  provision_ids: string[];
  article_text: string;      // toàn văn Điều
  score: number; ocr: boolean;
};

type FinalEvent = {
  message_id: string; answer: string; disclaimer: string; sources: Source[]; cited: number[];
  suggestions: string[]; clarify: { question: string; options: string[] } | null;
  status: "ok" | "partially_verified" | "regenerated" | "no_basis" | "greeting" | "out_of_scope"
    | "llm_unavailable" | "refused"   // LLM sự cố / từ chối, vẫn có sources, không trừ hạn mức
    | "blocked_injection";           // bị chặn vì prompt injection (câu hỏi) hoặc lộ system prompt (câu trả lời);
                                     // xem docs/security/prompt_injection.md
  verification?: { fail_ratio: number; failed: { text: string; reasons: string[] }[] };
  cost_usd: number; latency_ms: number; cached?: boolean;
  lang?: Locale;             // ngôn ngữ câu trả lời (trích dẫn luật vẫn giữ nguyên văn tiếng Việt)
  detected_lang?: Locale;    // ngôn ngữ người dùng đã viết câu hỏi -> gợi ý đổi giao diện nếu khác
  trace_id?: string;         // trùng X-Trace-Id của yêu cầu; dùng để tra /admin/ai và log
};

type Message = { id: string; role: "user" | "assistant"; content: string; payload: FinalEvent | null;
  feedback: -1 | 1 | null; created_at: string; lang: Locale };
```

## Xác thực

| Method | Path | Body | Trả về |
|---|---|---|---|
| GET | /auth/challenge | – | `{challenge, min_seconds}`: thử thách ký HMAC, dùng một lần, gửi kèm khi đăng ký (không lưu DB) |
| POST | /auth/register | `{email, password, name, locale?, challenge, website?, guest_token?}` | 201 `AuthResponse` + cookie. Gửi email xác minh (theo `locale`, mặc định ngôn ngữ của yêu cầu). Mật khẩu >= 8 ký tự. 400 `challenge_failed` nếu thiếu/sai/dùng lại thử thách, gửi sớm hơn `min_seconds`, hoặc trường bẫy `website` có dữ liệu. 429 khi vượt giới hạn theo IP / theo tên miền email. `guest_token`: giữ lại hội thoại dùng thử |
| POST | /auth/login | `{email, password, totp_code?, guest_token?}` | `AuthResponse` + cookie; 401 `invalid_credentials` / `totp_required` / `invalid_totp`; 429 khi sai quá nhiều |
| POST | /auth/refresh | (cookie) | `AuthResponse` + cookie mới; 401 nếu không hợp lệ. Token cũ dùng lại trong 30 giây sau khi xoay (nhiều tab refresh cùng lúc, `REFRESH_REUSE_GRACE_SECONDS`) vẫn được cấp token mới trong cùng phiên; dùng lại sau đó -> thu hồi cả phiên |
| POST | /auth/logout | – | 204, thu hồi phiên hiện tại, xóa cookie |
| POST | /auth/verify-email | `{token}` | 204. Chuyển hội thoại tạm (Redis) của tài khoản vào Postgres, giữ nguyên id |
| POST | /auth/resend-verification | – (auth) | 204 |
| POST | /auth/forgot-password | `{email}` | 202 (luôn 202, không lộ email có tồn tại hay không) |
| POST | /auth/reset-password | `{token, new_password}` | 204, thu hồi mọi phiên |
| GET | /auth/google/start | `?next=/chat` | 302 tới Google (OIDC + PKCE). 404 nếu chưa cấu hình |
| GET | /auth/google/callback | – | đặt cookie refresh rồi 302 về `${WEB_URL}/auth/callback?next=...`; frontend gọi /auth/refresh |
| POST | /auth/2fa/setup | – (auth) | `{secret, otpauth_url}` |
| POST | /auth/2fa/enable | `{code}` | 204 |
| POST | /auth/2fa/disable | `{code}` | 204 |
| GET | /.well-known/jwks.json (không có tiền tố) | – | JWKS |

## Tài khoản, phiên

| Method | Path | Trả về |
|---|---|---|
| GET | /me | `{user: User, org: Org, entitlements: Entitlements, usage: {questions_today, questions_per_day, rate_per_minute, cost_today_usd}}` |
| PATCH | /me | body `{name?, locale?: "vi" \| "en"}` -> `User`. Đổi `locale` thì access token kế tiếp (refresh) mang claim mới |
| POST | /me/change-password | `{current_password, new_password}` -> 204 (thu hồi các phiên khác) |
| GET | /me/export | file JSON chứa toàn bộ dữ liệu của người dùng |
| DELETE | /me | `{password}` -> 204 (xóa tài khoản và tổ chức cá nhân) |
| GET | /sessions | `[{id, user_agent, ip, created_at, last_used_at, current}]` |
| DELETE | /sessions/{id} | 204 |
| DELETE | /sessions | 204, đăng xuất mọi thiết bị (kể cả hiện tại) |

## Hội thoại

| Method | Path | Ghi chú |
|---|---|---|
| GET | /conversations | `[{id, title, updated_at}]` mới nhất trước |
| POST | /conversations | `{title?}` -> `{id, title, updated_at}` |
| GET | /conversations/{id} | `{id, title, messages: Message[]}` (bỏ tin nhắn đã bị thay thế) |
| PATCH | /conversations/{id} | `{title}` |
| DELETE | /conversations/{id} | 204 |
| POST | /conversations/{id}/messages | `{content, as_of_date?, edit_message_id?, regenerate?, lang?}` -> **SSE** (bên dưới). `lang` = ngôn ngữ câu trả lời (mặc định `users.locale`); lưu vào `messages.lang` và `conversations.lang` |
| POST | /messages/{id}/feedback | `{value: 1 | -1, note?}` -> 204 |
| GET | /messages/{id}/export?format=pdf\|docx | file (403 `plan_required` nếu gói không có `export`) |
| POST | /conversations/{id}/share | `{url, token}` |
| DELETE | /conversations/{id}/share | 204, tắt link chia sẻ |
| GET | /share/{token} | công khai, không cần đăng nhập: `{title, messages: Message[]}` |

**Tài khoản chưa xác minh email** (`UNVERIFIED_EPHEMERAL`): cùng các endpoint trên, nhưng hội thoại, tin nhắn và
usage chỉ lưu Redis 24 giờ (`GET /conversations/{id}` có thêm `ephemeral: true`; tối đa `EPHEMERAL_MAX_CONVERSATIONS`
hội thoại, `EPHEMERAL_MAX_MESSAGES` tin nhắn). Chia sẻ, góp ý, xuất file -> 403 `email_unverified`. Khi xác minh email
(hoặc request đầu tiên sau đó) dữ liệu được chuyển vào Postgres trong một transaction (idempotent), giữ nguyên id.

`edit_message_id`: sửa một câu hỏi cũ -> các tin nhắn từ đó trở đi bị đánh dấu thay thế, câu hỏi mới được trả lời lại.
`regenerate: true`: tạo lại câu trả lời cho câu hỏi cuối (content bỏ trống).

### Luồng SSE

`Content-Type: text/event-stream`. Mỗi sự kiện: `event: <type>\ndata: <json>\n\n`. Theo thứ tự:

1. `user_message` `{id}`
2. `understanding` `{standalone_question, intent, as_of_date, user_facts, lang, detected_lang}`
3. `sources` `{sources: Source[]}` — hiện bảng nguồn ngay, trước khi model viết xong
4. `token` `{text}` — nhiều lần, nối lại thành câu trả lời
5. `replace` `{text}` — (hiếm) câu trả lời được sinh lại bằng model lớn hơn, thay toàn bộ phần đã hiện
6. `final` `FinalEvent`
7. `error` `{error, message, trace_id}` — nếu có lỗi giữa chừng

Lỗi trước khi stream (429/403/401) trả JSON thường với status tương ứng.

## Dùng thử không cần đăng ký

Header `X-Guest-Token: <guest_token>` (token ký HMAC, sống `GUEST_TOKEN_TTL_SECONDS`, không có dòng DB). Hội thoại,
tin nhắn và lượt hỏi chỉ ở Redis (24 giờ). Khách không có góp ý, xuất file, chia sẻ, tài liệu riêng, model dự phòng.

| Method | Path | Ghi chú |
|---|---|---|
| POST | /guest/session | 201 `{guest_token, expires_at, questions_per_day, remaining}` |
| GET | /guest/usage | `{questions_per_day, used, remaining}` — tính theo cả IP và token (tạo token mới không làm mới lượt) |
| GET/POST | /guest/conversations | như `/conversations` |
| GET/PATCH | /guest/conversations/{id} | như `/conversations/{id}` |
| POST | /guest/conversations/{id}/messages | SSE như trên. 429 `quota_exceeded` (kèm `signup: true`) khi hết `GUEST_QUESTIONS_PER_DAY` câu/ngày; 503 `guest_unavailable` khi chi phí LLM hôm nay vượt trần |
| POST | /guest/claim | (auth) `{guest_token}` -> `{conversation_ids}`: gắn hội thoại dùng thử vào tài khoản (đã xác minh -> Postgres; chưa -> Redis của tài khoản). Token khách sau đó bị từ chối (401 `guest_claimed`) |

## Tài liệu riêng, theo dõi văn bản

| Method | Path | Ghi chú |
|---|---|---|
| GET | /documents | `[{doc_id, title, chunks, injection_score, created_at}]` |
| POST | /documents | multipart `file` (.txt .md .html .pdf .docx, <= 10 MB) -> `{doc_id, title, chunks, flagged_chunks, injection_score}` (chunk nghi chèn lệnh vẫn được trích dẫn nhưng được đánh dấu khi đưa vào model); 403 `plan_required` / vượt hạn mức `private_docs` |
| DELETE | /documents/{doc_id} | 204 |
| GET | /watches | `[{provision_id, citation, created_at, changed: boolean}]` |
| POST | /watches | `{provision_id}` -> 201 (403 nếu gói không có `watch_provisions`) |
| DELETE | /watches/{provision_id} | 204 |

## Gói và thanh toán

| Method | Path | Ghi chú |
|---|---|---|
| GET | /plans | công khai: `[{id, name, price_vnd, price_usd_cents, entitlements: Entitlements}]` |
| GET | /billing/subscription | `{plan_id, status, current_period_end, grace_until, provider}` |
| POST | /billing/checkout | `{plan_id}` -> `{url}` (Stripe Checkout; khi `BILLING_PROVIDER=mock` trả url nội bộ của frontend `/billing/mock?plan=pro`) |
| POST | /billing/mock/complete | `{plan_id}` -> 204; chỉ bật khi `BILLING_PROVIDER=mock` (demo trọn luồng không cần Stripe) |
| POST | /billing/portal | `{url}` |
| POST | /billing/webhook/stripe | webhook, xác minh chữ ký, idempotent theo event id |
| POST | /sales/leads | công khai (gửi kèm token nếu đã đăng nhập để gắn tổ chức): `{name, email, company, team_size, message?}` -> 201 `{id}`. Liên hệ tư vấn gói Business (không mua trực tuyến). Gửi email báo tới `SALES_EMAIL`. 429 `rate_limited` khi vượt `SALES_LEADS_PER_HOUR` (mặc định 5) yêu cầu/giờ/IP |

## Tổ chức (Business)

| Method | Path | Ghi chú |
|---|---|---|
| GET | /org/members | `[{user_id, email, name, role}]` |
| POST | /org/invites | `{email, role}` -> `{invite_url}` (403 nếu vượt `members`) |
| POST | /org/invites/accept | `{token}` -> 204 |
| PATCH | /org/members/{user_id} | `{role}` |
| DELETE | /org/members/{user_id} | 204 |
| GET | /api-keys | `[{id, name, prefix, scopes, created_at, last_used_at}]` |
| POST | /api-keys | `{name}` -> `{id, key, prefix}` (key chỉ hiện một lần) |
| DELETE | /api-keys/{id} | 204 |

API công khai cho gói Business: `POST /api/v1/ask` với `Authorization: Bearer lq_live_...`,
body `{question, as_of_date?, lang?: "vi" | "en"}` -> `FinalEvent` (JSON, không stream; `lang` mặc định theo `Accept-Language`).

## Quản trị (is_admin, bắt buộc đã bật 2FA)

| Method | Path | Trả về |
|---|---|---|
| GET | /admin/stats | `{users, orgs, paying_orgs, questions_today, cost_today_usd, cost_by_day: [{day, cost_usd, questions}]}` |
| GET | /admin/users?q= | `[{id, email, name, plan, org_id, created_at, questions_30d, cost_30d_usd}]` |
| GET | /admin/costs?days=30 | `[{org_id, org_name, plan, questions, cost_usd, revenue_usd}]` — gói nào lời/lỗ |
| GET | /admin/feedback | câu trả lời bị đánh giá không tốt `[{message_id, question, answer, note, created_at}]` |
| POST | /admin/feedback/{message_id}/to-eval | 204, đưa vào `eval_candidates` |
| GET | /admin/eval-candidates | `[{id, question, answer, note, status}]` |
| GET | /admin/leads | yêu cầu tư vấn Business, mới nhất trước: `[{id, name, email, company, team_size, message, org_id, org_name, org_plan, created_at}]` (`org_*` null nếu người gửi chưa đăng nhập) |
| POST | /admin/orgs/{org_id}/plan | `{plan_id, expires_at?}` -> `{org_id, plan_id, status, current_period_end, grace_until, provider: "manual"}`. Đặt gói thủ công (Business theo hợp đồng), áp dụng ngay; ghi `audit_log` (`admin_set_plan`, `plan_change`). `expires_at` phải ở tương lai; quá hạn -> về Free. 422 gói không tồn tại, 404 không có tổ chức |

### Chất lượng AI

Chi phí và trạng thái đọc từ `usage_events` (mọi câu hỏi). Độ trễ từng bước, kiểm chứng và fallback đọc từ
`rag_traces` — lấy mẫu 100% khi lỗi / `no_basis` / `refused` / `llm_unavailable` / `blocked` / `partially_verified` / 👎,
còn lại `RAG_TRACE_SAMPLE_RATE` (10%); tỷ lệ tính có trọng số `sample_weight`. Không lưu nguyên văn câu hỏi trong
`rag_traces` (chỉ hash + độ dài); chi tiết trace lấy nội dung từ `messages` nếu hội thoại còn.

| Method | Path | Trả về |
|---|---|---|
| GET | /admin/ai/overview?days=7&lowest=20 | `{days, questions, cost_usd, cost_by_day: [{day, model, cost_usd, questions}], status_mix: [{status, count, ratio}], stage_latency_ms: [{stage, count, p50, p95}], latency_ms: {p50, p95, ttft_p50}, traces, verification_failure_rate, fallback_rate, thumbs_down, lowest_scoring: TraceBrief[], recent_problems: TraceBrief[]}` |
| GET | /admin/ai/traces?status=&limit=50 | `TraceBrief[]` mới nhất trước: `{id, created_at, status, source, lang, model, cost_usd, latency_ms, ttft_ms, top_score, cached, fallback, provider_failover, sample_reason, feedback, trace_id}` |
| GET | /admin/ai/traces/{id} | `TraceBrief` + `{org_id, message_id, conversation_id, sample_weight, input_tokens, output_tokens, stage_ms, retrieved: [{chunk_id, score, source}], verification: {fail_ratio, failed, cited}, question_sha256, question_len, question, answer, feedback_note}`. 404 `err.traceNotFound` |

### Bản dịch giao diện

| Method | Path | Trả về |
|---|---|---|
| GET | /admin/i18n?q=&filter=all\|missing\|untranslated\|changed | `{locales, counts: {total, missing}, items: [{key, values: {vi, en}, seed: {vi, en}, source: {vi, en}, missing, changed, untranslated, placeholders, updated_at}]}` |
| PUT | /admin/i18n | `{locale, key, value, reset?}` -> item như trên. 422 `validation_error` nếu rỗng hoặc tập `{tham_số}`/`<thẻ>` khác ngôn ngữ còn lại (kèm `expected`, `got`); 404 key không có trong seed. `reset: true` khôi phục bản gốc. Ghi `audit_log` (`i18n_edit`, giá trị cũ/mới), xóa cache Redis và tăng phiên bản bản dịch |

## Bản dịch (công khai)

| Method | Path | Trả về |
|---|---|---|
| GET | /i18n/{locale} | `{locale, version, messages: {key: text}}`. `ETag: "<version>"`, `Cache-Control: public, max-age=60, stale-while-revalidate=600`; `If-None-Match` khớp -> 304. Cache Redis `i18n:bundle:{locale}`, xóa khi admin sửa. 404 nếu không hỗ trợ ngôn ngữ |

## Vận hành

`GET /healthz` (sống), `GET /readyz` (DB + Redis + corpus đã nạp; `counters`: bộ đếm trong tiến trình như
`ratelimit_redis_fallback`, `writebehind_flushed`, `writebehind_dead`, `cache_hit_local`, `cache_miss`).
`GET /metrics` (Prometheus, ngoài `/api/v1`): cần `Authorization: Bearer $METRICS_TOKEN`; không đặt token thì chỉ mở cho
địa chỉ nội bộ (không qua proxy). Ngoài quyền -> 404. Danh sách metric: `docs/operations.md` mục 6 (thêm
`api_events_total{name}` cho các bộ đếm trên).
`GET /corpus/meta` (công khai, có cache): `{documents, provisions, articles, updated_at, fields, documents_list}`
(`articles`: số Điều; `updated_at`: ISO 8601 UTC lần cuối kho văn bản công khai được dựng/nạp lại).

`POST /events` (công khai, 30 sự kiện/phút/IP): `{name: "landing_view"|"cta_click"|"guest_question"|"signup_start",
path?, locale?: "vi"|"en", props?: {key: string|number|bool} (≤ 8, key `[a-z][a-z0-9_]*`)}` -> 204. Sự kiện ẩn danh
của trang công khai: không lưu IP/user/cookie, đường dẫn bỏ query string; ghi trễ vào `web_events`.
