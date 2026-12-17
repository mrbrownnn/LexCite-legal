-- Vòng phản hồi chất lượng AI: một dòng cho mỗi câu trả lời được lấy mẫu (100% với lỗi / no_basis / bị từ chối /
-- kiểm chứng không đạt / 👎, còn lại RAG_TRACE_SAMPLE_RATE, mặc định 10%). Không lưu nguyên văn câu hỏi/câu trả lời:
-- chỉ hash + độ dài; nội dung (nếu còn) đọc từ bảng messages qua message_id. Giữ RAG_TRACE_RETENTION_DAYS (30) ngày.
CREATE TABLE IF NOT EXISTS rag_traces (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id            uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    user_id           uuid REFERENCES users(id) ON DELETE SET NULL,
    conversation_id   uuid,
    message_id        uuid,                              -- câu trả lời trong messages (NULL với API công khai)
    trace_id          text,                              -- OpenTelemetry trace id (32 hex)
    source            text NOT NULL DEFAULT 'chat',      -- chat | api
    status            text NOT NULL,
    lang              text,
    sample_reason     text NOT NULL,                     -- always:<status> | random | feedback
    sample_weight     real NOT NULL DEFAULT 1,           -- 1 / tỷ lệ lấy mẫu (ước lượng không lệch)
    model             text,
    cost_usd          numeric(12, 6) NOT NULL DEFAULT 0,
    latency_ms        integer,
    ttft_ms           integer,
    input_tokens      integer NOT NULL DEFAULT 0,
    output_tokens     integer NOT NULL DEFAULT 0,
    top_score         real,
    cached            boolean NOT NULL DEFAULT false,
    fallback          text,                              -- accepted | rejected | error | NULL
    provider_failover boolean NOT NULL DEFAULT false,
    stage_ms          jsonb NOT NULL DEFAULT '{}'::jsonb,
    retrieved         jsonb NOT NULL DEFAULT '[]'::jsonb, -- [{chunk_id, score, source}]
    verification      jsonb,                             -- {fail_ratio, failed, outcome}
    question_sha256   text,
    question_len      integer,
    feedback          smallint,                          -- 1 | -1, cập nhật khi người dùng đánh giá
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS rag_traces_created_idx ON rag_traces(created_at);
CREATE INDEX IF NOT EXISTS rag_traces_org_created_idx ON rag_traces(org_id, created_at);
CREATE INDEX IF NOT EXISTS rag_traces_message_idx ON rag_traces(message_id) WHERE message_id IS NOT NULL;

ALTER TABLE rag_traces ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag_traces FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON rag_traces;
CREATE POLICY tenant_isolation ON rag_traces USING (app_bypass() OR org_id = app_org())
    WITH CHECK (app_bypass() OR org_id = app_org());

GRANT SELECT, INSERT, UPDATE, DELETE ON rag_traces TO legal_app;
