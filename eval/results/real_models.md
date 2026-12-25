# Kết quả đánh giá (2026-12-25)

Corpus: 111 văn bản, 32868 chunk. Bộ câu hỏi: 134 có đáp án, 23 không có căn cứ, 0 hội thoại. Embedder: st, reranker: st.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.940 | 0.810 | 0.920 | 0 |
| chỉ BM25 | 0.853 | 0.571 | 0.753 | 0 |
| + BM25 (hybrid RRF) | 0.954 | 0.780 | 0.893 | 0 |
| + rerank | 0.974 | 0.861 | 0.980 | 0 |
| + graph | 0.966 | 0.859 | 0.980 | 0 |
| + tra đích danh | 0.966 | 0.859 | 0.980 | 0 |
| + định nghĩa (DINH_NGHIA) | 0.966 | 0.859 | 0.980 | 0 |

Câu trượt ở cấu hình đầy đủ: r39 (một phần), r51, r66, r103, r106

### Recall@10 theo lĩnh vực (cấu hình đầy đủ)

| Lĩnh vực | Số câu | Recall@10 |
|---|---|---|
| bhxh | 8 | 0.875 |
| dan_su | 5 | 1.000 |
| dat_dai | 10 | 1.000 |
| dau_tu | 5 | 1.000 |
| dlcn | 5 | 1.000 |
| doanh_nghiep | 5 | 1.000 |
| giao_thong | 6 | 0.667 |
| hon_nhan_gia_dinh | 5 | 1.000 |
| kd_bds | 3 | 1.000 |
| lao_dong | 26 | 1.000 |
| nha_o | 8 | 1.000 |
| ntd | 3 | 1.000 |
| quan_ly_thue | 5 | 1.000 |
| thue_gtgt | 4 | 0.750 |
| thue_tncn | 19 | 0.974 |
| thue_tndn | 3 | 1.000 |
| thuong_mai | 7 | 1.000 |
| viec_lam | 7 | 1.000 |

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.739
- Từ chối nhầm (nhóm có căn cứ): 0.022
- Ngưỡng hiện tại: 0.5; ngưỡng gợi ý theo dữ liệu: 0.9024 (cân bằng); 0.1489 (không từ chối nhầm, từ chối đúng 0.609)

## Độ trễ (máy hiện tại, không cache)

| Bước | ms |
|---|---|
| bm25_plus_vector_search_p50_ms | 45 |
| embed_query_p50_ms | 21 |
| embed_query_p95_ms | 25 |
| rerank_30_p50_ms | 346 |
| rerank_30_p95_ms | 387 |

_Thời gian chạy: 65.6s_

## Tiếng Anh (39 câu có đáp án, 5 không có căn cứ)

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.974 | 0.824 | – | 0 |
| chỉ BM25 | 0.821 | 0.632 | – | 0 |
| + BM25 (hybrid RRF) | 0.923 | 0.791 | – | 0 |
| + rerank | 0.949 | 0.799 | – | 0 |
| + graph | 0.949 | 0.799 | – | 0 |
| + tra đích danh | 0.949 | 0.816 | – | 0 |
| + định nghĩa (DINH_NGHIA) | 0.949 | 0.816 | – | 0 |

Câu trượt ở cấu hình đầy đủ: re18, re24

## So với trước

| Bản đo | Recall@10 | MRR |
|---|---|---|
| 87 văn bản, 113 câu (21/12/2026) | 0.956 | 0.839 |
| 111 văn bản, cùng 113 câu đó | 0.965 | 0.848 |
| 111 văn bản, 134 câu, trước khi sửa graph | 0.970 | 0.861 |
| 111 văn bản, 134 câu, bản hiện tại | 0.966 | 0.859 |

- Mức giảm 0.970 → 0.966 là do r39: Điều 9 TT 111/2013 trước bị ghi nhầm là hết hiệu lực từ 2015, nay cạnh tranh với NQ 954/2020
  cho câu hỏi về năm 2024.
- Mở rộng theo graph làm Recall@10 giảm nhẹ so với chỉ rerank (0.974 → 0.966) trên bộ câu này.

---

# Lần đo trước (2026-12-21)

Corpus: 87 văn bản, 25816 chunk. Bộ câu hỏi: 113 có đáp án, 23 không có căn cứ, 0 hội thoại. Embedder: st, reranker: st.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.912 | 0.790 | 0.880 | 0 |
| chỉ BM25 | 0.830 | 0.560 | 0.773 | 0 |
| + BM25 (hybrid RRF) | 0.941 | 0.778 | 0.913 | 0 |
| + rerank | 0.965 | 0.842 | 0.960 | 0 |
| + graph | 0.956 | 0.839 | 0.960 | 0 |
| + tra đích danh | 0.956 | 0.839 | 0.960 | 0 |
| + định nghĩa (DINH_NGHIA) | 0.956 | 0.839 | 0.960 | 0 |

Câu trượt ở cấu hình đầy đủ: r51, r65, r66, r103, r109

### Recall@10 theo lĩnh vực (cấu hình đầy đủ)

| Lĩnh vực | Số câu | Recall@10 |
|---|---|---|
| bhxh | 8 | 0.875 |
| dan_su | 5 | 1.000 |
| dat_dai | 4 | 1.000 |
| dlcn | 5 | 1.000 |
| doanh_nghiep | 5 | 1.000 |
| giao_thong | 6 | 0.833 |
| hon_nhan_gia_dinh | 5 | 1.000 |
| kd_bds | 3 | 1.000 |
| lao_dong | 25 | 1.000 |
| nha_o | 6 | 1.000 |
| ntd | 3 | 1.000 |
| quan_ly_thue | 5 | 0.600 |
| thue_gtgt | 4 | 0.750 |
| thue_tncn | 19 | 1.000 |
| thue_tndn | 3 | 1.000 |
| viec_lam | 7 | 1.000 |

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.739
- Từ chối nhầm (nhóm có căn cứ): 0.018
- Ngưỡng hiện tại: 0.5; ngưỡng gợi ý theo dữ liệu: 0.9185 (cân bằng); 0.1457 (không từ chối nhầm, từ chối đúng 0.609)

## Độ trễ (máy hiện tại, không cache)

| Bước | ms |
|---|---|
| bm25_plus_vector_search_p50_ms | 30 |
| embed_query_p50_ms | 20 |
| embed_query_p95_ms | 27 |
| rerank_30_p50_ms | 326 |
| rerank_30_p95_ms | 363 |

_Thời gian chạy: 45.4s_

## Hiệu chỉnh lại trên corpus 87 văn bản (21/12/2026)

Lệnh: `python -m eval.run --corpus data/corpus.real.json --golden eval/datasets/golden_real.draft.jsonl --unanswerable eval/datasets/golden_real.unanswerable.draft.jsonl --dialogues eval/datasets/none.jsonl --embedder st --reranker st --latency --today 2026-12-21 --out eval/results/real_models.md`. Embed lại 25816 chunk lần đầu mất khoảng 34 phút trên MPS; các lần sau khoảng 45 giây.

### Nhãn bộ không có căn cứ

Corpus tăng từ 24 lên 87 văn bản nên một phần bộ "không có căn cứ" cũ đã có đáp án:

- ru01 (doanh thu không phải nộp thuế TNCN): khoản 1 Điều 7 Luật 109/2025/QH15, sửa bởi 09/2026/QH16. Chuyển sang bộ có đáp án thành r112.
- ru02 (mức hưởng trợ cấp thất nghiệp): khoản 1 Điều 39 Luật Việc làm 74/2025/QH15 (60%). Chuyển thành r113.
- Giữ lại ru04, ru05, ru09 là câu khó: corpus có nội dung gần (thời hạn giải quyết hoàn thuế chung, điều kiện cấp giấy phép lao động, thuế suất GTGT chung), nhưng không trả lời đúng điều được hỏi (thủ tục hoàn thuế TNCN, hồ sơ xin giấy phép, thuế suất 2026 sau giảm). Điểm rerank 0.73–0.98, nên ngưỡng không chặn được; việc này thuộc bước kiểm chứng câu trả lời.
- Thêm 16 câu ngoài phạm vi corpus (ru10–ru25: lệ phí trước bạ, thuế TTĐB, hình sự, hộ chiếu, nghĩa vụ quân sự, sở hữu trí tuệ, phá sản, thuế nhập khẩu, học phí, căn cước, đầu tư, tố tụng hành chính, thị thực, BHYT, phụ cấp nhà giáo, phí giấy phép xây dựng). Ba câu là phủ định khó vì corpus có văn bản cùng chủ đề: ru16 (phá sản, 0.90), ru20 (giấy chứng nhận đăng ký đầu tư, 0.98), ru25 (phí giấy phép xây dựng, 0.83).

Sau khi sửa: 113 câu có đáp án, 23 câu không có căn cứ.

### Ngưỡng từ chối (MIN_RERANK_SCORE)

| Ngưỡng | Từ chối đúng | Từ chối nhầm |
|---|---|---|
| 0.15 | 0.609 | 0.009 |
| 0.30 | 0.652 | 0.009 |
| 0.45 | 0.696 | 0.009 |
| **0.50 (giữ)** | **0.739** | **0.018** |
| 0.55 | 0.739 | 0.035 |
| 0.65 | 0.739 | 0.062 |
| 0.75 | 0.783 | 0.088 |
| 0.92 ("cân bằng" theo công thức) | 0.870 | 0.133 |

Giữ 0.5 (mặc định của `RAGConfig`; API không đặt `MIN_RERANK_SCORE` thì dùng đúng giá trị này cho `tei`/`st`). Nâng ngưỡng từ 0.5 lên 0.7 không từ chối đúng thêm câu nào, trong khi từ chối nhầm tăng gấp 2–3,5 lần. Ngưỡng "cân bằng" 0.92 do công thức gợi ý chỉ có lợi vì bộ phủ định nhỏ (23 câu), và nó từ chối nhầm 13% câu có căn cứ. Hai câu có căn cứ bị từ chối ở 0.5 là r109 (0.147, hộ kinh doanh 400 triệu: câu nhiều bước, cũng là câu trượt) và r66 (0.485, thuế suất GTGT phổ thông). Biên giữa r66 và ru06 (0.4851) vẫn rất hẹp.

So với trước khi sửa nhãn, cùng ngưỡng 0.5:

| Bộ đánh giá | Từ chối đúng | Từ chối nhầm | Độ chính xác khi từ chối |
|---|---|---|---|
| Trước (111 + 9 câu, nhãn cũ) | 0.444 | 0.018 | 0.667 (4/6) |
| Sau (113 + 23 câu) | 0.739 | 0.018 | 0.895 (17/19) |

Recall@10 / MRR cấu hình đầy đủ: 0.955 / 0.837 trước, 0.956 / 0.839 sau (thêm r112, r113, cả hai tìm đúng).

### Cạnh định nghĩa (DINH_NGHIA) lúc tìm kiếm

`RAGConfig.use_definitions` (env API `USE_DEFINITIONS`, mặc định tắt). Khi câu hỏi nhắc thuật ngữ được định nghĩa trong văn bản của một kết quả, khoản định nghĩa được thêm vào (tối đa 2 chunk, không trùng).

- Bản đầu thêm khoản định nghĩa vào danh sách ứng viên trước rerank. Có 39/113 câu được thêm, nhưng cross-encoder chấm khoản định nghĩa thấp nên không khoản nào lọt top-10. Recall và MRR không đổi.
- Bản hiện tại nối khoản định nghĩa vào sau kết quả rerank, nên không hit nào bị đẩy ra. 36/113 câu được thêm định nghĩa; ở 22 câu, định nghĩa nằm trong các nguồn đưa vào model (6 Điều đầu). Recall@10 0.956 và MRR 0.839 không đổi.
- Chưa bật mặc định: lợi ích (model thấy định nghĩa thuật ngữ) cần đo bằng `--generate --judge`.


## Lịch sử: corpus 24 văn bản, 46 câu (16/12/2026)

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
