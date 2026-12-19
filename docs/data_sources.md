# Nguồn dữ liệu thật

Ngày kiểm tra: **16/12/2026** cho 25 văn bản lao động và thuế TNCN (mục 1–8), **18/12/2026** cho 63 văn bản
thêm ở mục 9. Trạng thái hiệu lực trong tài liệu này và trong `data/manifest.real.jsonl` tính tại các ngày đó.
Mọi số hiệu, ngày tháng và quan hệ sửa đổi/thay thế dưới đây đều lấy từ toàn văn văn bản (điều khoản hiệu lực
của chính văn bản hoặc của văn bản sửa đổi/thay thế) và thuộc tính trên vbpl.vn, congbao.chinhphu.vn,
vanban.chinhphu.vn. Mỗi dòng manifest có trường `verified_from` liệt kê các trang đã đọc.

> **Cảnh báo:** đây là metadata pháp lý, sai một trường là lỗi nặng nhất của sản phẩm. Trước khi đưa vào
> production cần một người có chuyên môn pháp lý rà lại, nhất là các mục có `"unverified": true` (xem mục 3).

## 1. Thay đổi lớn 2025–2026 cần biết

- **Luật Thuế TNCN mới số 109/2025/QH15** (thông qua 10/12/2025, hiệu lực 01/7/2026) **thay thế Luật 04/2007/QH12**.
  Theo khoản 2, 3 Điều 29, các quy định về thu nhập từ kinh doanh và từ tiền lương, tiền công của cá nhân cư trú
  áp dụng (và luật cũ hết hiệu lực) **từ kỳ tính thuế năm 2026**. Biểu thuế lũy tiến từ 7 bậc thành 5 bậc
  (5%–35%, bậc 1 đến 10 triệu/tháng). Giảm trừ gia cảnh là 15,5 triệu/tháng cho bản thân và 6,2 triệu/tháng cho mỗi người phụ thuộc.
- Luật 109/2025 đã bị **Luật 09/2026/QH16** sửa khoản 1 Điều 7 (ngưỡng doanh thu không phải nộp thuế do Chính phủ quy định). Luật 09/2026 có hiệu lực từ ngày thông qua 24/4/2026, nhưng Điều 1–3 áp dụng từ 01/01/2026.
- Văn bản hướng dẫn mới: **NĐ 253/2026/NĐ-CP** thay NĐ 65/2013, **TT 87/2026/TT-BTC** thay TT 111/2013 (cả hai có hiệu lực 01/7/2026). Thu nhập không ký HĐLĐ hoặc ký dưới 3 tháng phải khấu trừ 10% khi trả từ **05 triệu/lần** (trước đây 2 triệu). Người phụ thuộc có thu nhập bình quân không quá **03 triệu/tháng** (trước đây 1 triệu).
- **NQ 110/2025/UBTVQH15** (giảm trừ gia cảnh 15,5/6,2 triệu, hiệu lực 01/01/2026) thay **NQ 954/2020/UBTVQH14** (11/4,4 triệu).
- **NQ 43/2026/QH16**: giảm 30% thuế TNCN phải nộp của kỳ tính thuế 2026, 2027 đối với thu nhập kinh doanh của cá nhân cư trú có doanh thu năm không quá 10 tỷ đồng.
- **Bộ luật Lao động** đã bị sửa nhiều lần:
  - **Luật Dân số 113/2025/QH15**, hiệu lực 01/7/2026: nghỉ thai sản khi sinh con thứ hai là **07 tháng**. Luật này cũng sửa điểm c khoản 2 Điều 53 Luật BHXH: chồng được nghỉ 10 ngày làm việc khi vợ sinh con thứ hai.
  - Luật 71/2025/QH15 sửa Điều 154 và Luật 124/2025/QH15 sửa Điều 59, 61; cả hai có hiệu lực 01/01/2026.
  - **Luật 52/2026/QH16** (thông qua 21/11/2026, **hiệu lực 01/3/2027**, chưa có hiệu lực tại thời điểm kiểm tra) sửa các quy định về cho thuê lại lao động, Hội đồng tiền lương, nghỉ lễ (thêm ngày 27/7 và 24/11), đình công và thanh tra.
- **NĐ 283/2026/NĐ-CP** (hiệu lực 10/9/2026) thay **NĐ 12/2022/NĐ-CP** về xử phạt trong lĩnh vực lao động, BHXH. Số điều bị đánh lại; ví dụ Điều 9 cũ tương ứng Điều 15 mới.
- Lương tối thiểu vùng: **NĐ 293/2025/NĐ-CP** (vùng I 5.310.000 đ, hiệu lực 01/01/2026) sẽ bị **NĐ 399/2026/NĐ-CP** thay từ 01/01/2027 (vùng I 5.700.000 đ).
- **Luật BHXH 41/2024/QH15** đã được sửa bởi các luật 73/2025, 84/2025, 113/2025, 142/2025. **Luật 53/2026/QH16** sửa tiếp, hiệu lực 01/3/2027.
- **NĐ 135/2020/NĐ-CP** (tuổi nghỉ hưu) hết hiệu lực một phần từ 01/7/2025 do NĐ 158/2025/NĐ-CP. Bảng lộ trình tại Điều 4 vẫn còn hiệu lực.

## 2. Danh mục văn bản lao động và thuế TNCN (25 văn bản đầu; danh mục mở rộng ở mục 9)

### 2.1. Lao động (`lao_dong`)

| Số hiệu | Tên | Ban hành | Hiệu lực | Trạng thái 16/12/2026 | Quan hệ |
|---|---|---|---|---|---|
| 45/2019/QH14 | Bộ luật Lao động | 20/11/2019 | 01/01/2021 | Hết hiệu lực một phần | Bị sửa bởi 71/2025/QH15, 124/2025/QH15, 113/2025/QH15 (đã có hiệu lực) và 52/2026/QH16 (từ 01/3/2027) |
| 113/2025/QH15 | Luật Dân số | 10/12/2025 | 01/7/2026 | Còn hiệu lực | Điều 29 sửa K1 Đ139 BLLĐ và điểm c K2 Đ53 Luật BHXH |
| 52/2026/QH16 | Luật sửa đổi BLLĐ, Luật Lưu trữ, Luật Bình đẳng giới, Luật Hoạt động chữ thập đỏ, Luật Việc làm | 21/11/2026 | 01/3/2027 | Chưa có hiệu lực | Sửa BLLĐ |
| 145/2020/NĐ-CP | NĐ hướng dẫn BLLĐ về điều kiện lao động và quan hệ lao động | 14/12/2020 | 01/02/2021 | Hết hiệu lực một phần | Hướng dẫn BLLĐ; bị sửa bởi 35/2022, 10/2024, 129/2025 (theo ghi chú của vbpl) |
| 135/2020/NĐ-CP | NĐ quy định về tuổi nghỉ hưu | 18/11/2020 | 01/01/2021 | Hết hiệu lực một phần | Hướng dẫn Đ169 BLLĐ; bị bãi bỏ một phần bởi 158/2025/NĐ-CP |
| 12/2022/NĐ-CP | NĐ xử phạt VPHC lĩnh vực lao động, BHXH, NLĐ VN đi làm việc ở nước ngoài | 17/01/2022 | 17/01/2022 | Hết hiệu lực (từ 10/9/2026) | Bị thay thế bởi 283/2026/NĐ-CP |
| 283/2026/NĐ-CP | NĐ xử phạt VPHC lĩnh vực lao động, BHXH, NLĐ VN đi làm việc ở nước ngoài | 15/07/2026 | 10/9/2026 | Còn hiệu lực | Thay thế 12/2022 |
| 293/2025/NĐ-CP | NĐ mức lương tối thiểu | 10/11/2025 | 01/01/2026 | Còn hiệu lực (hết hiệu lực 01/01/2027) | Thay NĐ 74/2024; sẽ bị thay bởi 399/2026 |
| 399/2026/NĐ-CP | NĐ mức lương tối thiểu | 02/11/2026 | 01/01/2027 | Chưa có hiệu lực | Thay 293/2025 |
| 41/2024/QH15 | Luật Bảo hiểm xã hội | 29/6/2024 | 01/7/2025 | Hết hiệu lực một phần | Bị sửa bởi 84/2025, 73/2025, 142/2025, 113/2025 và 53/2026 (từ 01/3/2027) |
| 53/2026/QH16 | Luật sửa đổi Luật BHXH | 21/11/2026 | 01/3/2027 | Chưa có hiệu lực | Sửa 41/2024 |
| 158/2025/NĐ-CP | NĐ hướng dẫn Luật BHXH về BHXH bắt buộc | 25/6/2025 | 01/7/2025 | Còn hiệu lực | Hướng dẫn 41/2024; bãi bỏ một phần 135/2020 |

### 2.2. Thuế thu nhập cá nhân (`thue_tncn`)

| Số hiệu | Tên | Ban hành | Hiệu lực | Trạng thái 16/12/2026 | Quan hệ |
|---|---|---|---|---|---|
| 04/2007/QH12 | Luật Thuế TNCN | 21/11/2007 | 01/01/2009 | Hết hiệu lực (01/7/2026; phần kinh doanh, tiền lương, tiền công từ kỳ tính thuế 2026) | Bị thay thế bởi 109/2025; trước đó bị sửa bởi 26/2012, 71/2014, 31/2024, 48/2024, 56/2024, 71/2025, 93/2025 |
| 26/2012/QH13 | Luật sửa đổi Luật Thuế TNCN | 22/11/2012 | 01/7/2013 | Hết hiệu lực (**unverified**) | Sửa 04/2007 (giảm trừ 9 triệu/3,6 triệu) |
| 71/2014/QH13 | Luật sửa đổi các luật về thuế | 26/11/2014 | 01/01/2015 | Hết hiệu lực một phần (**unverified**) | Sửa 04/2007 và các luật thuế khác |
| 65/2013/NĐ-CP | NĐ hướng dẫn Luật Thuế TNCN | 27/6/2013 | 01/7/2013 | Hết hiệu lực (01/7/2026) | Bị thay thế bởi 253/2026 |
| 111/2013/TT-BTC | TT hướng dẫn Luật Thuế TNCN và NĐ 65/2013 | 15/8/2013 | 01/10/2013 | Hết hiệu lực (01/7/2026) | Bị thay thế bởi 87/2026 |
| 92/2015/TT-BTC | TT hướng dẫn thuế GTGT, thuế TNCN đối với cá nhân kinh doanh và nội dung sửa đổi theo Luật 71/2014 | 15/6/2015 | 30/7/2015 | Hết hiệu lực (01/7/2026) | Chương I, II bị bãi bỏ bởi TT 40/2021; Chương III bị bãi bỏ bởi TT 87/2026 |
| 954/2020/UBTVQH14 | NQ điều chỉnh mức giảm trừ gia cảnh | 02/6/2020 | 01/7/2020 | Hết hiệu lực (01/01/2026) | Bị thay thế bởi 110/2025 |
| 110/2025/UBTVQH15 | NQ điều chỉnh mức giảm trừ gia cảnh | 17/10/2025 | 01/01/2026 | Còn hiệu lực (theo vbpl) | Thay 954/2020; điều chỉnh Đ19 Luật 04/2007 |
| 109/2025/QH15 | Luật Thuế TNCN | 10/12/2025 | 01/7/2026 | Hết hiệu lực một phần | Thay 04/2007; K1 Đ7 bị sửa bởi 09/2026 |
| 09/2026/QH16 | Luật sửa đổi Luật Thuế TNCN, Luật Thuế GTGT, Luật Thuế TNDN, Luật Thuế TTĐB | 24/4/2026 | 24/4/2026 (Điều 1–3 từ 01/01/2026) | Còn hiệu lực | Sửa 109/2025 |
| 253/2026/NĐ-CP | NĐ quy định chi tiết Luật Thuế TNCN | 30/6/2026 | 01/7/2026 | Còn hiệu lực | Hướng dẫn 109/2025; thay 65/2013 |
| 87/2026/TT-BTC | TT quy định chi tiết Luật Thuế TNCN và NĐ 253/2026 | 30/6/2026 | 01/7/2026 | Còn hiệu lực | Thay 111/2013; bãi bỏ một phần 92/2015, 119/2014, 151/2014, 25/2018, 79/2022 |
| 43/2026/QH16 | NQ giảm thuế TNCN, thuế TNDN | 24/8/2026 | 24/8/2026 | Còn hiệu lực | Hướng dẫn bởi NĐ 398/2026/NĐ-CP (chưa nạp) |

Văn bản liên quan **chưa nạp** (có thể bổ sung sau): Luật 71/2025/QH15 và 124/2025/QH15 (chỉ sửa vài điều BLLĐ, phần còn lại ngoài phạm vi), NĐ 398/2026/NĐ-CP (hướng dẫn NQ 43/2026), NĐ 68/2026/NĐ-CP (thuế đối với hộ, cá nhân kinh doanh; NĐ 253 dẫn chiếu tới), TT 40/2021/TT-BTC, Luật Việc làm 74/2025/QH15, NĐ 74/2024/NĐ-CP.

Văn bản hợp nhất (chỉ dùng để kiểm tra chéo, **không** nạp làm nguồn chính):
- 112/VBHN-VPQH: Luật Thuế TNCN 109/2025/QH15 hợp nhất. https://vbpl.vn/van-ban/chi-tiet/van-ban-hop-nhat-so-112-vbhn-vpqh-luat-thue-thu-nhap-ca-nhan-so-109-2025-qh15--c8a8f120-64b1-11f1-8e19-af8449ba8d1f
- 19/VBHN-VPQH (2026): Luật BHXH 41/2024/QH15 hợp nhất. https://vbpl.vn/van-ban/chi-tiet/van-ban-hop-nhat-so-19-vbhn-vpqh-2026-hop-nhat-luat-bao-hiem-xa-hoi-so-41-2024-qh15--ff9cd9e0-97aa-11f1-a50f-4bcbcb89bfc0

## 3. Mục chưa xác minh (`"unverified": true`) và điểm cần người rà soát

1. **26/2012/QH13**: thuộc tính trên vbpl.vn ghi "Hết hiệu lực một phần" và không có ngày hết hiệu lực. Manifest ghi "Hết hiệu lực" từ 01/7/2026, vì khoản 3 Điều 29 Luật 109/2025 tuyên bố Luật 04/2007/QH12 "đã được sửa đổi, bổ sung theo Luật số 26/2012/QH13…" hết hiệu lực, và toàn bộ nội dung của 26/2012 là sửa luật đó. Cần người xác nhận cách hiểu này.
2. **71/2014/QH13**: không tìm thấy trang hiện hành trên vbpl.vn và không có thuộc tính tình trạng hiệu lực chính thức. Trang thuộc tính trên congbao để trống trường này và ghi luật này bãi bỏ một phần Luật Hải quan 54/2014/QH13. Phần sửa Luật Thuế TNCN chắc chắn đã hết hiệu lực; các phần còn lại chưa kiểm tra. Ngoài ra không có HTML toàn văn chính thức (chỉ có PDF), nên dòng này không có `fetch_url`.
3. **04/2007/QH12**: trang cũ trên vbpl.vn (ItemID 12898) không còn sau khi vbpl.vn đổi giao diện; URL mới đoán được trả 404. Vì vậy nguồn là vanban.chinhphu.vn, nơi có toàn văn HTML. Trang này ghi "Ngày ban hành 05-12-2007" (ngày công bố), còn manifest dùng ngày Quốc hội thông qua 21/11/2007, đúng quy ước số hiệu luật. Hai văn bản ghi lệch số của một luật sửa đổi: Luật 109/2025 (theo bản trên vbpl) ghi "Luật số 56/2025/QH15", còn NQ 110/2025 ghi "56/2024/QH15". Sitemap vbpl.vn chỉ có Luật 56/2024/QH15, nên manifest ghi 56/2024/QH15. Chưa đọc nội dung các luật sửa đổi 31/2024, 48/2024, 56/2024, 71/2025, 93/2025.
4. **145/2020/NĐ-CP**: danh sách `amended_by` (35/2022, 10/2024, 129/2025) lấy từ "Ghi chú áp dụng" trên vbpl.vn và chưa đọc từng văn bản. Câu hỏi golden dựa trên Điều 8, 55, 60, 66 của NĐ này cần đối chiếu với văn bản hợp nhất để chắc các điều đó chưa bị sửa.
5. **110/2025/UBTVQH15**: vbpl.vn ghi "Còn hiệu lực". Tuy nhiên nghị quyết này điều chỉnh Điều 19 của Luật 04/2007, mà luật này đã hết hiệu lực, và mức giảm trừ nay đã nằm trong khoản 1 Điều 10 Luật 109/2025. Chưa thấy văn bản nào tuyên bố nghị quyết hết hiệu lực.
6. **111/2013/TT-BTC**: danh sách `amended_by` chưa đầy đủ. Câu hỏi r46 (ngưỡng 2 triệu tại điểm i khoản 1 Điều 25) đã được kiểm tra: TT 92/2015 không sửa điểm này, nhưng chưa kiểm tra TT 25/2018 và 79/2022.
7. Lưu ý chung: trạng thái "Hết hiệu lực một phần" của vbpl.vn bao gồm cả trường hợp văn bản bị sửa đổi, bổ sung một phần (mã HHL1P3). Manifest theo quy ước này. Trường `partialEffTo` của vbpl có thể chỉ một ngày trong tương lai, ví dụ BLLĐ có partialEffTo = 01/3/2027. Không dùng trường này làm trạng thái tại ngày hiện tại.

## 4. Điều khoản sử dụng của nguồn và quy tắc crawl

| Trang | Kết quả kiểm tra (16/12/2026) | Dùng làm |
|---|---|---|
| **vbpl.vn** (CSDL quốc gia về pháp luật, Bộ Tư pháp) | `robots.txt`: `User-Agent: *`, `Allow: /`, `Disallow: /api/`, `Disallow: /Pages/`, có sitemap (`/sitemap.xml` → `/sitemap/1.xml`, `/sitemap/2.xml` cho văn bản trung ương). Không tìm thấy trang "điều khoản sử dụng" riêng. Trang `/gioi-thieu` mô tả CSDL là nguồn "chính thống", "dễ khai thác thông tin và tải về sử dụng". Thẻ meta `robots` của trang văn bản là `index, follow`. | `source_url`, `fetch_url` chính |
| **congbao.chinhphu.vn** (Công báo) | `robots.txt`: `Allow: /`. Chân trang ghi: *"Ghi rõ nguồn 'congbao.chinhphu.vn' khi phát hành lại thông tin từ các nguồn này."* Trang văn bản chỉ có thuộc tính và file PDF/DOCX, không có toàn văn HTML. | Kiểm tra chéo ngày ban hành, hiệu lực, số Công báo |
| **vanban.chinhphu.vn / chinhphu.vn** | `robots.txt`: `Allow: /`. Chân trang ghi: *"Ghi rõ nguồn 'Cục Thông tin và Truyền thông Chính phủ' hoặc 'www.chinhphu.vn' khi phát hành lại thông tin từ các nguồn này."* Văn bản cũ (như 04/2007/QH12) có toàn văn HTML; văn bản khác chỉ có PDF. | `fetch_url` cho 04/2007/QH12 |
| quochoi.vn | `robots.txt` bị chặn bởi trang JavaScript đặt cookie (chống bot), nên không đọc được. | Không crawl |
| thuvienphapluat.vn và các trang tổng hợp thương mại | Không dùng làm `fetch_url`. Chỉ được dùng để kiểm tra chéo bằng tay. | Không crawl |

Văn bản quy phạm pháp luật không là đối tượng bảo hộ quyền tác giả (Điều 15 Luật SHTT). Dù vậy, cần ghi nguồn
theo yêu cầu của Công báo và Cổng TTĐT Chính phủ, và cần tôn trọng hạ tầng của các trang.

**Quy tắc crawl khuyến nghị** (`core/ingest/crawl.py` đã làm phần lớn):
- Chỉ tải URL trong `fetch_url`. Không gọi `/api/` hay `/Pages/` của vbpl.vn, vì robots.txt cấm. Không dò ID hàng loạt; nếu cần tìm URL, dùng sitemap.
- Giãn cách ≥ 3 giây giữa hai request tới cùng một host, mỗi lần một request. Chạy ngoài giờ hành chính nếu tải nhiều.
- User-Agent chung `legal-rag-ingest/0.1`, không chứa thông tin cá nhân. Dùng `If-None-Match` / `If-Modified-Since` để không tải lại trang không đổi.
- Trang vbpl.vn nặng khoảng 150–250 KB và đôi khi phản hồi chậm (trang chủ từng timeout 30 giây), nên đặt timeout ≥ 60 giây.
- Lưu bản HTML gốc vào `data/raw/` kèm thời điểm tải, để truy lại nguồn khi metadata bị nghi sai.

## 5. Các điểm khó cho parser trên trang chính thức

1. **vbpl.vn là ứng dụng Next.js.** Phần HTML hiển thị chỉ có dòng "Đang tải dữ liệu...". Toàn văn và metadata nằm trong các khối `<script>self.__next_f.push([1,"..."])</script>` (RSC payload):
   - Ghép các chuỗi `push([1, "..."])` theo thứ tự rồi giải mã JSON string.
   - Metadata nằm ở đối tượng `"initialDoc":{...}`, gồm `docNum`, `docAbs`, `issueDate`, `effFrom`, `effTo`, `partialEffTo`, `effStatus.name`, `agencyName` và `applicationNote` (ghi chú áp dụng, có ở 135/2020 và 145/2020).
   - Toàn văn là một khối HTML được tham chiếu qua `"documentContent":{"content":"$26"}` (dòng `26:T<len>,<html>`). Các đoạn dùng `<p class="prov-clause">` hoặc `<p>`, bảng dùng `<table>`.

   `core/ingest/html_to_text.py` nếu chỉ bỏ thẻ HTML sẽ nhận được văn bản rỗng. Cần một bước trích riêng cho vbpl.vn trước khi parse.

   **Đã xử lý** trong `core/ingest/vbpl.py`, được `html_to_text` tự gọi khi HTML có `self.__next_f`. Lưu ý: dòng `<id>:T<len>,` có độ dài tính theo **byte UTF-8** và **không** kết thúc bằng xuống dòng, nên dòng kế tiếp nối liền ngay sau. Vì vậy phải đọc luồng tuần tự, không thể chỉ tìm `\n<id>:T` (TT 111/2013 và TT 92/2015 từng bị trích rỗng vì lỗi này). Trang vanban.chinhphu.vn (Luật 04/2007) có toàn văn trong `#block_detail` nằm giữa các bảng dàn trang. `html_to_text` chỉ lấy khung đó và không gộp bảng dàn trang thành một dòng markdown.
2. **Bảng biểu thuế và lương tối thiểu.** Biểu thuế lũy tiến (Đ9 Luật 109/2025, Đ22 Luật 04/2007), bảng lộ trình tuổi nghỉ hưu (Đ4, Đ5 NĐ 135/2020) và bảng lương tối thiểu vùng (Đ3 NĐ 293/2025, 399/2026) đều là `<table>`. Khi bỏ thẻ, mỗi ô thành một dòng (`Đến 120 | Đến 10 | 5`). Nên giữ bảng thành một khối của khoản cha, chuyển sang markdown hoặc TSV, và không để các con số trong bảng bị đọc nhầm thành "1." hay "2." của khoản. Ví dụ cột "Bậc thuế 1, 2, 3..." rất dễ bị parse thành khoản 1, 2, 3.
3. **Đoạn không đánh số trong khoản.** Ví dụ K1 Đ139 BLLĐ: câu "Trường hợp lao động nữ sinh đôi trở lên…" là đoạn thứ hai, không có số. Ví dụ khác: K2 Đ169 BLLĐ, K1 Đ13 Luật 109/2025. Đoạn này phải gắn vào khoản đứng trước, không được tách thành nút mới.
4. **Điểm nằm ngay dưới Điều, không có khoản.** Điều 1 NQ 110/2025/UBTVQH15 có `a)`, `b)` đặt trực tiếp dưới Điều. ID dạng `<số hiệu>:D1:K?:a` không áp dụng được, nên cần quy ước kiểu `D1:a`. Trong khi đó Điều 1 NQ 954/2020 lại dùng khoản `1.`, `2.`.
5. **Tiết nhiều cấp trong Thông tư** (`d.1.3)`, `đ.1.2)`, `b.4)`) ở TT 111/2013 và TT 92/2015. Regex điểm chỉ nhận một ký tự `[a-zđ]\)` sẽ bỏ sót những tiết này. Thông tư còn có các "Ví dụ 10:"… chen giữa các tiết.
6. **Văn bản sửa đổi trích dẫn nội dung mới trong ngoặc kép.** Ví dụ Luật 26/2012 Đ1 K4, Luật 52/2026 Đ1, Luật 113/2025 Đ29, Luật 09/2026 Đ1. Phần trong ngoặc kép có "1.", "a)", thậm chí "Điều 54. …" (Luật 52/2026 thay cả Điều 54). Parser không được tạo Điều 54 hay Điều 211 mới trong cây của văn bản sửa đổi. Toàn bộ phần trích dẫn thuộc về khoản sửa đổi (ví dụ `52/2026/QH16:D1:K3`). Graph nên tạo cạnh `amends` từ khoản đó tới `45/2019/QH14:D54`.
7. **Lỗi đánh máy trong văn bản gốc.** Luật 113/2025 ghi "Bộ luật Lao động số **49**/2019/QH14" và "Luật Bảo hiểm xã hội số 41/2024/**QH14**". Luật 109/2025 (theo bản trên vbpl) ghi "Luật số 56/**2025**/QH15", trong khi NQ 110/2025 ghi "56/2024/QH15". Bộ trích cạnh tham chiếu theo regex số hiệu sẽ tạo cạnh tới văn bản không tồn tại. Nên đối chiếu với tên luật đi kèm và với danh mục số hiệu đã biết, rồi đưa vào `uncertain_edges`.
8. **Hiệu lực tách theo từng phần.** Một văn bản có thể có nhiều ngày hiệu lực:
   - Luật 109/2025: hiệu lực 01/7/2026, nhưng phần tiền lương và kinh doanh áp dụng từ kỳ tính thuế 2026.
   - Luật 09/2026: hiệu lực từ ngày thông qua 24/4/2026, nhưng Điều 1–3 áp dụng từ 01/01/2026, tức hồi tố.
   - Luật 113/2025: điểm c, d K1 Đ14 có hiệu lực từ 01/01/2027.
   - NĐ 283/2026: K2, K3 Đ66 có hiệu lực phụ thuộc văn bản khác.
   - NĐ 253/2026: tiền ăn giữa ca áp dụng từ 01/7/2026.

   `RE_EFFECTIVE` trong `metadata.py` chỉ bắt ngày đầu tiên tìm được. Phải lấy `effective_date` từ manifest, và lưu các ngoại lệ ở mức điều/khoản.
9. **Phụ lục chứa biểu mẫu có "Điều 1, Điều 2…".** Ví dụ mẫu quyết định trong phụ lục NĐ 145/2020, mẫu HĐLĐ giám đốc, phụ lục NĐ 158/2025. Khi gặp tiêu đề "Phụ lục"/"Mẫu số", parser phải chuyển sang `NodeLevel.PHU_LUC`. Nếu không, phụ lục sẽ tạo trùng `D1`, `D2` và ghi đè các điều thật.
10. **Trích yếu nằm sau tên loại văn bản**, có khi viết hoa toàn bộ ("LUẬT\nSỬA ĐỔI, BỔ SUNG…"), có khi không ("LUẬT\nsửa đổi, bổ sung…"). Tên dài có thể ngắt thành nhiều dòng. Header là bảng hai cột ("QUỐC HỘI | CỘNG HÒA…") nên dòng "Số:" có thể bị tách khỏi số hiệu (ví dụ "Luật số: 52/2026/QH16" nằm trong ô riêng). Tiêu đề từ manifest phải được ưu tiên.
11. **Ký tự đặc biệt.** vbpl dùng `&nbsp;`, `–` (en dash) trong "Độc lập – Tự do – Hạnh phúc", và cả `luỹ`/`lũy` trong cùng văn bản (Đ9 Luật 109/2025: "Biểu thuế luỹ tiến", Đ8 lại viết "lũy tiến"). Cần chuẩn hóa Unicode NFC và thống nhất cách đặt dấu (`oà`/`òa`, `uỹ`/`ũy`) trước khi index.
12. **Tên file trong `path`** giữ ký tự `Đ` (ví dụ `raw/145_2020_NĐ-CP.html`) đúng như quy ước "số hiệu thay `/` bằng `_`". `crawl.slugify` thì đổi `Đ` thành `D`. Vì manifest có `path`, crawler sẽ dùng `path`; chỉ cần lưu ý khi đối chiếu file.

## 6. Văn bản hợp nhất (VBHN): nạp bản gốc + văn bản sửa đổi, VBHN chỉ để đối chiếu

- Graph của hệ thống mô hình hóa quan hệ **sửa đổi/thay thế ở mức điều, khoản**, kèm ngày hiệu lực. Điều này cho phép trả lời theo thời điểm (`as_of`), ví dụ "năm 2024 giảm trừ bao nhiêu" và "hiện nay giảm trừ bao nhiêu", đồng thời trích dẫn đúng văn bản đã tạo ra quy định đang áp dụng. Vì vậy **nguồn chính là văn bản gốc và các văn bản sửa đổi** (manifest này).
- VBHN không phải văn bản quy phạm mới: nó không có số hiệu "/QH", và chỉ phản ánh một thời điểm hợp nhất. Ví dụ VBHN 19/VBHN-VPQH ngày 12/02/2026 đã gộp sẵn Luật 113/2025 (hiệu lực 01/7/2026) vào thời điểm đó. Hệ quả là VBHN có thể chứa quy định chưa có hiệu lực tại một ngày hỏi cụ thể. VBHN cũng dùng chú thích cuối trang ("[1]…") để ghi nguồn sửa đổi, một định dạng parser hiện chưa hỗ trợ.
- **Cách dùng VBHN:** dùng làm phép thử tự động. Sau khi graph áp dụng các cạnh `amends` lên bản gốc tại ngày hợp nhất, văn bản thu được phải khớp với VBHN, ví dụ khoản 1 Điều 139 BLLĐ hay điểm c khoản 2 Điều 53 Luật BHXH. Nếu lệch, cần kiểm tra cạnh sửa đổi hoặc parser. Không đưa VBHN vào index truy hồi, vì như vậy mỗi quy định sẽ có hai bản và trích dẫn sẽ trỏ sai số hiệu.

## 7. Bộ câu hỏi đánh giá nháp: `eval/datasets/golden_real.draft.jsonl`

**Đây là bản NHÁP, cần người có chuyên môn rà soát trước khi dùng để chấm điểm.**

- Gồm 46 câu: 26 câu `single` và 20 câu `multi_hop`. Mỗi `answer_keywords` được chép từ toàn văn đã đọc trên trang trong `source_checked`.
- `relevant` dùng định dạng `<số hiệu>:D<điều>:K<khoản>:<điểm>`. Câu nào hỏi về quy định đã bị sửa thì `relevant` trỏ tới điều khoản của văn bản gốc, còn `must_source` là văn bản sửa đổi phải được trích dẫn, giống `eval/datasets/golden.jsonl`.
- `as_of` được đặt cho mọi câu có đáp án phụ thuộc thời điểm. Ví dụ các cặp trước/sau thay đổi: r19 và r18 (thai sản con thứ hai), r40 (2014), r39 (2024) và r29 (2026) (giảm trừ gia cảnh), r41 và r42 (bậc 1 biểu thuế), r46 và r45 (ngưỡng khấu trừ 10%), r25 và r16 (phạt giữ giấy tờ theo NĐ 12/2022 và NĐ 283/2026), r13 và r26 (lương tối thiểu 2026 và 2027).
- Cần lưu ý các câu dựa trên NĐ 145/2020 (r21–r24) và câu r46 (xem mục 3, điểm 4 và 6). Câu r28 hỏi "có ngày 24/11 chưa": đáp án đúng tại 16/12/2026 là chưa, vì Luật 52/2026 có hiệu lực từ 01/3/2027.

### Câu hỏi nằm ngoài phạm vi corpus (hệ thống phải từ chối hoặc nói không đủ căn cứ)

Các câu này thuộc lĩnh vực lao động/thuế nhưng **không** trả lời được từ 25 văn bản trên. Chúng không được đưa vào JSONL.

1. Hiện nay cá nhân kinh doanh có doanh thu bao nhiêu thì không phải nộp thuế TNCN? Sau khi Luật 09/2026 sửa K1 Đ7, mức này do Chính phủ quy định tại NĐ 68/2026/NĐ-CP, văn bản chưa được nạp.
2. Mức hưởng trợ cấp thất nghiệp hằng tháng là bao nhiêu phần trăm lương? (Luật Việc làm 74/2025/QH15, chưa nạp.)
3. Đăng ký người phụ thuộc trên ứng dụng eTax Mobile làm thế nào? (Thủ tục quản lý thuế, ngoài corpus.)
4. Thủ tục và thời hạn hoàn thuế TNCN là bao lâu? (Luật Quản lý thuế, ngoài corpus.)
5. Người nước ngoài làm việc tại Việt Nam cần hồ sơ gì để xin giấy phép lao động? (NĐ về lao động nước ngoài, chưa nạp; BLLĐ chỉ quy định khung.)
6. Mức lương cơ sở của cán bộ, công chức hiện nay là bao nhiêu? (Văn bản về tiền lương khu vực công, ngoài corpus.)
7. Khám chữa bệnh trái tuyến được bảo hiểm y tế chi trả bao nhiêu phần trăm? (Luật BHYT, ngoài corpus.)
8. Người lao động thuộc nhóm 4 phải huấn luyện an toàn vệ sinh lao động bao nhiêu giờ? (Văn bản về an toàn, vệ sinh lao động, chưa nạp.)
9. Thuế suất GTGT đối với dịch vụ ăn uống năm 2026 là bao nhiêu? (Luật Thuế GTGT, ngoài corpus; Luật 09/2026 chỉ sửa một điểm của luật này.)

## 8. Kết quả crawl và nạp thật (16/12/2026)

- Crawl: `python -m core.ingest.crawl --manifest data/manifest.real.jsonl --delay 3`. Crawler đọc robots.txt của vbpl.vn (`Allow: /`, chỉ cấm `/api/`, `/Pages/`) và vanban.chinhphu.vn (`Allow: /`), dùng User-Agent chung. Kết quả: tải được 24/24 dòng có `fetch_url`, không lỗi. Dòng 71/2014/QH13 không có `fetch_url` (chỉ có PDF) nên bị `cli` bỏ qua với cảnh báo.
- Nạp: `python -m core.ingest.cli --manifest data/manifest.real.jsonl --out data/corpus.real.json`. Kết quả: 24 văn bản, 4672 chunk, 2372 cạnh, 14 cạnh cần xác nhận.
- Số Điều đã parse: BLLĐ 45/2019 có 220 Điều, Luật BHXH 41/2024 có 141, NĐ 145/2020 có 115, NĐ 12/2022 có 64, NĐ 283/2026 có 68, NĐ 158/2025 có 45, Luật 04/2007 có 35, NĐ 65/2013 có 34, TT 111/2013 có 30, Luật 109/2025 có 29, TT 92/2015 có 25, NĐ 253/2026 có 71. Không văn bản nào bị thiếu số Điều.
- Metadata manifest đã được đối chiếu với `initialDoc` trên từng trang vbpl.vn (`docNum`, `issueDate`, `effFrom`, `effTo`, `effStatus`) và khớp, trừ các điểm ghi ở mục Discrepancies.
- Cạnh `amends`/`amended_by`/`partially_repealed_by` trong manifest **không** thành cạnh graph, vì sửa đổi một phần chỉ áp dụng được ở cấp điều khoản. `replaced_by`/`replaces`/`guides` thành cạnh doc-level với `method="manifest"`. `status`/`expiry_date` trong manifest là metadata chính thức: `apply_validity` không ghi đè chúng. Cạnh regex "thay thế cả văn bản" nào trái với metadata chính thức thì bị chuyển sang `uncertain_edges` (ví dụ TT 87/2026 → NĐ 65/2013).

### Discrepancies

Không trang chính thức nào mâu thuẫn rõ với manifest, nên manifest **không bị sửa**. Có các khác biệt nhỏ sau:

- **NQ 954/2020/UBTVQH14.** vbpl.vn không có `effTo`. Manifest ghi `expiry_date` 2026-01-01, lấy từ khoản 2 Điều 2 NQ 110/2025. Hai nguồn không mâu thuẫn.
- **Luật 26/2012/QH13.** vbpl.vn ghi "Hết hiệu lực một phần" và không có `effTo`. Manifest ghi "Hết hiệu lực" với ngày 2026-07-01, đã đánh dấu `unverified` (xem mục 3).
- **Cách gọi trạng thái.** vbpl.vn ghi "Hết hiệu lực toàn bộ" (12/2022, 65/2013, 111/2013, 92/2015, 954/2020), tương ứng với `ValidityStatus` "Hết hiệu lực". Đây chỉ là khác tên gọi.
- **Lỗi trong văn bản gốc trên vbpl.vn.** Luật 41/2024 ghi "Điêu 38." (sai dấu, tiêu đề bị lặp vào câu đầu); parser đã nhận dạng này. Luật 113/2025 ghi "Bộ luật Lao động số 49/2019/QH14" và "Luật Bảo hiểm xã hội số 41/2024/QH14". Bộ trích cạnh tự sửa về 45/2019/QH14 và 41/2024/QH15 chỉ khi tên luật đi kèm và năm khớp với một văn bản trong `amends` chính thức (`fix_so_hieu_typos`).
- **`partialEffTo` trên vbpl.vn.** BLLĐ và Luật BHXH có 2027-03-01, Luật 109/2025 có 2026-04-24 và TT 92/2015 có 2026-07-01. Các ngày này khớp với văn bản sửa đổi trong manifest. Hiệu lực tách theo từng phần (mục 5 điểm 8) vẫn chưa được mô hình hóa ở cấp điều khoản. Ví dụ phần tiền lương của Luật 109/2025 áp dụng từ kỳ tính thuế 2026 nhưng chunk có `valid_from` 2026-07-01.

## 9. Mở rộng 18/12/2026: 16 lĩnh vực, 88 văn bản

Manifest có thêm 63 văn bản, chọn theo các lĩnh vực người dùng hỏi nhiều nhất. Ưu tiên văn bản **còn hiệu lực tại 18/12/2026**, rồi đến văn bản đã thông qua nhưng chưa có hiệu lực (để trả lời câu hỏi theo thời điểm `as_of`). Mỗi dòng đều được tra trên trang vbpl.vn của chính văn bản: `docNum`, `issueDate`, `effFrom`, `effTo`, `effStatus`, kèm điều khoản hiệu lực trong toàn văn. Các trang đã đọc ghi ở `verified_from`. Crawl dùng User-Agent chung, giãn cách 3,5 giây và tôn trọng robots.txt.

`legal_field` là bộ lọc cứng khi truy hồi nên chỉ chia thô: `lao_dong`, `bao_hiem`, `thue`, `doanh_nghiep`, `dan_su`, `bat_dong_san`, `nguoi_tieu_dung`, `du_lieu_ca_nhan`, `giao_thong`. Trường `domain` chia mịn hơn, dùng cho thống kê và cho eval theo lĩnh vực. Vì vậy Luật BHXH 41/2024, Luật 53/2026 và NĐ 158/2025 được chuyển từ `lao_dong` sang `bao_hiem`/`bhxh`; các văn bản thuế TNCN có `legal_field` `thue` và `domain` `thue_tncn`.

| `domain` | Văn bản | Chunk | Văn bản trong manifest |
|---|---|---|---|
| bhxh | 7 | 1146 | Luật BHXH 41/2024, Luật 53/2026 (sửa), NĐ 158/2025, 159/2025 (BHXH tự nguyện), 274/2025 (chậm/trốn đóng), 162/2026 (điều chỉnh lương hưu 2026), 424/2026 (chưa hiệu lực, từ 01/02/2027) |
| viec_lam | 3 | 629 | Luật Việc làm 74/2025, NĐ 374/2025 (BHTN), NĐ 338/2025 |
| doanh_nghiep | 4 | 1869 | Luật DN 59/2020, Luật 76/2025 (sửa), NĐ 168/2025 (đăng ký DN), NĐ 296/2026 |
| quan_ly_thue | 7 | 2434 | Luật QLT 108/2025, NĐ 252/2026, NĐ 254/2026 (hóa đơn), TT 89/2026, TT 91/2026, NĐ 68/2026 (hộ kinh doanh), NĐ 141/2026 |
| thue_gtgt | 6 | 448 | Luật GTGT 48/2024, Luật 149/2025 (sửa), NĐ 181/2025, 359/2025, 144/2026, 421/2026 |
| thue_tndn | 5 | 628 | Luật TNDN 67/2025, Luật 33/2026 (chưa hiệu lực, từ 01/01/2027), NĐ 320/2025, 441/2026, TT 20/2026 |
| thue_tncn | 13 | 1133 | 13 văn bản từ mục 2.2 và Luật 43/2026 |
| dan_su | 1 | 1676 | BLDS 91/2015 |
| hon_nhan_gia_dinh | 3 | 1304 | Luật HN&GĐ 52/2014, NĐ 126/2014, NĐ 109/2026 (xử phạt) |
| dat_dai | 10 | 3607 | Luật Đất đai 31/2024, Luật 43/2024, NQ 254/2025/QH15, NĐ 88, 101, 102, 123/2024, 226/2025, 230/2025, 281/2026 |
| nha_o | 5 | 2629 | Luật Nhà ở 27/2023 (hết hiệu lực 01/7/2027), Luật 56/2026 (chưa hiệu lực, thay thế từ 01/7/2027), NĐ 95/2024, 100/2024, 136/2026 |
| kd_bds | 4 | 1624 | Luật KDBĐS 29/2023 (hết hiệu lực 01/7/2027), Luật 48/2026 (chưa hiệu lực), NĐ 96/2024, NĐ 339/2026 |
| ntd | 4 | 1291 | Luật BVQLNTD 19/2023 (hết hiệu lực 01/7/2027), Luật 27/2026 (chưa hiệu lực), NĐ 55/2024, NĐ 98/2020 (xử phạt) |
| dlcn | 3 | 943 | Luật BVDLCN 91/2025, NĐ 356/2025, NĐ 330/2026 |
| giao_thong | 4 | 1824 | Luật TTATGTĐB 36/2024, Luật Đường bộ 35/2024, NĐ 168/2024 (xử phạt, trừ điểm), NĐ 238/2026 (sửa) |
| lao_dong | 9 | 2573 | 9 văn bản từ mục 2.1 |

Corpus (`python -m core.ingest.cli --manifest data/manifest.real.jsonl --out data/corpus.real.json`) gồm 87 văn bản (71/2014 không có HTML), 25.933 chunk, 11.387 cạnh và 57 cạnh chờ xác nhận. Số Điều parse được của **mọi** văn bản bằng số tiêu đề "Điều N." đếm trực tiếp trong toàn văn trích từ vbpl. Một số mốc đối chiếu: BLDS 689, HN&GĐ 133, Đất đai 260, Doanh nghiệp 218, Nhà ở 198, TTATGTĐB 89, Đường bộ 86, KDBĐS 83, BVQLNTD 80, Việc làm 55, QLT 108/2025 53, BVDLCN 39, TNDN 20, GTGT 18.

### 9.1. Chưa xác minh hoặc chưa nạp

- **339/2026/NĐ-CP** (`unverified: true`): trích yếu lấy từ slug URL bị cắt trên vbpl. Số hiệu, ngày và hiệu lực đã đọc từ `initialDoc`, nhưng tên đầy đủ chưa đối chiếu được với Công báo.
- **26/2012/QH13**, **71/2014/QH13**: xem mục 3.
- **NĐ 125/2020/NĐ-CP** (xử phạt thuế, hóa đơn): **không nạp**. Trang vbpl `--` của văn bản này chứa nhầm nội dung công văn 29/CP-KTTH (khoảng 2.300 ký tự, không có Điều nào). Vì thế NĐ 291/2026 (sửa NĐ 125/2020) cũng chưa nạp. Cần nguồn toàn văn khác trên congbao.chinhphu.vn.
- **Luật QLT 38/2019/QH14**: vbpl vẫn ghi "Hết hiệu lực một phần", nhưng Điều 52 Luật 108/2025 tuyên bố luật này hết hiệu lực từ 01/7/2026. Không nạp, vì Luật 108/2025 đã thay thế.
- **TT 01/2025/TT-BLĐTBXH**: vbpl ghi trạng thái "Không còn phù hợp". Không nạp.
- **NĐ 47/2021/NĐ-CP**: vbpl ghi hết hiệu lực 18/9/2026 nhưng chưa xác định được văn bản thay thế. Không nạp.
- Các văn bản sửa đổi nhỏ do `update_job --discover` tìm thấy (ví dụ 398/2026, 78/2025/UBTVQH15, 119/2014/TT-BTC, 25/2018/TT-BTC) chưa được nạp.

### 9.2. Khác biệt giữa vbpl.vn và văn bản gốc

Khi thuộc tính trên vbpl khác nội dung văn bản, manifest giữ giá trị theo văn bản gốc và ghi giá trị của vbpl vào `vbpl_status` / `vbpl_effective_date`. Nhờ đó `update_job --check-sources` không báo lại cùng một khác biệt mỗi ngày.

- **TT 20/2026/TT-BTC**: vbpl ghi `effFrom` 10/3/2026, trước cả ngày ban hành 12/3/2026. Toàn văn ghi hiệu lực từ 12/3/2026, nên manifest dùng 2026-03-12.
- **26/2012/QH13**: vbpl "Hết hiệu lực một phần", manifest "Hết hiệu lực" (mục 3).
- **NĐ 421/2026/NĐ-CP**: `docNum` trên vbpl có hậu tố "_Gốc". Số hiệu đúng lấy từ toàn văn.
- **NĐ 149/2025** (trích yếu): vbpl ghi "Thuê" thay vì "Thuế".
- **NĐ 162/2026/NĐ-CP**: toàn văn trên vbpl có hai "Điều 2". Parser giữ cả hai, id thứ hai có hậu tố (`D2_10`).
- **Sitemap vbpl** (`/sitemap/1.xml`, `2.xml`) chỉ có khoảng 10.000 URL mới nhất, nên thiếu nhiều luật cũ (BLDS, HN&GĐ, TTATGTĐB, BVDLCN, NĐ 168/2025…). Id trang của các văn bản này được tìm qua công cụ tìm kiếm rồi mở trực tiếp trên vbpl.vn. Trang tìm kiếm của vbpl gọi `/api/`, mà robots.txt cấm, nên không dùng được.

### 9.3. Parser: ngoặc kép trong văn bản sửa đổi

Các văn bản sửa đổi trên vbpl dùng ngoặc kép không nhất quán: mở bằng “ đóng bằng ", thiếu dấu mở, hoặc thiếu dấu đóng. Trước khi sửa, parser coi phần còn lại của văn bản là nội dung trích dẫn và bỏ mất Điều. Ví dụ: NĐ 98/2020 chỉ parse được 3/91 Điều, NĐ 168/2024 được 15/55, TT 91/2026 được 9/25, NĐ 238/2026 được 8/21. Bản sửa (`core/ingest/parse_structure.py`, test trong `tests/test_parser_variants.py`) gồm hai phần:
- Nhận dạng dấu `"` đóng hay mở theo ký tự đứng trước và sau nó.
- Khi đang "trong ngoặc" mà gặp đúng tiêu đề Điều kế tiếp (số Điều hiện tại + 1), parser coi ngoặc đã đóng và tiếp tục parse bình thường.

### 9.4. Cập nhật tự động: `.github/workflows/corpus-update.yml`

Workflow chạy hằng ngày lúc 02:00 giờ Việt Nam (cron `0 19 * * *` UTC) và chạy tay được qua `workflow_dispatch`. Các bước:
1. Khôi phục `data/raw` và corpus cũ từ `actions/cache`.
2. `python -m core.ingest.update_job --check-sources --discover --apply-manifest`, gồm các việc sau:
   - tải lại các trang có `fetch_url` (dùng ETag/Last-Modified);
   - so `effStatus`/`effFrom`/`effTo` trên vbpl với manifest;
   - tìm trong sitemap các văn bản mới nhắc tới số hiệu đã có;
   - ghi thay đổi trạng thái vào manifest (`needs_review: true`) và `data/CHANGELOG_CORPUS.md`;
   - dựng lại corpus;
   - xuất `out/summary.json` (tóm tắt máy đọc được) và `out/summary.md`.
3. Chạy eval gate trên corpus thật, offline, với ngưỡng `eval/thresholds_real_offline.json`.
4. Tải corpus và báo cáo lên làm artifact.
5. Nếu manifest đổi, đẩy nhánh `corpus-update/auto` và mở hoặc cập nhật PR bằng `gh` với `GITHUB_TOKEN`. **Không bao giờ tự merge.** Repo cần bật "Allow GitHub Actions to create and approve pull requests" thì PR mới được tạo; nếu chưa bật, workflow chỉ cảnh báo và vẫn đẩy nhánh.


**Giới hạn đã gặp (18/12/2026):** vbpl.vn trả HTTP 403 cho cả `robots.txt` khi request đến từ GitHub-hosted runner. Crawler không crawl host khi không đọc được robots.txt, nên không tải được văn bản nào. Workflow vì vậy có bước kiểm tra truy cập: nếu vbpl.vn chặn, job dừng sớm với cảnh báo và không dựng corpus. Muốn cập nhật thật, đặt biến repo `CORPUS_RUNNER` bằng nhãn của một self-hosted runner truy cập được vbpl.vn. Không vượt rào chặn bằng proxy hay đổi User-Agent.
