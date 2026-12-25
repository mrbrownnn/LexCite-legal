# Nhật ký thay đổi corpus

## 2026-12-25

Vẫn 111 văn bản; 32.791 -> 32.868 chunk, 18.271 -> 18.590 cạnh. Không thêm văn bản, chỉ sửa hiệu lực và quan hệ; 1.910 điều khoản đổi khoảng hiệu lực.

- Luật Đất đai 31/2024/QH15: hiệu lực từ 01/8/2024 (khoản 2 Điều 1 Luật 43/2024/QH15 sửa khoản 1 Điều 252), trước đây ghi 01/01/2025.
- TT 111/2013/TT-BTC Điều 7, 8, 9: còn hiệu lực đến 01/7/2026. Trước đây bị đóng từ 30/7/2015 vì hiểu nhầm khoản 6 Điều 25 TT 92/2015 (chỉ bãi bỏ phần về cá nhân kinh doanh).
- Phần văn bản có ngày riêng: 61/2020 Điều 7, 143/2025 Điều 7 và Phụ lục IV (01/7/2026), 108/2025 Điều 13 và 26, 34/2026, 441/2026, 89/2026, 93/2025, 95/2025, 71/2025, 49/2026 Chương IV và các văn bản khác.
- Bãi bỏ còn thiếu: 49/2026 -> 226/2025 (18 điều khoản, Phụ lục IV), 87/2026 -> 92/2015, 144/2026 -> Phụ lục I, II của 181/2025, 34/2026 -> phụ lục ngành nghề có điều kiện.
- Ngày phụ thuộc điều kiện: không đoán, gắn nguyên văn câu luật vào điều khoản và hiện mã `conditional`.

Chưa áp dụng: 49/2026 Điều 16 khoản 3 (đ2, đ3, e1, e2, đối với NĐ 151/2025 chưa nạp); khoản 3 Điều 57 và khoản 11 Điều 112 NĐ 102/2024 vẫn mang câu chữ của NĐ 226/2025 dù câu sửa đổi đã bị bãi bỏ; sửa một phần các phụ lục chưa có trong corpus (96, 100, 102/2024, 61/2020).

## 2026-12-24 (b)

Corpus 100 -> 111 văn bản (manifest 101 -> 112 dòng), 29.426 -> 32.376 chunk. Nguồn: vbpl.vn; chữ thiếu/lỗi lấy từ Công báo (congbao.chinhphu.vn) qua trường `text_fixes` của manifest (thay đúng một dòng, bỏ qua và cảnh báo nếu không khớp duy nhất).

Thêm:
- Sửa Luật Thương mại 36/2005: Luật PCTH rượu, bia 44/2019/QH14 (hiệu lực 01/01/2020; khoản 4 Điều 100, khoản 4 Điều 109), Luật 75/2025/QH15 sửa Luật Quảng cáo (hiệu lực 01/01/2026; khoản 2 Điều 4, bãi bỏ Mục 2 Chương IV - Điều 102-116).
- Sửa Luật Đất đai 31/2024 (đã đối chiếu từng luật): 47/2024/QH15 Quy hoạch đô thị và nông thôn (01/7/2025), 58/2024/QH15 Đầu tư công (01/01/2025; điểm a khoản 4 Điều 67, khoản 4 Điều 102 — vbpl cắt cụt, bổ sung theo Công báo số 1527+1528), 71/2025/QH15 Công nghiệp công nghệ số (01/01/2026; cũng sửa BLLĐ 45/2019 khoản 8a Điều 154), 84/2025/QH15 Thanh tra (01/7/2025; cũng sửa 27/2023, 41/2024), 93/2025/QH15 KH, CN và ĐMST (01/10/2025), 95/2025/QH15 Đường sắt (01/01/2026).
- Nghị định 71/2024/NĐ-CP giá đất (01/8/2024), 140/2025 và 144/2025/NĐ-CP (01/7/2025, tự hết hiệu lực 01/3/2027; sửa bởi NĐ 54/2026).

Sửa:
- Tiêu đề Điều bị vỡ trên vbpl: NĐ 96/2026 Điều 12, 27, 47, 91 (Công báo số 215); NĐ 54/2026 Điều 22, 31 (Công báo số 121); Luật 44/2019 Điều 10.
- Trích cạnh: "Bãi bỏ cụm từ/đoạn" là sửa chữ, không còn bãi bỏ cả khoản (ảnh hưởng 41/2024, 31/2024, 27/2023, 123/2024, 168/2025, 88/2024); bãi bỏ Mục/Chương đóng mọi Điều trong đó; khoản trong Điều hiệu lực sửa luật khác; "thay thế cụm từ ... tại các luật sau đây".
- Tên văn bản không còn khớp văn bản cùng tên ban hành sau hơn một năm ("Luật Đầu tư công" trong Luật 03/2022 không trỏ tới 58/2024).

Chưa nạp / chưa mô hình hóa:
- NĐ 261/2025/NĐ-CP (sửa NĐ 100/2024, ban hành và hiệu lực 10/10/2025) và Luật Đất đai 47/2026/QH16 (ban hành 21/11/2026, hiệu lực 01/7/2027): chỉ có PDF trên datafiles.chinhphu.vn mà robots.txt chặn; chưa đặt `expiry_date` cho 31/2024.
- Văn bản sửa NĐ 96/2026 (vbpl ghi hết hiệu lực một phần từ 22/4/2026): không tìm thấy trên vbpl, Công báo.
- Hiệu lực tách theo điều chưa mô hình hóa (pipeline chỉ có hiệu lực theo văn bản): 71/2024 Điều 37 (27/6/2024), 27/2026/QH16 khoản 2 Điều 5 (01/01/2028, corpus dùng 01/7/2027), các mốc ở mục 2026-12-24.
- NĐ 151/2025 (sửa 71/2024) chưa nạp; vbpl ghi 58/2024 hết hiệu lực 01/01/2027 nhưng chưa có văn bản thay thế trong corpus nên không đặt.

## 2026-12-24

Corpus 87 -> 100 văn bản có toàn văn (manifest 88 -> 101 dòng). Hiệu lực tra trên vbpl.vn ngày 24/12/2026; không xóa văn bản cũ, điều khoản bị thay thế đóng bằng `valid_to`.

Thêm (lĩnh vực `doanh_nghiep`, domain `dau_tu` / `thuong_mai` / `doanh_nghiep`):
- Luật Đầu tư 61/2020/QH14 (hiệu lực 01/01/2021, hết hiệu lực 01/3/2026, thay bởi 143/2025/QH15).
- Luật Đầu tư 143/2025/QH15 (ban hành 11/12/2025, hiệu lực 01/3/2026).
- Luật 24/2026/QH16 sửa Luật Đầu tư (ban hành 24/8/2026, hiệu lực 01/3/2027 — chưa có hiệu lực) và Luật 34/2026/QH16 sửa Luật Đầu tư (ban hành 20/11/2026, hiệu lực 31/3/2027 — chưa có hiệu lực).
- Nghị định 96/2026/NĐ-CP hướng dẫn Luật Đầu tư (hiệu lực 31/3/2026, thay NĐ 31/2021).
- Luật Thương mại 36/2005/QH11 (hiệu lực 01/01/2006, hết hiệu lực một phần); Luật Quản lý ngoại thương 05/2017/QH14 (hiệu lực 01/01/2018); Nghị định 342/2026/NĐ-CP (hiệu lực 18/10/2026, thay NĐ 09/2018).
- Luật 03/2022/QH15 sửa Luật Doanh nghiệp, Luật Đầu tư và các luật khác (hiệu lực 01/3/2022).

Thêm (lĩnh vực `bat_dong_san`):
- Nghị định 49/2026/NĐ-CP và 50/2026/NĐ-CP hướng dẫn NQ 254/2025/QH15 (hiệu lực 31/01/2026); NĐ 49 sửa NĐ 88, 101, 102/2024 và cho hết hiệu lực nhiều điều của NĐ 71/2024, 101/2024, 102/2024, 226/2025; NĐ 50 sửa NĐ 103/2024.
- Nghị quyết 29/2026/QH16 về xử lý vi phạm đất đai trước Luật Đất đai 2024 và dự án tồn đọng (hiệu lực 01/5/2026).
- Nghị định 54/2026/NĐ-CP sửa NĐ 95, 96, 98, 100/2024 về nhà ở, kinh doanh BĐS (hiệu lực 09/02/2026).

Sửa:
- Luật Dân số 113/2025/QH15: `legal_field` `lao_dong` -> `dan_so` (đã có trên main); các điều nó sửa trong BLLĐ / Luật BHXH vẫn theo lĩnh vực văn bản gốc.

Điểm chưa rõ (cần người rà soát):
- 61/2020: Điều 7 và Phụ lục IV còn áp dụng đến 01/7/2026 (khoản 2, 4 Điều 51 Luật 143/2025) — corpus đóng toàn văn bản ở 01/3/2026. 143/2025: Điều 7 + Phụ lục IV có hiệu lực 01/7/2026, khoản 3 Điều 50 từ 01/01/2026 — corpus dùng 01/3/2026 cho cả văn bản.
- 34/2026/QH16 có nhiều mốc hiệu lực (khoản 8 Điều 1 áp dụng từ ngày thông qua) — corpus dùng 31/3/2027.
- 24/2026/QH16: vbpl.vn ghi "Còn hiệu lực" dù ngày hiệu lực 01/3/2027 — manifest ghi "Chưa có hiệu lực".
- 96/2026/NĐ-CP: vbpl.vn ghi hết hiệu lực một phần từ 22/4/2026 nhưng không nêu văn bản sửa đổi.
- 36/2005: sửa đổi bởi Luật 44/2019/QH14 và 75/2025/QH15 chưa nạp; một số điều có thể còn chữ cũ. (Đã nạp ở mục 2026-12-24 (b).)
- NĐ 49/2026: Chương IV chỉ thực hiện đến trước 01/3/2027 (chưa mô hình hóa). NQ 29/2026: các mốc 2029/2031 chỉ ghi trong notes.
- NĐ 71/2024 (giá đất), NĐ 261/2025 (sửa NĐ 100/2024), NĐ 140/2025, 144/2025 chưa nạp (không tìm thấy hoặc ngoài phạm vi): cạnh bãi bỏ/sửa đổi tới chúng chưa đóng điều khoản nào; NĐ 100/2024 có thể còn điều đã bị NĐ 261/2025 sửa.
- Luật Đất đai 31/2024: các luật sửa 47/2024, 58/2024, 71/2025, 84/2025, 93/2025, 95/2025 chưa nạp; Luật Đất đai 47/2026/QH16 (thông qua 21/11/2026) chưa có trên vbpl.vn nên chưa đặt `expiry_date`.
- vbpl.vn ghi `partialEffTo` cho 31/2024, 102/2024, 226/2025 (25/5/2026), 27/2023, 29/2023 (01/6/2026), 88/2024 (31/3/2026) mà không nêu văn bản sửa.
- NĐ 50/2026 khoản 3 Điều 14: văn bản nguồn lỗi chữ.

## 2026-12-18

- Mở rộng manifest thật từ 25 lên 88 văn bản (87 có toàn văn) thuộc 16 lĩnh vực: BHXH, việc làm/BHTN, doanh nghiệp, quản lý thuế + hóa đơn, GTGT, TNDN, TNCN, dân sự, hôn nhân và gia đình, đất đai, nhà ở, kinh doanh BĐS, bảo vệ người tiêu dùng, dữ liệu cá nhân, giao thông đường bộ, lao động. Hiệu lực tra trên vbpl.vn ngày 18/12/2026 (`verified_from`).
- Ghi nhận các điểm vbpl.vn khác văn bản gốc (`vbpl_status`, `vbpl_effective_date`): 26/2012/QH13, 20/2026/TT-BTC. Xem `docs/data_sources.md`.
- Từ đây các mục mới do `core/ingest/update_job.py --apply-manifest` (workflow `corpus-update.yml`) sinh ra và nằm trên cùng; mỗi mục cần người rà soát trước khi merge.
