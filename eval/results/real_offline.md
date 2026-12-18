# Kết quả đánh giá (2026-12-18)

Corpus: 87 văn bản, 25933 chunk. Bộ câu hỏi: 111 có đáp án, 9 không có căn cứ, 0 hội thoại. Embedder: hashing, reranker: lexical.

## Tìm kiếm

| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |
|---|---|---|---|---|
| chỉ vector | 0.571 | 0.413 | 0.453 | 0 |
| chỉ BM25 | 0.827 | 0.561 | 0.773 | 0 |
| + BM25 (hybrid RRF) | 0.782 | 0.536 | 0.673 | 0 |
| + rerank | 0.805 | 0.609 | 0.733 | 0 |
| + graph | 0.832 | 0.626 | 0.733 | 0 |
| + tra đích danh | 0.832 | 0.626 | 0.733 | 0 |

Câu trượt ở cấu hình đầy đủ: r14, r23, r32, r33, r39 (một phần), r40, r43 (một phần), r44 (một phần), r51, r53, r56, r61, r65, r66, r69, r78, r103, r105, r109, r110 (một phần), r111

### Recall@10 theo lĩnh vực (cấu hình đầy đủ)

| Lĩnh vực | Số câu | Recall@10 |
|---|---|---|
| bhxh | 8 | 0.750 |
| dan_su | 5 | 1.000 |
| dat_dai | 4 | 1.000 |
| dlcn | 5 | 1.000 |
| doanh_nghiep | 5 | 0.800 |
| giao_thong | 6 | 0.667 |
| hon_nhan_gia_dinh | 5 | 0.800 |
| kd_bds | 3 | 1.000 |
| lao_dong | 25 | 0.960 |
| nha_o | 6 | 0.917 |
| ntd | 3 | 1.000 |
| quan_ly_thue | 5 | 0.600 |
| thue_gtgt | 4 | 0.500 |
| thue_tncn | 18 | 0.769 |
| thue_tndn | 3 | 1.000 |
| viec_lam | 6 | 0.500 |

## Từ chối khi thiếu căn cứ

- Từ chối đúng (nhóm không có căn cứ): 0.000
- Từ chối nhầm (nhóm có căn cứ): 0.000
- Ngưỡng hiện tại: 0.15; ngưỡng gợi ý theo dữ liệu: 0.6286 (cân bằng); 0.3147 (không từ chối nhầm, từ chối đúng 0.000)

_Thời gian chạy: 60.9s_

## Ghi chú (corpus thật, bộ câu hỏi nháp)

- Lệnh: `python -m eval.run --corpus data/corpus.real.json --golden eval/datasets/golden_real.draft.jsonl --unanswerable eval/datasets/golden_real.unanswerable.draft.jsonl --dialogues eval/datasets/none.jsonl --out eval/results/real_offline.md --today 2026-12-18`.
- Corpus mở rộng ngày 18/12/2026: 87 văn bản (88 dòng manifest; 71/2014/QH13 không có toàn văn HTML) thuộc 16 lĩnh vực. Bộ câu hỏi nháp có thêm 65 câu (r47–r111, trường `domain`, `needs_expert_review: true`) cho các lĩnh vực mới. Mọi id trong `relevant` đều có trong corpus và còn hiệu lực tại `as_of`. Đáp án lấy từ toàn văn trên vbpl.vn (`source_checked`). Cần chuyên gia pháp lý rà soát trước khi dùng để chấm điểm.
- Bảng "theo lĩnh vực" xếp câu hỏi theo trường `domain`. Câu cũ không có trường này thì lấy theo `domain` trong manifest của văn bản đầu tiên trong `relevant`.
- Embedder `hashing` và reranker `lexical` chỉ là bản giả lập offline, không phải model thật. Số liệu thật phải đo lại bằng bge-m3 / bge-reranker-v2-m3 (`--embedder st --reranker st` hoặc TEI). Tỉ lệ từ chối đúng 0.000 là do thang điểm lexical khác ngưỡng 0.15. Không dùng số này để chỉnh ngưỡng production.
- So với corpus 24 văn bản (16/12/2026), recall@10 của 46 câu cũ tăng từ 0.786 lên 0.866 dù corpus lớn gấp 3,6 lần. Lý do chính là parser sửa lỗi ngoặc kép lẫn loại (xem `docs/data_sources.md`, mục 5).
- Câu mới trượt ở cấu hình offline: r51 (trốn đóng, NĐ 274/2025), r53/r56/r111 (BHTN), r61 (đăng ký chi nhánh), r65/r109 (hộ kinh doanh), r66 (thuế suất 10%), r69 (ngưỡng GTGT tháng 2/2026), r78 (tuổi kết hôn), r103/r105 (Luật TTATGTĐB). Đa số là câu hỏi đời thường, không nhắc tên văn bản; BM25 bị các văn bản dài khác trong cùng chủ đề (NĐ 158/2025, Luật BHXH, NĐ 181/2025) lấn át.
