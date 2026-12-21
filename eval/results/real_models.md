# Kết quả đánh giá (2026-12-16)

Corpus: 24 văn bản, 4672 chunk. Bộ câu hỏi: 46 có đáp án, 9 không có căn cứ, 0 hội thoại. Embedder: st, reranker: st.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.967 | 0.800 | 0.975 | 0 |
| chỉ BM25 | 0.866 | 0.662 | 0.867 | 0 |
| + BM25 (hybrid RRF) | 0.964 | 0.791 | 0.967 | 0 |
| + rerank | 1.000 | 0.854 | 1.000 | 0 |
| + graph | 1.000 | 0.854 | 1.000 | 0 |
| + tra đích danh | 1.000 | 0.854 | 1.000 | 0 |

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.667
- Từ chối nhầm (nhóm có căn cứ): 0.000
- Ngưỡng hiện tại: 0.5; ngưỡng gợi ý theo dữ liệu: 0.6438 (cân bằng); 0.5045 (không từ chối nhầm, từ chối đúng 0.667)

## Độ trễ (máy hiện tại, không cache)

| Bước | ms |
|---|---|
| bm25_plus_vector_search_p50_ms | 4 |
| embed_query_p50_ms | 20 |
| embed_query_p95_ms | 22 |
| rerank_30_p50_ms | 328 |
| rerank_30_p95_ms | 355 |

_Thời gian chạy: 17.1s_

## Ghi chú (model thật chạy trong tiến trình)

Lệnh: `python -m eval.run --corpus data/corpus.real.json --golden eval/datasets/golden_real.draft.jsonl --unanswerable eval/datasets/golden_real.unanswerable.draft.jsonl --dialogues eval/datasets/none.jsonl --embedder st --reranker st --latency --today 2026-12-16 --out eval/results/real_models.md`.
Cần `uv pip install -p .venv/bin/python sentence-transformers torch` (nhóm `local-models`). Embedding cache ở `data/cache/emb_*.npy`, điểm rerank ở `data/cache/rerank_*.json`. Lần đầu: tải model khoảng 4,5 GB, embed 4672 chunk mất khoảng 5 phút trên MPS. Các lần sau chạy khoảng 20 giây.

### Trước khi chỉnh (bge-m3 + bge-reranker-v2-m3, cấu hình cũ: rerank 50 ứng viên, fp32)

| Cấu hình | Recall@10 | MRR |
|---|---|---|
| chỉ vector | 0.967 | 0.800 |
| chỉ BM25 | 0.801 | 0.609 |
| + BM25 (hybrid RRF) | 0.953 | 0.776 |
| + rerank / + graph / + tra đích danh | 0.978 | 0.854 |

Stale 0. Câu trượt: r40. Ở ngưỡng 0.15: từ chối đúng 0.222, từ chối nhầm 0.000. Rerank 50 ứng viên ở fp32 mất 2,6 s (p50).

### Nhật ký thử nghiệm

Cột "cuối" là cấu hình đầy đủ (+ tra đích danh). AUC là khả năng tách điểm top-1 giữa nhóm có căn cứ và nhóm không có căn cứ.

| # | Thay đổi | BM25 R@10/MRR | Hybrid R@10/MRR | Cuối R@10/MRR | AUC từ chối | Quyết định |
|---|---|---|---|---|---|---|
| E0 | baseline (reranker fp16) | 0.801/0.609 | 0.953/0.776 | 0.978/0.854 | 0.824 | fp16 cho điểm giống fp32 (lệch <1e-5), nhanh gấp 3 lần → giữ |
| E1 | mở rộng truy vấn BM25 bằng bảng cách nói đời thường (`core/retrieval/synonyms.py`) | **0.866/0.662** | **0.964/0.791** | 0.978/0.854 | 0.824 | giữ (mặc định bật) |
| E2 | gộp biến thể chính tả hàng/hằng | 0.801/0.609 | 0.953/0.776 | 0.978/0.854 | 0.824 | không tác dụng → tắt |
| E3 | lặp tiêu đề Điều ×2 trong văn bản BM25 | – | 0.942/0.810 | 0.978/0.854 | 0.824 | recall hybrid giảm → bỏ |
| E4 | trọng số RRF BM25 0.5 | – | 0.953/0.749 | 0.978/0.854 | 0.824 | MRR giảm → bỏ |
| E5 | bỏ cụm thời gian ("năm 2014", "hiện nay") khỏi câu hỏi trước khi rerank | 0.801/0.609 | 0.953/0.776 | **1.000**/0.854 | **0.845** | giữ (mặc định bật) |
| E6 | rerank trên văn bản ngắn (tên VB + tiêu đề Điều + nội dung) | – | – | 0.978/**0.873** | 0.809 (cân bằng 0.768) | phân tách từ chối kém hơn → bỏ |
| E7 | 30 ứng viên rerank thay vì 50 | – | – | 0.978/0.854 | 0.826 | chất lượng như cũ, rerank nhanh hơn khoảng 40% → giữ |
| E8 | k_each 50, 80 ứng viên | – | 0.931/0.774 | 0.978/0.854 | 0.824 | bỏ |
| E9 | E1+E5+E7 (cấu hình mới) | 0.866/0.662 | 0.964/0.791 | **1.000/0.854** | **0.848** | **mặc định mới** |
| E10 | E9 với 20 ứng viên | 0.866/0.662 | 0.964/0.791 | 1.000/0.856 | 0.857 | hơn trong phạm vi nhiễu; giữ 30 cho an toàn |
| E12 | E9 + biến thể chính tả + bỏ số 0 đầu ("01 tháng" = "1 tháng") | 0.866/0.669 | 0.964/0.791 | 1.000/0.854 | 0.848 | chỉ tốt hơn trong phạm vi nhiễu → để tắt (`variants=True`) |
| – | chỉ vector + rerank (không BM25) | – | – | 1.000/0.854 | như E9 | BM25 không thêm gì sau rerank trên bộ này; vẫn giữ hybrid cho số hiệu và con số |

Bảng đồng nghĩa là từ điển chung theo lĩnh vực, khoảng 60 mục: viết tắt (BHXH, TNCN, HĐLĐ...) và cách nói thường gặp (nghỉ việc, tăng ca, bán nhà, xổ số, bậc thuế...). Có mục được gợi ý từ các câu trượt, nhưng không mục nào chứa id hay đáp án của câu hỏi cụ thể. Bộ demo (`--gate`) cho kết quả y hệt trước khi chỉnh và vẫn qua gate.

### Phân tích câu trượt

Hashing/lexical (offline, bản cũ): r07, r14, r23, r32, r33, r34, r39, r40, r41 trượt; r24, r43 tìm được một phần. Nguyên nhân:
- Từ ngữ đời thường khác thuật ngữ trong văn bản: r07 ("công ty cho nhân viên làm thêm"), r32 ("xổ số" so với "trúng thưởng"), r33 ("bán nhà đất" so với "chuyển nhượng bất động sản"), r34 ("anh em ruột cho nhau" so với "quà tặng... anh, chị, em ruột"), r41 ("bậc thuế đầu tiên" so với bảng "Biểu thuế lũy tiến").
- Tách token BM25: r14 ("1 tháng" so với "01 tháng"), r24 ("5 ngày" so với "05 ngày"), r23 ("hằng tuần" so với "hàng tuần").
- Văn bản hướng dẫn lấn át luật: r23, r33, r43, r44. Nghị định 145/2020 và 253/2026, Thông tư 87/2026 viết cùng nội dung nên chiếm top-10 thay cho luật.
- Cụm thời gian và phiên bản văn bản: r39, r40, r41 ("Năm 2014/2024/2025"). Bộ lọc `as_of` vẫn đúng: không có chunk hết hiệu lực nào lọt vào, stale = 0.
- Chunk là bảng markdown dài: r41.

Model thật, cấu hình cũ: chỉ trượt r40 ("Năm 2014 ... giảm trừ bản thân"). Chunk luật 04/2007/QH12:D19:K1@26/2012/QH13 đứng thứ 7 sau hybrid, nhưng cross-encoder chỉ cho 0.087 vì cụm "Năm 2014" gây nhiễu, và để Thông tư 111/2013 (0.98) cùng Nghị định 65/2013 lên trên. Đây là trường hợp mơ hồ giữa luật và văn bản hướng dẫn (cả hai đều có đáp án "9 triệu"). E5 sửa được theo cách tổng quát. Ở tầng hybrid còn r33, r43 (một phần), r44 (một phần), đều do văn bản hướng dẫn lấn át luật. Reranker đã sửa các câu này.

Không sửa nhãn nào trong 46 câu có căn cứ: mọi câu trượt đều do tìm kiếm, nhãn đúng. Riêng nhóm không có căn cứ, ru01 ("doanh thu bao nhiêu thì không phải nộp thuế") là nhãn khó. Luật 109/2025 khoản 1 Điều 7 (sửa bởi 09/2026/QH16) trả lời rằng mức này "do Chính phủ quy định", còn con số cụ thể không có trong corpus. Vì vậy điểm rerank 0.99 là hợp lý và không ngưỡng nào từ chối được câu này. ru05 (hồ sơ xin giấy phép lao động) cũng vậy: corpus có các điều kiện liên quan (Điều 151 Bộ luật Lao động) nhưng không có hồ sơ, điểm 0.97.

### Ngưỡng từ chối (MIN_RERANK_SCORE)

| Ngưỡng | Từ chối đúng | Từ chối nhầm |
|---|---|---|
| 0.15 (cũ) | 0.222 | 0.000 |
| 0.30 | 0.444 | 0.000 |
| 0.45 | 0.556 | 0.000 |
| **0.50 (khuyến nghị)** | **0.667** | **0.000** |
| 0.55 | 0.667 | 0.043 |
| 0.65 | 0.778 | 0.087 |
| 0.80 | 0.778 | 0.130 |

Đề xuất 0.5, đã đặt làm mặc định của `RAGConfig` và ghi vào `eval/thresholds_real.json`. Điểm top-1 thấp nhất của câu có căn cứ là 0.524 (r45), điểm cao nhất của câu không căn cứ bị từ chối là 0.485 (ru06), nên biên an toàn hẹp. API đọc `MIN_RERANK_SCORE` từ `apps/api/settings.py`; để trống (mặc định trong `.env.example`) thì API tự chọn theo `RERANKER`: 0.5 với `tei`/`st`, 0.15 với `lexical`. Reranker lexical giả lập dùng thang khác, eval vẫn giữ 0.15 cho nó.

### Độ trễ (Apple Silicon, MPS)

- Embed câu hỏi bằng bge-m3 (fp32): khoảng 20 ms (p50), 22 ms (p95).
- BM25 + vector trong bộ nhớ (4672 chunk): khoảng 4 ms.
- Rerank 30 ứng viên bằng bge-reranker-v2-m3 fp16: 328 ms (p50), 355 ms (p95). Trước khi chỉnh (50 ứng viên, fp32): 2586 ms (p50).
- Embed toàn bộ corpus lần đầu: khoảng 5 phút. Tải model: 2 × 2,2 GB.
