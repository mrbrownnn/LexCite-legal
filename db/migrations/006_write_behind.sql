-- Ghi trễ (write-behind) usage_events / audit_log qua Redis stream: mỗi sự kiện mang khóa idempotency để
-- ghi lại nhiều lần (at-least-once) vẫn chỉ ra một dòng. NULL cho các dòng ghi trực tiếp như trước.
ALTER TABLE usage_events ADD COLUMN IF NOT EXISTS idem_key text;
CREATE UNIQUE INDEX IF NOT EXISTS usage_events_idem_key_idx ON usage_events(idem_key) WHERE idem_key IS NOT NULL;

ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS idem_key text;
CREATE UNIQUE INDEX IF NOT EXISTS audit_log_idem_key_idx ON audit_log(idem_key) WHERE idem_key IS NOT NULL;
