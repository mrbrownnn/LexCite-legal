# Rà soát ontology của knowledge graph (2026-12-25)

Corpus thật: 111 văn bản. "Trước" là corpus dựng bằng code cũ, "sau" là corpus dựng lại bằng code của nhánh này. Cả hai được
nạp bằng loader mới và đo bằng cùng bộ kiểm tra, nên bảng chỉ cho thấy tác động của phần trích xuất và hiệu lực; tác động của
loader ghi riêng ở mục 3. Phần 7 là kết quả nguyên văn của `scripts/graph_quality.py` (chạy lại bằng `make graph-quality`, in ra màn hình).

## 1. Vi phạm / tổng số, trước và sau

| Kiểm tra | Trước | Sau |
|---|---|---|
| `article_one_document` | 0 / 6380 | 0 / 6380 |
| `provision_same_document` | 0 / 30778 | 0 / 30879 |
| `provision_has_parent` | 0 / 30778 | 0 / 30879 |
| `article_numbering_gaps` | 0 / 6314 | 0 / 6314 |
| `version_overlap` | 0 / 32216 | 0 / 32498 |
| `in_force_doc_has_valid_text` | 0 / 54 | 0 / 54 |
| `expired_doc_no_valid_text` | 0 / 8 | 0 / 8 |
| `replaced_doc_status` | 0 / 7 | 0 / 7 |
| `replace_cycles` | 0 / 55 | 0 / 49 |
| `amendment_applied` | 4 / 658 | 5 / 838 |
| `guide_direction` | 0 / 51 | 0 / 51 |
| `dangling_reference` | 145 / 13589 | 38 / 17292 |
| `implicit_parent_ref` | 52 / 2923 | 18 / 3583 |
| `self_loops` | 0 / 13804 | 0 / 17501 |
| `term_defined_once` | 6 / 516 | 6 / 556 |
| `domain_range` | 0 / 14329 | 0 / 18066 |
| `edge_unique` | 0 / 14329 | 0 / 18066 |
| `edge_contradiction` | 0 / 1570 | 0 / 2013 |
| `action_time_order` | 0 / 144 | 0 / 149 |
| `action_rank` | 0 / 101 | 0 / 106 |
| `version_interval` | 40 / 32216 | 0 / 32498 |
| `version_gap` | 0 / 630 | 0 / 823 |
| `version_has_edge` | 0 / 852 | 0 / 1030 |
| `amended_text_is_content` | 29 / 852 | 2 / 1030 |
| `repealed_not_live` | 0 / 27 | 0 / 50 |
| `no_orphans` | 0 / 75608 | 0 / 76870 |
| `amend_scope` | 0 / 735 | 0 / 893 |
| `evidence_target` | 1 / 621 | 0 / 854 |

Cạnh trong corpus: 14392 → 18174; cạnh cần xác nhận: 58 → 47. DAN_CHIEU 12281 → 15561, SUA_DOI_BO_SUNG 1070 → 1325,
BAI_BO 313 → 525, THAY_THE 54 → 49, DINH_NGHIA 525 → 565, HUONG_DAN 149 → 149.

Quan hệ cấp văn bản so với manifest không đổi về số đúng (amends 65/67, replaces 10/10, guides 42/42, repeals 5/7). Số quan hệ
bãi bỏ trích được mà manifest không khai tăng 16 → 21; manifest chỉ khai một phần quan hệ bãi bỏ nên đây không phải tỉ lệ sai.

Hai phép kiểm được sửa vì chính chúng sai, không phải để cho qua:

- `amend_scope` không chấm theo tiêu đề kiểu "Sửa đổi một số điều của luật, nghị quyết của Quốc hội": tiêu đề không nêu văn bản
  nào, từng khoản con mới nêu.
- `version_interval` cho phép phiên bản 0 ngày khi một văn bản khác sửa đúng ngày nó bắt đầu (nội dung chưa từng áp dụng).

`amendment_applied` được mở rộng sang :SubProvision nên có mẫu số lớn hơn, và bỏ cạnh chỉ sửa tên Điều.

## 2. Độ chính xác cạnh theo mẫu

Đây là đánh giá của người thực hiện khi đọc câu nguồn và đích, không phải của luật sư. Mẫu phân tầng theo loại, 76 cạnh mỗi lần.

| Loại | Mẫu 1 (seed 20261225, trước lần sửa cuối) | Mẫu 2 (seed 4242, bản cuối) |
|---|---|---|
| DAN_CHIEU | 24/24 | 24/24 |
| SUA_DOI_BO_SUNG | 18/18 | 18/18 |
| BAI_BO | 10/12 | 12/12 |
| HUONG_DAN | 8/8 | 8/8 |
| THAY_THE | 5/6 | 6/6 |
| DINH_NGHIA | 8/8 | 8/8 |
| Tổng | 73/76 | 76/76 |

Ba cạnh sai ở mẫu 1 lộ ra ba dạng lỗi, đã sửa cho mọi cạnh cùng dạng. Mẫu 2 đúng hết không có nghĩa là 100%: với 76 cạnh,
tỉ lệ sai thật vẫn có thể tới khoảng 4% (quy tắc 3/n), và cao hơn ở loại có ít mẫu. Mẫu đo precision, không đo cạnh bị sót.

## 3. Thay đổi mô hình (SCHEMA_VERSION 1 → 2)

- :SubProvision chỉ gán khi điểm/khoản có thật trong văn bản; trước đó mọi id nằm dưới một Điều đều được gán, che dẫn chiếu hỏng.
- Bỏ 53 nút :Article giả (`<Điều>@<văn bản sửa>`); đó là phiên bản, đã có ở :Version.
- `Version.head` (80 ký tự đầu) để kiểm tra bằng Cypher nội dung sửa đổi; `Article.parts` để phân biệt điểm có thật.
- Bãi bỏ cả Mục/Chương được trải thành cạnh tới từng Điều nếu luật có trong corpus.
- Không thêm nút Chương/Mục và không tách Term theo văn bản: không truy vấn nào cần; nghĩa nằm ở điều khoản nguồn của DINH_NGHIA.

## 4. Thay đổi hiệu lực

So với corpus hiện tại: 673 điều khoản đổi khoảng hiệu lực, 124 chỉ đổi câu chữ, 134 mới, 55 mất (tách/gộp lại đoạn); 444 điều
khoản có nội dung hiệu lực ngày 2026-12-25 khác trước. Đã đọc danh sách theo nhóm và diff từng từ, đối chiếu ngẫu nhiên với văn
bản gốc; chưa đối chiếu từng điều khoản một. Nhóm cần người có chuyên môn xem lại trước:

- 36/2005/QH11: 164 điều khoản đóng ngày 2028-01-01 thay vì 2027-07-01; 106 điều khoản mới được ghi bãi bỏ từ 2027-07-01.
- 102/2024/NĐ-CP (123, trong đó 116 theo NĐ 226/2025); 168/2024/NĐ-CP (81, chủ yếu theo NĐ 238/2026), trong đó 31 điều khoản của Điều 3 khoản 3 không còn bị đóng nhầm.
- 68/2026/NĐ-CP: Điều 3, 4, 9–12, 17, 18 có lại nội dung sau khi thay "500 triệu" bằng "01 tỷ".
- 59/2020/QH14 Điều 25, 26, 50 có hiệu lực trở lại; 123/2024/NĐ-CP Điều 29 bị bãi bỏ một phần.
- 31/2024/QH15 Điều 190, 248 (từ 2024-04-01); 35/2024/QH15 Điều 43, 50 (từ 2024-10-01); 48/2024/QH15 Điều 5 khoản 25 (từ 2026-01-01).

## 5. Lỗi và giới hạn còn lại

- 49/2026 → 226/2025 và 87/2026 → 92/2015 (bãi bỏ) chưa có cạnh (đã thêm, xem mục 7).
- `amendment_applied` 5: NĐ 226/2025 thay cụm từ ở 101/2024 Đ26 K1c, K2c và 102/2024 Đ96 K2b, Đ100 K3c, Đ112 K8, nhưng câu đích không có cụm từ đó.
- `dangling_reference` 38: phần lớn do luật gốc dẫn sai (58/2024 Đ12 K1 không có điểm a) hoặc nhãn khoản hỏng trong HTML nguồn (96/2026 Đ18 K2).
- Câu hiệu lực có điều kiện hoặc giới hạn theo nội dung bị bỏ qua (108/2025 Đ13, Đ26; 48/2024 Đ17; 283/2026 Đ66): không đoán ngày.
- Điểm có ngày hiệu lực riêng trong một khoản không được tách (33/2026 Đ2 K1 điểm a). Sửa tên Điều không cập nhật tiêu đề. Sửa một phần phụ lục hoặc biểu mẫu chỉ được đưa vào danh sách chờ duyệt.

## 6. Rà soát lần hai: đối chiếu thay đổi hiệu lực với nguyên văn

Các mục 1–4 là số liệu trước lần rà này. Đối chiếu từng nhóm thay đổi với câu luật gây ra nó đã tìm thêm các lỗi mà bộ kiểm tra
Cypher không phát hiện được, vì graph vẫn nhất quán dù thiếu sửa đổi:

| Lỗi | Hậu quả | Đã sửa |
|---|---|---|
| "Sửa đổi cụm từ “A” thành “B”" (không lặp "cụm từ") không được nhận | NĐ 68/2026 còn ghi ngưỡng 500 triệu, đúng là 01 tỷ theo NĐ 141/2026 | nhận dạng này; câu cụm từ không phân tích được thì đưa vào danh sách chờ duyệt |
| Bản nguồn quên đóng ngoặc kép | 69 sửa đổi của NĐ 226/2025 (giá đất) và NĐ 50/2026 (tiền sử dụng đất, tiền thuê đất) bị nuốt vào đoạn trích | câu dẫn sửa đổi mang đúng số kế tiếp kết thúc đoạn trích |
| "Thay thế Phụ lục II ban hành kèm theo Nghị định số X" không tạo cạnh | phụ lục cũ và mới cùng ghi còn hiệu lực (181/2025, 71/2024, 143/2025) | cạnh `replace_appendix`, phụ lục cũ hết hiệu lực |
| "Sửa đổi tên điều, khoản 1; bổ sung khoản 1a" bị coi là chỉ sửa tên Điều | mất Điều 32 khoản 1, 1a, 1b, 1c BLTTDS 92/2015 | chỉ câu không nêu khoản mới là sửa tên Điều |
| Sửa đoạn mở đầu của điều khoản không có bản gốc trong kho | nội dung mới bị bỏ | giữ đoạn mới kèm câu dẫn |

Corpus sau lần rà này: 18.138 cạnh trong Neo4j và 25 cạnh chờ duyệt; so với trước khi rà ontology, 1.020 điều khoản đổi khoảng
hiệu lực. Recall@10 trên corpus thật (offline) 0.853 → 0.850, MRR 0.653 → 0.654, recall câu nhiều bước 0.733 → 0.753.
Các nhóm lớn đã được đối chiếu với câu luật gốc; chưa có người có chuyên môn luật rà từng điều khoản.

## 7. Lần ba: bãi bỏ, phụ lục và ngày hiệu lực riêng

18.138 → 18.455 cạnh trong Neo4j, 25 → 21 cạnh chờ duyệt; 1.910 điều khoản đổi khoảng hiệu lực. Các sửa đổi chính:

- Luật Đất đai 31/2024 có hiệu lực từ 01/8/2024 (Luật 43/2024 Điều 1 khoản 2), không phải 01/01/2025.
- TT 111/2013 Điều 7–9 còn áp dụng đến 01/7/2026: TT 92/2015 chỉ bãi bỏ nội dung về cá nhân kinh doanh.
- Bãi bỏ theo danh sách, theo dòng, theo một phần nội dung; thay thế và sửa một phần phụ lục.
- Ngày hiệu lực riêng của từng phần. Khi luật chỉ nêu điều kiện, không đoán ngày: điều khoản mang lưu ý kèm nguyên văn câu luật.

Chưa áp dụng được: phần của NĐ 49/2026 sửa NĐ 151/2025 (chưa có trong kho); NĐ 102/2024 Điều 57 khoản 3 và Điều 112 khoản 11 (câu
sửa đổi đã bị bãi bỏ nhưng luật không nêu nội dung thay thế); sửa một phần các phụ lục chưa có trong kho.

Hai phép kiểm tra (`domain_range`, `version_has_edge`) được mở rộng để nhận phụ lục là đích hợp lệ của cạnh sửa đổi; trước khi mở rộng
chúng báo 40 và 2 trường hợp, đều là phụ lục.

## 8. Kết quả nguyên văn của scripts/graph_quality.py (bản cuối)

## Chất lượng topology knowledge graph (ngày kiểm tra 2026-12-25)

Graph: 111 văn bản, 93871 quan hệ. Quan hệ chuẩn trong manifest: 171.

### A. Quan hệ cấp văn bản so với manifest (dữ liệu chuẩn)

| Loại | Chuẩn | Trích xuất (bỏ cạnh từ manifest) | Precision | Recall | Toàn graph | Recall toàn graph |
|---|---|---|---|---|---|---|
| amends | 67 | 72 (65 đúng) | 0.90 | 0.97 | 72 (65 đúng) | 0.97 |
| replaces | 10 | 9 (9 đúng) | 1.00 | 0.90 | 10 (10 đúng) | 1.00 |
| guides | 42 | 7 (6 đúng) | 0.86 | 0.14 | 43 (42 đúng) | 1.00 |
| repeals | 7 | 32 (7 đúng) | 0.22 | 1.00 | 32 (7 đúng) | 1.00 |

Precision là cận dưới: manifest chỉ khai các quan hệ chính, có thể thiếu.

Quan hệ chuẩn mà graph bỏ sót:

- `421/2026/NĐ-CP|181/2025/NĐ-CP|amends`
- `424/2026/NĐ-CP|158/2025/NĐ-CP|amends`

Quan hệ trích xuất được nhưng manifest không khai (sai, hoặc manifest thiếu — cần người xem):

- `113/2025/QH15|27/2023/QH15|amends`
- `141/2026/NĐ-CP|320/2025/NĐ-CP|amends`
- `31/2024/QH15|61/2020/QH14|amends`
- `71/2025/QH15|47/2024/QH15|amends`
- `27/2023/QH15|61/2020/QH14|amends`
- `143/2025/QH15|95/2025/QH15|amends`
- `49/2026/NĐ-CP|226/2025/NĐ-CP|amends`
- `92/2015/TT-BTC|111/2013/TT-BTC|guides`
- `52/2026/QH16|45/2019/QH14|repeals`
- `53/2026/QH16|41/2024/QH15|repeals`
- `92/2015/TT-BTC|111/2013/TT-BTC|repeals`
- `424/2026/NĐ-CP|158/2025/NĐ-CP|repeals`
- `76/2025/QH15|59/2020/QH14|repeals`
- `296/2026/NĐ-CP|168/2025/NĐ-CP|repeals`
- `89/2026/TT-BTC|92/2015/TT-BTC|repeals`
- `149/2025/QH15|48/2024/QH15|repeals`
- `359/2025/NĐ-CP|181/2025/NĐ-CP|repeals`
- `144/2026/NĐ-CP|181/2025/NĐ-CP|repeals`
- `421/2026/NĐ-CP|181/2025/NĐ-CP|repeals`
- `84/2025/QH15|27/2023/QH15|repeals`
- `226/2025/NĐ-CP|71/2024/NĐ-CP|repeals`
- `226/2025/NĐ-CP|102/2024/NĐ-CP|repeals`
- `281/2026/NĐ-CP|123/2024/NĐ-CP|repeals`
- `27/2026/QH16|36/2005/QH11|repeals`
- `27/2026/QH16|19/2023/QH15|repeals`
- `238/2026/NĐ-CP|168/2024/NĐ-CP|repeals`
- `24/2026/QH16|143/2025/QH15|repeals`
- `24/2026/QH16|35/2024/QH15|repeals`
- `75/2025/QH15|36/2005/QH11|repeals`
- `03/2022/QH15|61/2020/QH14|repeals`
- `54/2026/NĐ-CP|96/2024/NĐ-CP|repeals`
- `54/2026/NĐ-CP|95/2024/NĐ-CP|repeals`
- `54/2026/NĐ-CP|144/2025/NĐ-CP|repeals`

### B. Ràng buộc cấu trúc

| Kiểm tra | Vi phạm | Tổng | Tỉ lệ đúng | Ví dụ |
|---|---|---|---|---|
| Mỗi Điều thuộc đúng 1 văn bản (`article_one_document`) | 0 | 6380 | 1.000 |  |
| Khoản/Điểm nằm trong Điều của chính văn bản đó (`provision_same_document`) | 0 | 30938 | 1.000 |  |
| Khoản/Điểm nào cũng gắn được vào Điều (`provision_has_parent`) | 0 | 30938 | 1.000 |  |
| Đánh số Điều liên tục 1..max trong mỗi văn bản (thiếu = có thể parse sót) (`article_numbering_gaps`) | 0 | 6314 | 1.000 |  |
| Không có 2 phiên bản của cùng điều khoản cùng hiệu lực một ngày (`version_overlap`) | 0 | 32674 | 1.000 |  |
| Văn bản 'Còn hiệu lực' có nội dung hiệu lực tại ngày kiểm tra (`in_force_doc_has_valid_text`) | 0 | 54 | 1.000 |  |
| Văn bản 'Hết hiệu lực' không còn nội dung hiệu lực tại ngày kiểm tra (`expired_doc_no_valid_text`) | 0 | 8 | 1.000 |  |
| Văn bản bị thay thế toàn bộ (bởi văn bản đã có hiệu lực) không còn ghi 'Còn hiệu lực' (`replaced_doc_status`) | 0 | 7 | 1.000 |  |
| Không có vòng thay thế/sửa đổi giữa hai văn bản (`replace_cycles`) | 0 | 65 | 1.000 |  |
| Cạnh sửa đổi tới một điều khoản (kể cả điểm nằm trong chunk của khoản) có sinh phiên bản mới từ văn bản sửa đổi; bỏ qua sửa tên Điều (không đổi nội dung khoản nào) (`amendment_applied`) | 5 | 878 | 0.994 | 226/2025/NĐ-CP -> 101/2024/NĐ-CP:D26:K1:c ; 226/2025/NĐ-CP -> 101/2024/NĐ-CP:D26:K2:c ; 226/2025/NĐ-CP -> 102/2024/NĐ-CP:D100:K3:c ; 226/2025/NĐ-CP -> 102/2024/NĐ-CP:D96:K2:b ; 226/2025/NĐ-CP -> 102/2024/NĐ-CP:D112:K8 |
| HUONG_DAN đi từ văn bản cấp dưới tới cấp trên (NĐ/TT hướng dẫn Luật/NĐ) (`guide_direction`) | 0 | 51 | 1.000 |  |
| Dẫn chiếu tới Điều/Khoản KHÔNG tồn tại trong văn bản đã nạp (lỗi trích hoặc parse sót) (`dangling_reference`) | 36 | 17665 | 0.998 | 145/2020/NĐ-CP:D115:K1 ; 145/2020/NĐ-CP:D36:K1:a ; 145/2020/NĐ-CP:D36:K3 ; 111/2013/TT-BTC:D25:K1:e ; 168/2025/NĐ-CP:D100:K1:đ ; 296/2026/NĐ-CP:D95:K5 ; 252/2026/NĐ-CP:D4:K17 ; 89/2026/TT-BTC:D4:K17 |
| Dẫn chiếu không ghi tên văn bản trong NĐ/TT hướng dẫn trỏ tới Điều có thật của chính nó (`implicit_parent_ref`) | 17 | 3583 | 0.995 | 145/2020/NĐ-CP:D8:K3:a -> 145/2020/NĐ-CP:D115:K1 ; 145/2020/NĐ-CP:D41:K1 -> 145/2020/NĐ-CP:D36:K1:a ; 145/2020/NĐ-CP:D89:K1 -> 145/2020/NĐ-CP:D36:K3 ; 111/2013/TT-BTC:D26:K4:b -> 111/2013/TT-BTC:D25:K1:e ; 168/2025/NĐ-CP:D100:K7 -> 168/2025/NĐ-CP:D100:K1:đ ; 168/2025/NĐ-CP:D100:K2 -> 168/2025/NĐ-CP: |
| Không có cạnh pháp lý tự trỏ vào chính nó (`self_loops`) | 0 | 17890 | 1.000 |  |
| Mỗi thuật ngữ chỉ được định nghĩa một lần trong cùng văn bản (`term_defined_once`) | 6 | 556 | 0.989 | đang hoạt động @ 168/2025/NĐ-CP ; tạm ngừng kinh doanh @ 168/2025/NĐ-CP ; không hoạt động tại địa chỉ đã đăng ký @ 168/2025/NĐ-CP ; bị thu hồi do cưỡng chế về quản lý thuế @ 168/2025/NĐ-CP ; đang làm thủ tục chấm dứt hoạt động @ 168/2025/NĐ-CP |
| Mỗi loại cạnh nối đúng loại nút (thay thế: văn bản → văn bản; hướng dẫn: từ văn bản; định nghĩa: điều khoản → thuật ngữ; sửa đổi: tới điều khoản, hoặc phụ lục khi chỉ sửa một phần phụ lục) (`domain_range`) | 1 | 18455 | 1.000 | SUA_DOI_BO_SUNG 20/2026/TT-BTC:D10:K7:c -> 151/2014/TT-BTC:CI |
| Không có hai cạnh cùng loại giữa cùng một cặp nút (`edge_unique`) | 0 | 18455 | 1.000 |  |
| Không vừa sửa đổi vừa bãi bỏ một điều khoản từ cùng một câu; không vừa thay thế vừa hướng dẫn cùng văn bản (`edge_contradiction`) | 0 | 2398 | 1.000 |  |
| Văn bản sửa đổi / bãi bỏ / thay thế / hướng dẫn không ban hành trước văn bản bị tác động (`action_time_order`) | 0 | 157 | 1.000 |  |
| Văn bản cấp dưới không sửa đổi / bãi bỏ / thay thế văn bản cấp trên (`action_rank`) | 0 | 114 | 1.000 |  |
| Phiên bản có khoảng hiệu lực hợp lệ (0 ngày chỉ khi một văn bản khác sửa đúng ngày phiên bản đó bắt đầu, tức nội dung chưa từng được áp dụng) (`version_interval`) | 0 | 32674 | 1.000 |  |
| Chuỗi phiên bản của một điều khoản liền nhau, trừ khi bị bãi bỏ ở giữa (`version_gap`) | 0 | 940 | 1.000 |  |
| Phiên bản sinh từ văn bản khác có cạnh sửa đổi / bãi bỏ tương ứng tới điều khoản (hoặc cha, con của nó) (`version_has_edge`) | 0 | 1128 | 1.000 |  |
| Phiên bản sửa đổi chứa câu chữ mới, không phải câu lệnh sửa đổi ("Sửa đổi cụm từ ... thành ...") (`amended_text_is_content`) | 2 | 1128 | 0.998 | 31/2024/QH15:D251:K2@43/2024/QH15 ; 102/2024/NĐ-CP:D110:K2@226/2025/NĐ-CP |
| Điều khoản bị bãi bỏ bởi văn bản đã có hiệu lực không còn phiên bản hiệu lực tại ngày kiểm tra (`repealed_not_live`) | 0 | 71 | 1.000 |  |
| Không có nút rời (ngoài GraphMeta) (`no_orphans`) | 0 | 77434 | 1.000 |  |
| Sửa đổi/bãi bỏ trỏ đúng văn bản nêu trong tiêu đề Điều sửa đổi (`amend_scope`) | 0 | 1102 | 1.000 |  |
| Dẫn chiếu trỏ đúng văn bản có số hiệu / năm nêu trong câu (`evidence_target`) | 0 | 842 | 1.000 |  |

Điểm cấu trúc trung bình: **0.999** (28 kiểm tra).

### C. Số liệu mô tả

| Nhãn | Số nút |
|---|---|
| Version | 32674 |
| Provision | 31734 |
| Article | 6380 |
| SubProvision | 5424 |
| Unresolved | 1229 |
| Term | 491 |
| External | 187 |
| Document | 111 |
| GraphMeta | 1 |

| Cạnh | Số cạnh | Chưa chắc chắn |
|---|---|---|
| THUOC_DIEU | 36362 | 0 |
| PHIEN_BAN_CUA | 32674 | 0 |
| DAN_CHIEU | 15471 | 0 |
| THUOC_VAN_BAN | 6380 | 0 |
| SUA_DOI_BO_SUNG | 1466 | 10 |
| BAI_BO | 728 | 0 |
| DINH_NGHIA | 565 | 0 |
| HUONG_DAN | 160 | 11 |
| THAY_THE | 65 | 0 |

Nút có nhiều cạnh đi vào nhất: `31/2024/QH15:D137` (29), `27/2023/QH15:D76:K7` (28), `31/2024/QH15:D79` (25), `41/2024/QH15:D2:K1:a` (24), `41/2024/QH15:D2:K1:n` (24), `283/2026/NĐ-CP:D3:K3` (22), `41/2024/QH15:D2:K1:i` (22), `41/2024/QH15:D2:K1:m` (20).
Thuật ngữ được định nghĩa ở nhiều văn bản: 62/491 (nghĩa nằm ở điều khoản nguồn của cạnh; truy vấn luôn lọc theo văn bản).
