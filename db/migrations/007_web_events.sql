-- Sự kiện sản phẩm ẩn danh từ trang công khai (landing_view, cta_click, guest_question, signup_start).
-- Không lưu IP, user_id, cookie hay chuỗi định danh trình duyệt: chỉ tên sự kiện, đường dẫn, ngôn ngữ và vài thuộc
-- tính ngắn. Ghi qua write-behind (Redis stream) nên mang idem_key; xóa sau WEB_EVENT_RETENTION_DAYS.
CREATE TABLE IF NOT EXISTS web_events (
    id         bigserial PRIMARY KEY,
    name       text NOT NULL,
    path       text NOT NULL DEFAULT '',
    locale     text NOT NULL DEFAULT '',
    props      jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    idem_key   text
);
CREATE UNIQUE INDEX IF NOT EXISTS web_events_idem_key_idx ON web_events(idem_key) WHERE idem_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS web_events_name_created_idx ON web_events(name, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON web_events TO legal_app;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE web_events_id_seq TO legal_app;
