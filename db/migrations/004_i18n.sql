-- Giao diện song ngữ (vi/en). Bản dịch lưu theo từng ngôn ngữ; nguồn gốc là db/seed/ui_messages.json,
-- được nạp lại mỗi lần chạy migrate (apps/api/migrate.py) nhưng không ghi đè dòng quản trị viên đã sửa.
-- Không phải dữ liệu tổ chức -> không RLS; vai trò legal_app được đọc/ghi.
CREATE TABLE IF NOT EXISTS locales (
    code       text PRIMARY KEY CHECK (code IN ('vi', 'en')),
    name       text NOT NULL,
    is_default boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX IF NOT EXISTS locales_one_default ON locales(is_default) WHERE is_default;
INSERT INTO locales (code, name, is_default) VALUES ('vi', 'Tiếng Việt', true), ('en', 'English', false)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS ui_messages (
    locale     text NOT NULL REFERENCES locales(code) ON DELETE CASCADE,
    key        text NOT NULL CHECK (key ~ '^[a-z][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+)+$'),
    value      text NOT NULL CHECK (value <> ''),
    seed_value text,                                   -- giá trị trong file seed (để so sánh / khôi phục)
    source     text NOT NULL DEFAULT 'seed' CHECK (source IN ('seed', 'admin')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES users(id) ON DELETE SET NULL,
    PRIMARY KEY (locale, key)
);
CREATE INDEX IF NOT EXISTS ui_messages_key_idx ON ui_messages(key);

ALTER TABLE users ADD COLUMN IF NOT EXISTS locale text NOT NULL DEFAULT 'vi' REFERENCES locales(code);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS lang text NOT NULL DEFAULT 'vi' REFERENCES locales(code);
ALTER TABLE messages ADD COLUMN IF NOT EXISTS lang text CHECK (lang IN ('vi', 'en'));

GRANT SELECT, INSERT, UPDATE, DELETE ON locales, ui_messages TO legal_app;
