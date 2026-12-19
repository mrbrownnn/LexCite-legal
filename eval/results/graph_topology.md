# Chất lượng topology knowledge graph (ngày kiểm tra 2026-12-19)

Graph: 87 văn bản, 71135 quan hệ. Quan hệ chuẩn trong manifest: 126.

## A. Quan hệ cấp văn bản so với manifest (dữ liệu chuẩn)

| Loại | Chuẩn | Trích xuất (bỏ cạnh từ manifest) | Precision | Recall | Toàn graph | Recall toàn graph |
|---|---|---|---|---|---|---|
| amends | 33 | 28 (27 đúng) | 0.96 | 0.82 | 28 (27 đúng) | 0.82 |
| replaces | 9 | 8 (8 đúng) | 1.00 | 0.89 | 9 (9 đúng) | 1.00 |
| guides | 36 | 5 (4 đúng) | 0.80 | 0.11 | 37 (36 đúng) | 1.00 |
| repeals | 2 | 11 (0 đúng) | 0.00 | 0.00 | 11 (0 đúng) | 0.00 |

Precision là cận dưới: manifest chỉ khai các quan hệ chính, có thể thiếu.

Quan hệ chuẩn mà graph bỏ sót:

- `31/2024/QH15|04/2007/QH12|amends`
- `421/2026/NĐ-CP|181/2025/NĐ-CP|amends`
- `424/2026/NĐ-CP|158/2025/NĐ-CP|amends`
- `43/2024/QH15|27/2023/QH15|amends`
- `43/2024/QH15|29/2023/QH15|amends`
- `48/2024/QH15|04/2007/QH12|amends`
- `158/2025/NĐ-CP|135/2020/NĐ-CP|repeals`
- `87/2026/TT-BTC|92/2015/TT-BTC|repeals`

Quan hệ trích xuất được nhưng manifest không khai (sai, hoặc manifest thiếu — cần người xem):

- `113/2025/QH15|27/2023/QH15|amends`
- `92/2015/TT-BTC|111/2013/TT-BTC|guides`
- `52/2026/QH16|45/2019/QH14|repeals`
- `53/2026/QH16|41/2024/QH15|repeals`
- `92/2015/TT-BTC|111/2013/TT-BTC|repeals`
- `76/2025/QH15|59/2020/QH14|repeals`
- `296/2026/NĐ-CP|168/2025/NĐ-CP|repeals`
- `149/2025/QH15|48/2024/QH15|repeals`
- `359/2025/NĐ-CP|181/2025/NĐ-CP|repeals`
- `226/2025/NĐ-CP|88/2024/NĐ-CP|repeals`
- `281/2026/NĐ-CP|123/2024/NĐ-CP|repeals`
- `27/2026/QH16|19/2023/QH15|repeals`
- `238/2026/NĐ-CP|168/2024/NĐ-CP|repeals`

## B. Ràng buộc cấu trúc

| Kiểm tra | Vi phạm | Tổng | Tỉ lệ đúng | Ví dụ |
|---|---|---|---|---|
| Mỗi Điều thuộc đúng 1 văn bản (`article_one_document`) | 25 | 5012 | 0.995 | 156/2013/TT-BTC:D53 ; 58/2014/QH13:D55 ; 37/2019/NĐ-CP:D22 ; 77/2015/QH13:D129 ; 16/2017/QH14:D20 |
| Khoản/Điểm nằm trong Điều của chính văn bản đó (`provision_same_document`) | 0 | 24730 | 1.000 |  |
| Khoản/Điểm nào cũng gắn được vào Điều (`provision_has_parent`) | 143 | 24876 | 0.994 | 156/2013/TT-BTC:D16:K1:b ; 156/2013/TT-BTC:D16:K2 ; 156/2013/TT-BTC:D16:K3:c ; 156/2013/TT-BTC:D16:K3:d ; 156/2013/TT-BTC:D16:K5 |
| Đánh số Điều liên tục 1..max trong mỗi văn bản (thiếu = có thể parse sót) (`article_numbering_gaps`) | 0 | 4911 | 1.000 |  |
| Không có 2 phiên bản của cùng điều khoản cùng hiệu lực một ngày (`version_overlap`) | 0 | 25933 | 1.000 |  |
| Văn bản 'Còn hiệu lực' có nội dung hiệu lực tại ngày kiểm tra (`in_force_doc_has_valid_text`) | 0 | 45 | 1.000 |  |
| Văn bản 'Hết hiệu lực' không còn nội dung hiệu lực tại ngày kiểm tra (`expired_doc_no_valid_text`) | 0 | 7 | 1.000 |  |
| Văn bản bị thay thế toàn bộ (bởi văn bản đã có hiệu lực) không còn ghi 'Còn hiệu lực' (`replaced_doc_status`) | 0 | 6 | 1.000 |  |
| Không có vòng thay thế/sửa đổi giữa hai văn bản (`replace_cycles`) | 0 | 47 | 1.000 |  |
| Cạnh sửa đổi tới một điều khoản có sinh phiên bản mới từ văn bản sửa đổi (`amendment_applied`) | 5 | 539 | 0.991 | 52/2026/QH16 -> 45/2019/QH14:D26 ; 52/2026/QH16 -> 45/2019/QH14:D29:K1 ; 441/2026/NĐ-CP -> 320/2025/NĐ-CP:D9:K1:b ; 238/2026/NĐ-CP -> 168/2024/NĐ-CP:D3:K3:q ; 238/2026/NĐ-CP -> 168/2024/NĐ-CP:D3:K3:r |
| HUONG_DAN đi từ văn bản cấp dưới tới cấp trên (NĐ/TT hướng dẫn Luật/NĐ) (`guide_direction`) | 0 | 44 | 1.000 |  |
| Dẫn chiếu tới Điều/Khoản KHÔNG tồn tại trong văn bản đã nạp (lỗi trích hoặc parse sót) (`dangling_reference`) | 93 | 10959 | 0.992 | 145/2020/NĐ-CP:D118:K5 ; 145/2020/NĐ-CP:D135:K6 ; 145/2020/NĐ-CP:D161:K2 ; 145/2020/NĐ-CP:D184:K2 ; 145/2020/NĐ-CP:D176:K2 ; 145/2020/NĐ-CP:D176:K3 ; 135/2020/NĐ-CP:D54 ; 135/2020/NĐ-CP:D55 |
| Dẫn chiếu không ghi tên văn bản trong NĐ/TT hướng dẫn trỏ tới Điều có thật của chính nó (`implicit_parent_ref`) | 88 | 2397 | 0.963 | 145/2020/NĐ-CP:D1:K7 -> 145/2020/NĐ-CP:D118:K5 ; 145/2020/NĐ-CP:D1:K8 -> 145/2020/NĐ-CP:D135:K6 ; 145/2020/NĐ-CP:D1:K9 -> 145/2020/NĐ-CP:D161:K2 ; 145/2020/NĐ-CP:D1:K10 -> 145/2020/NĐ-CP:D184:K2 ; 145 |
| Không có cạnh pháp lý tự trỏ vào chính nó (`self_loops`) | 0 | 11141 | 1.000 |  |
| Mỗi thuật ngữ chỉ được định nghĩa một lần trong cùng văn bản (`term_defined_once`) | 6 | 294 | 0.980 | đang hoạt động @ 168/2025/NĐ-CP ; tạm ngừng kinh doanh @ 168/2025/NĐ-CP ; không hoạt động tại địa chỉ đã đăng ký @ 168/2025/NĐ-CP ; bị thu hồi do cưỡng chế về quản lý thuế @ 168/2025/NĐ-CP ; đang làm  |
| Sửa đổi/bãi bỏ trỏ đúng văn bản nêu trong tiêu đề Điều sửa đổi (`amend_scope`) | 138 | 534 | 0.742 | 52/2026/QH16:D2 -> 45/2019/QH14 (tiêu đề: Điều 2. Sửa đổi, bổ sung một số điều của Luật Lưu trữ…) ; 52/2026/QH16:D3 -> 45/2019/QH14 (tiêu đề: Điều 3. Sửa đổi, bổ sung một số điều của Luật Bình đẳng giới…) ; 52/2026/QH16:D4 -> 45/2019/QH14 (tiêu đề: Điều 4. Sửa đổi, bổ sung một số điều của Luật Hoạt  |

Điểm cấu trúc trung bình: **0.978** (16 kiểm tra).
