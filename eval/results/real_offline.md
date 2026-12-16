# Kết quả đánh giá (2026-12-16)

Corpus: 24 văn bản, 4672 chunk. Bộ câu hỏi: 46 có đáp án, 9 không có căn cứ, 0 hội thoại. Embedder: hashing, reranker: lexical.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.623 | 0.477 | 0.633 | 0 |
| chỉ BM25 | 0.801 | 0.609 | 0.767 | 0 |
| + BM25 (hybrid RRF) | 0.768 | 0.561 | 0.717 | 0 |
| + rerank | 0.786 | 0.617 | 0.758 | 0 |
| + graph | 0.786 | 0.617 | 0.758 | 0 |
| + tra đích danh | 0.786 | 0.617 | 0.758 | 0 |

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.000
- Từ chối nhầm (nhóm có căn cứ): 0.000
- Ngưỡng hiện tại: 0.15; ngưỡng gợi ý theo dữ liệu: 0.57

_Thời gian chạy: 4.2s_

## Ghi chú (corpus thật, bộ câu hỏi nháp)

- Lệnh: `python -m eval.run --corpus data/corpus.real.json --golden eval/datasets/golden_real.draft.jsonl --unanswerable eval/datasets/golden_real.unanswerable.draft.jsonl --dialogues eval/datasets/none.jsonl --out eval/results/real_offline.md --today 2026-12-16`.
- Embedder `hashing` và reranker `lexical` chỉ là bản giả lập offline. Số liệu thật phải đo lại với TEI (`--embedder tei --reranker tei`). Tỉ lệ từ chối đúng 0.000 ở đây là do điểm của reranker lexical không cùng thang với ngưỡng 0.15 (ngưỡng gợi ý 0.57). Không dùng số này để chỉnh ngưỡng production.
- Mọi id trong `relevant` của 46 câu nháp đều có trong corpus và còn hiệu lực tại `as_of`. Id cấp điểm (ví dụ `45/2019/QH14:D35:K1:a`) khớp với chunk của khoản cha theo quy tắc cha/con của `eval.metrics.matches`. Vì vậy các câu có recall 0 dưới đây là lỗi tìm kiếm, không phải do sai định dạng id hay lỗi parse: r07, r14, r23, r32, r33, r34, r39, r40, r41. Ngoài ra r24 và r43 chỉ tìm được một phần.
