-- Lược đồ ban đầu. Chạy bằng: python -m apps.api.migrate
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;

-- ============================================================ gói và quyền lợi
CREATE TABLE plans (
    id              text PRIMARY KEY,                 -- free | pro | business
    name            text NOT NULL,
    price_vnd       bigint NOT NULL DEFAULT 0,
    price_usd_cents integer NOT NULL DEFAULT 0,
    stripe_price_id text,
    sort_order      integer NOT NULL DEFAULT 0,
    public          boolean NOT NULL DEFAULT true
);

-- Quyền lợi đọc từ DB, không viết cứng trong code. value là JSON: số, bool, hoặc null (= không giới hạn).
CREATE TABLE plan_entitlements (
    plan_id text NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
    key     text NOT NULL,
    value   jsonb NOT NULL,
    PRIMARY KEY (plan_id, key)
);

-- ============================================================ người dùng, tổ chức
CREATE TABLE orgs (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name               text NOT NULL,
    personal           boolean NOT NULL DEFAULT true,
    stripe_customer_id text,
    created_at         timestamptz NOT NULL DEFAULT now(),
    deleted_at         timestamptz
);

CREATE TABLE users (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email             citext NOT NULL UNIQUE,
    name              text NOT NULL DEFAULT '',
    password_hash     text,                          -- null nếu chỉ đăng nhập Google
    google_sub        text UNIQUE,
    email_verified_at timestamptz,
    totp_secret       text,
    totp_enabled      boolean NOT NULL DEFAULT false,
    is_admin          boolean NOT NULL DEFAULT false, -- quản trị hệ thống (trang admin)
    default_org_id    uuid REFERENCES orgs(id),
    created_at        timestamptz NOT NULL DEFAULT now(),
    disabled_at       timestamptz
);

CREATE TABLE memberships (
    org_id     uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role       text NOT NULL CHECK (role IN ('owner', 'admin', 'member')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, user_id)
);

CREATE TABLE org_invites (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    email       citext NOT NULL,
    role        text NOT NULL CHECK (role IN ('admin', 'member')),
    token_hash  bytea NOT NULL UNIQUE,
    invited_by  uuid REFERENCES users(id),
    expires_at  timestamptz NOT NULL,
    accepted_at timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- ============================================================ phiên đăng nhập
CREATE TABLE sessions (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id       uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    user_agent   text NOT NULL DEFAULT '',
    ip           inet,
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_used_at timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL,
    revoked_at   timestamptz,
    revoke_reason text
);
CREATE INDEX sessions_user_idx ON sessions(user_id) WHERE revoked_at IS NULL;

-- Refresh token: chỉ lưu SHA-256. Xoay vòng mỗi lần dùng; token cũ bị dùng lại -> thu hồi cả phiên.
CREATE TABLE refresh_tokens (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id  uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    token_hash  bytea NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL,
    used_at     timestamptz
);

-- Link dùng một lần: xác minh email, đặt lại mật khẩu.
CREATE TABLE email_tokens (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose    text NOT NULL CHECK (purpose IN ('verify_email', 'reset_password')),
    token_hash bytea NOT NULL UNIQUE,
    expires_at timestamptz NOT NULL,
    used_at    timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- ============================================================ API key (gói Business)
CREATE TABLE api_keys (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id             uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    created_by         uuid REFERENCES users(id),
    name               text NOT NULL,
    prefix             text NOT NULL,             -- lq_live_ab12cd (hiển thị)
    key_hash           bytea NOT NULL UNIQUE,
    scopes             text[] NOT NULL DEFAULT ARRAY['chat'],
    rate_limit_per_min integer,
    created_at         timestamptz NOT NULL DEFAULT now(),
    last_used_at       timestamptz,
    revoked_at         timestamptz
);

-- ============================================================ thanh toán
CREATE TABLE subscriptions (
    org_id             uuid PRIMARY KEY REFERENCES orgs(id) ON DELETE CASCADE,
    plan_id            text NOT NULL REFERENCES plans(id),
    status             text NOT NULL CHECK (status IN ('trialing', 'active', 'past_due', 'canceled')),
    provider           text NOT NULL DEFAULT 'none',
    provider_sub_id    text,
    current_period_end timestamptz,
    grace_until        timestamptz,
    updated_at         timestamptz NOT NULL DEFAULT now()
);

-- Idempotent theo event_id.
CREATE TABLE payment_events (
    event_id     text PRIMARY KEY,
    provider     text NOT NULL,
    type         text NOT NULL,
    payload      jsonb NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now()
);

-- ============================================================ hội thoại và sử dụng (multi-tenant + RLS)
CREATE TABLE conversations (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id     uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      text NOT NULL DEFAULT 'Cuộc trò chuyện mới',
    state      jsonb,
    share_token text UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversations_user_idx ON conversations(org_id, user_id, updated_at DESC);

CREATE TABLE messages (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    org_id          uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    role            text NOT NULL CHECK (role IN ('user', 'assistant')),
    content         text NOT NULL,
    payload         jsonb,                          -- nguồn, gợi ý, kiểm chứng, chi phí
    feedback        smallint CHECK (feedback IN (-1, 1)),
    feedback_note   text,
    superseded      boolean NOT NULL DEFAULT false, -- bị thay bởi lần sửa câu hỏi / tạo lại
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX messages_conv_idx ON messages(conversation_id, created_at);

CREATE TABLE usage_events (
    id              bigserial PRIMARY KEY,
    org_id          uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    user_id         uuid REFERENCES users(id) ON DELETE SET NULL,
    api_key_id      uuid REFERENCES api_keys(id) ON DELETE SET NULL,
    conversation_id uuid,
    kind            text NOT NULL,                   -- question
    status          text NOT NULL DEFAULT 'ok',
    model           text,
    input_tokens    integer NOT NULL DEFAULT 0,
    output_tokens   integer NOT NULL DEFAULT 0,
    cost_usd        numeric(12, 6) NOT NULL DEFAULT 0,
    latency_ms      integer,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_events_org_day_idx ON usage_events(org_id, created_at);

CREATE TABLE eval_candidates (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id uuid REFERENCES messages(id) ON DELETE SET NULL,
    org_id     uuid,
    question   text NOT NULL,
    answer     text NOT NULL,
    note       text,
    status     text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'added', 'dismissed')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
    id         bigserial PRIMARY KEY,
    org_id     uuid,
    user_id    uuid,
    action     text NOT NULL,
    detail     jsonb NOT NULL DEFAULT '{}',
    ip         inet,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_org_idx ON audit_log(org_id, created_at DESC);

-- ============================================================ dữ liệu pháp luật
-- org_id NULL = kho văn bản công khai; có org_id = tài liệu riêng của tổ chức.
CREATE TABLE legal_documents (
    doc_id         text NOT NULL,
    org_id         uuid REFERENCES orgs(id) ON DELETE CASCADE,
    title          text NOT NULL,
    doc_type       text NOT NULL,
    issuer         text NOT NULL DEFAULT '',
    issued_date    date,
    effective_date date,
    expiry_date    date,
    status         text NOT NULL,
    legal_field    text NOT NULL DEFAULT '',
    source_url     text NOT NULL DEFAULT '',
    ocr            boolean NOT NULL DEFAULT false,
    aliases        text[] NOT NULL DEFAULT '{}',
    raw_text       text,
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX legal_documents_uq ON legal_documents(doc_id, COALESCE(org_id, '00000000-0000-0000-0000-000000000000'::uuid));

CREATE TABLE legal_chunks (
    chunk_id      text NOT NULL,
    org_id        uuid REFERENCES orgs(id) ON DELETE CASCADE,
    provision_id  text NOT NULL,
    doc_id        text NOT NULL,
    dieu_id       text NOT NULL,
    text          text NOT NULL,
    breadcrumb    text NOT NULL,
    citation      text NOT NULL,
    valid_from    date,
    valid_to      date,
    amended_by    text[] NOT NULL DEFAULT '{}',
    source_doc_id text,
    kind          text NOT NULL DEFAULT 'provision',
    legal_field   text NOT NULL DEFAULT '',
    rank          integer NOT NULL DEFAULT 9,
    ocr           boolean NOT NULL DEFAULT false,
    tokens        text NOT NULL DEFAULT '',          -- văn bản đã tách từ cho full-text search
    tsv           tsvector GENERATED ALWAYS AS (to_tsvector('simple', tokens)) STORED,
    embedding     vector(1024)
);
CREATE UNIQUE INDEX legal_chunks_uq ON legal_chunks(chunk_id, COALESCE(org_id, '00000000-0000-0000-0000-000000000000'::uuid));
CREATE INDEX legal_chunks_tsv_idx ON legal_chunks USING gin(tsv);
CREATE INDEX legal_chunks_emb_idx ON legal_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX legal_chunks_prov_idx ON legal_chunks(provision_id);

CREATE TABLE legal_articles (
    dieu_id text NOT NULL,
    org_id  uuid REFERENCES orgs(id) ON DELETE CASCADE,
    text    text NOT NULL
);
CREATE UNIQUE INDEX legal_articles_uq ON legal_articles(dieu_id, COALESCE(org_id, '00000000-0000-0000-0000-000000000000'::uuid));

-- Graph: nút là id văn bản / điều khoản / khái niệm; cạnh lưu trong bảng này. Lúc truy vấn, API nạp cạnh vào RAM
-- (core/graph/expand.py); method: regex | llm | manifest | replace_phrase.
CREATE TABLE legal_edges (
    src        text NOT NULL,
    dst        text NOT NULL,
    type       text NOT NULL,
    evidence   text NOT NULL DEFAULT '',
    confidence real NOT NULL DEFAULT 1,
    method     text NOT NULL DEFAULT 'regex',
    verified   boolean,                              -- kết quả duyệt tay (/admin/graph, 009_edge_review.sql)
    PRIMARY KEY (src, dst, type)
);
CREATE INDEX legal_edges_dst_idx ON legal_edges(dst, type);

-- Theo dõi văn bản: báo người dùng khi điều khoản họ đã hỏi bị sửa đổi.
CREATE TABLE provision_watches (
    user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id       uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    provision_id text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    notified_at  timestamptz,
    PRIMARY KEY (user_id, provision_id)
);

-- ============================================================ Row-Level Security (lớp chặn thứ hai)
-- Ứng dụng đặt app.org_id trong mỗi transaction; app.bypass_rls = 'on' chỉ dùng cho job hệ thống và trang admin.
CREATE OR REPLACE FUNCTION app_org() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.org_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION app_bypass() RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT COALESCE(current_setting('app.bypass_rls', true), '') = 'on' $$;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['conversations', 'messages', 'usage_events', 'api_keys', 'provision_watches'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (app_bypass() OR org_id = app_org()) '
                       'WITH CHECK (app_bypass() OR org_id = app_org())', t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['legal_documents', 'legal_chunks', 'legal_articles'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (app_bypass() OR org_id IS NULL OR org_id = app_org()) '
                       'WITH CHECK (app_bypass() OR org_id = app_org())', t);
    END LOOP;
END $$;

-- ============================================================ dữ liệu gói mặc định (ví dụ, chỉnh theo chi phí đo được)
INSERT INTO plans (id, name, price_vnd, price_usd_cents, sort_order) VALUES
    ('free', 'Free', 0, 0, 0),
    ('pro', 'Pro', 149000, 600, 1),
    ('business', 'Business', 0, 0, 2);

INSERT INTO plan_entitlements (plan_id, key, value) VALUES
    ('free', 'questions_per_day', '10'),     ('pro', 'questions_per_day', '200'),    ('business', 'questions_per_day', 'null'),
    ('free', 'rate_per_minute', '3'),        ('pro', 'rate_per_minute', '20'),       ('business', 'rate_per_minute', '60'),
    ('free', 'history_days', '7'),           ('pro', 'history_days', '365'),         ('business', 'history_days', 'null'),
    ('free', 'fallback_model', 'false'),     ('pro', 'fallback_model', 'true'),      ('business', 'fallback_model', 'true'),
    ('free', 'private_docs', '0'),           ('pro', 'private_docs', '20'),          ('business', 'private_docs', '1000'),
    ('free', 'export', 'false'),             ('pro', 'export', 'true'),              ('business', 'export', 'true'),
    ('free', 'members', '1'),                ('pro', 'members', '1'),                ('business', 'members', 'null'),
    ('free', 'api_keys', 'false'),           ('pro', 'api_keys', 'false'),           ('business', 'api_keys', 'true'),
    ('free', 'watch_provisions', 'false'),   ('pro', 'watch_provisions', 'true'),    ('business', 'watch_provisions', 'true');
