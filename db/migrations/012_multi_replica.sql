-- Nhiều replica API dùng chung trạng thái qua Postgres thay vì bộ nhớ từng tiến trình.

-- 1. Tài liệu riêng của tổ chức: chunk + embedding lưu trong legal_chunks / legal_articles (org_id, FORCE RLS từ
--    001_init) lúc tải lên, mọi replica tìm bằng truy vấn lọc theo tổ chức thay vì embed lại vào RAM.
CREATE INDEX IF NOT EXISTS legal_chunks_org_doc_idx ON legal_chunks(org_id, doc_id) WHERE org_id IS NOT NULL;

-- 2. Duyệt tài liệu nghi chèn lệnh: tài liệu có chunk vượt ngưỡng (core.security THRESHOLD_FLAG = 0.4) chờ quản trị
--    tổ chức duyệt ('pending'); chỉ tài liệu 'approved' được dùng để tìm kiếm.
ALTER TABLE legal_documents ADD COLUMN IF NOT EXISTS review_status text NOT NULL DEFAULT 'approved'
    CHECK (review_status IN ('approved', 'pending', 'rejected'));
ALTER TABLE legal_documents ADD COLUMN IF NOT EXISTS reviewed_by uuid REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE legal_documents ADD COLUMN IF NOT EXISTS reviewed_at timestamptz;
UPDATE legal_documents SET review_status = 'pending' WHERE org_id IS NOT NULL AND injection_score >= 0.4;

-- 3. Theo dõi điều khoản: dấu vân tay trạng thái phiên bản lúc tạo; chỉ báo khi trạng thái khác dấu này.
ALTER TABLE provision_watches ADD COLUMN IF NOT EXISTS baseline text;

-- 4. Semantic cache dùng chung (core/cache.py PgSemanticCache). scope = 'public' hoặc 'org:<org_id>:<phiên bản
--    tài liệu riêng>'; corpus_version = phiên bản kho công khai lúc ghi (đổi kho -> mục cũ không còn khớp).
CREATE TABLE IF NOT EXISTS semantic_cache (
    id             bigserial PRIMARY KEY,
    scope          text NOT NULL,
    org_id         uuid REFERENCES orgs(id) ON DELETE CASCADE,
    cache_key      text NOT NULL,          -- mốc thời gian (as_of) + ngôn ngữ trả lời
    corpus_version text NOT NULL,
    embedding      vector(1024) NOT NULL,
    doc_ids        text[] NOT NULL DEFAULT '{}',
    payload        jsonb NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS semantic_cache_lookup_idx ON semantic_cache(scope, cache_key, corpus_version, created_at);
CREATE INDEX IF NOT EXISTS semantic_cache_docs_idx ON semantic_cache USING gin(doc_ids);
CREATE INDEX IF NOT EXISTS semantic_cache_created_idx ON semantic_cache(created_at);
ALTER TABLE semantic_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE semantic_cache FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON semantic_cache;
CREATE POLICY tenant_isolation ON semantic_cache USING (app_bypass() OR org_id IS NULL OR org_id = app_org())
    WITH CHECK (app_bypass() OR org_id IS NULL OR org_id = app_org());
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'legal_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON semantic_cache TO legal_app;
        GRANT USAGE, SELECT ON SEQUENCE semantic_cache_id_seq TO legal_app;
    END IF;
END $$;
