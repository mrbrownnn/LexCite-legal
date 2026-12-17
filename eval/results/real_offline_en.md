# Kết quả đánh giá (2026-12-17)

Corpus: 24 văn bản, 4672 chunk. Bộ câu hỏi: 16 có đáp án, 5 không có căn cứ, 0 hội thoại. Embedder: hashing, reranker: lexical.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.750 | 0.594 | – | 0 |
| chỉ BM25 | 0.938 | 0.729 | – | 0 |
| + BM25 (hybrid RRF) | 0.875 | 0.648 | – | 0 |
| + rerank | 0.875 | 0.713 | – | 0 |
| + graph | 0.875 | 0.713 | – | 0 |
| + tra đích danh | 0.938 | 0.775 | – | 0 |

Câu trượt ở cấu hình đầy đủ: re12

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.000
- Từ chối nhầm (nhóm có căn cứ): 0.000
- Ngưỡng hiện tại: 0.15; ngưỡng gợi ý theo dữ liệu: 0.4758 (cân bằng); 0.2886 (không từ chối nhầm, từ chối đúng 0.000)

_Thời gian chạy: 3.2s_

## Ghi chú (corpus thật, câu hỏi tiếng Anh, bộ nháp)

- Lệnh: `python -m eval.run --corpus data/corpus.real.json --golden eval/datasets/golden_real_en.draft.jsonl --unanswerable eval/datasets/golden_real_en.unanswerable.draft.jsonl --dialogues eval/datasets/none.jsonl --out eval/results/real_offline_en.md --today 2026-12-16 --lang en`.
- 16 câu tiếng Anh (`golden_real_en.draft.jsonl`) dịch lại 15 câu của `golden_real.draft.jsonl` (trường `mirrors`) cùng id điều khoản cần tìm; 5 câu không có căn cứ dịch từ `golden_real.unanswerable.draft.jsonl`. Bản dịch do AI soạn, chưa qua chuyên gia.
- Câu hỏi tiếng Anh đi qua bước hiểu câu hỏi offline (không LLM): bảng thuật ngữ EN_VI trong `core/retrieval/synonyms.py` tạo truy vấn tiếng Việt; tra đích danh nhận "Clause 1 Article 105 of the Labour Code". Có LLM thì truy vấn tiếng Việt do model sinh.
- So sánh cùng 15 câu gốc tiếng Việt, cùng cấu hình offline (hashing + lexical, cấu hình đầy đủ): tiếng Việt recall@10 0.933, MRR 0.711 (trượt r33); tiếng Anh recall@10 0.938, MRR 0.775 (trượt re12: điều kiện hưởng lương hưu).
- Từ chối đúng 0.000 ở cả hai ngôn ngữ vì reranker lexical không cùng thang với ngưỡng 0.15 trên corpus thật (xem `real_offline.md`). Không dùng số này để chỉnh ngưỡng; cần đo lại bằng bge-reranker-v2-m3 (`--embedder st --reranker st`) trên GitHub Actions hoặc máy có model.
