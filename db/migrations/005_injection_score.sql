-- Điểm nghi chèn lệnh (prompt injection) cao nhất trong các chunk của tài liệu riêng, chấm lúc tải lên
-- (core/security/detector.py). Chunk nghi vấn vẫn được tìm và trích dẫn nhưng được đánh dấu khi đưa vào model.
ALTER TABLE legal_documents ADD COLUMN IF NOT EXISTS injection_score real NOT NULL DEFAULT 0;
