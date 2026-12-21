-- Trường phụ của văn bản từ manifest (Document.extra: official_fields, amends, replaced_by, guides, notes...).
-- Cần khi production đọc kho văn bản từ Postgres (CORPUS_SOURCE=postgres): core/graph/validity.py dựa vào
-- extra["official_fields"] để không ghi đè hiệu lực lấy từ nguồn chính thức.
ALTER TABLE legal_documents ADD COLUMN IF NOT EXISTS extra jsonb NOT NULL DEFAULT '{}'::jsonb;
