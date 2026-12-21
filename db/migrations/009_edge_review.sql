-- Duyệt tay cạnh graph chưa chắc chắn (corpus.uncertain_edges): trang quản trị /admin/graph.
-- legal_edges.uncertain: cạnh regex/LLM chưa xác nhận (kho Postgres). Quyết định duyệt lưu riêng ở legal_edge_reviews
-- để còn nguyên khi nạp lại kho (cạnh bị xóa rồi thêm lại) và áp được cả khi kho đọc từ file.
ALTER TABLE legal_edges ADD COLUMN IF NOT EXISTS uncertain boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS legal_edges_uncertain_idx ON legal_edges(uncertain) WHERE uncertain;

CREATE TABLE IF NOT EXISTS legal_edge_reviews (
    src         text NOT NULL,
    dst         text NOT NULL,
    type        text NOT NULL,
    verified    boolean NOT NULL,                 -- true: dùng như cạnh chắc chắn; false: bỏ
    note        text,
    reviewed_by uuid REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (src, dst, type)
);
GRANT SELECT, INSERT, UPDATE, DELETE ON legal_edge_reviews TO legal_app;
