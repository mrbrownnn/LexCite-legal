# Kết quả đánh giá (2026-12-17)

Corpus: 4 văn bản, 23 chunk. Bộ câu hỏi: 13 có đáp án, 5 không có căn cứ, 2 hội thoại. Embedder: hashing, reranker: lexical.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 1.000 | 0.857 | 1.000 | 0 |
| chỉ BM25 | 1.000 | 1.000 | 1.000 | 0 |
| + BM25 (hybrid RRF) | 1.000 | 0.949 | 1.000 | 0 |
| + rerank | 1.000 | 0.923 | 1.000 | 0 |
| + graph | 1.000 | 0.923 | 1.000 | 0 |
| + tra đích danh | 1.000 | 0.923 | 1.000 | 0 |

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.600
- Từ chối nhầm (nhóm có căn cứ): 0.000
- Ngưỡng hiện tại: 0.15; ngưỡng gợi ý theo dữ liệu: 0.3412 (cân bằng); 0.2203 (không từ chối nhầm, từ chối đúng 0.800)

## Câu hỏi tiếng Anh (lang=en)

20 câu có đáp án, 5 không có căn cứ; hiểu câu hỏi offline (bảng thuật ngữ EN_VI), cấu hình đầy đủ.

| Ngôn ngữ | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực | Từ chối đúng | Từ chối nhầm |
|---|---|---|---|---|---|---|
| vi | 1.000 | 0.923 | 1.000 | 0 | 0.600 | 0.000 |
| en | 1.000 | 0.950 | 1.000 | 0 | 0.800 | 0.000 |

_Thời gian chạy: 0.1s_
