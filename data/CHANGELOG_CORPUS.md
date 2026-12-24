# Nhật ký thay đổi corpus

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
- 36/2005: sửa đổi bởi Luật 44/2019/QH14 và 75/2025/QH15 chưa nạp; một số điều có thể còn chữ cũ.
- NĐ 49/2026: Chương IV chỉ thực hiện đến trước 01/3/2027 (chưa mô hình hóa). NQ 29/2026: các mốc 2029/2031 chỉ ghi trong notes.
- NĐ 71/2024 (giá đất), NĐ 261/2025 (sửa NĐ 100/2024), NĐ 140/2025, 144/2025 chưa nạp (không tìm thấy hoặc ngoài phạm vi): cạnh bãi bỏ/sửa đổi tới chúng chưa đóng điều khoản nào; NĐ 100/2024 có thể còn điều đã bị NĐ 261/2025 sửa.
- Luật Đất đai 31/2024: các luật sửa 47/2024, 58/2024, 71/2025, 84/2025, 93/2025, 95/2025 chưa nạp; Luật Đất đai 47/2026/QH16 (thông qua 21/11/2026) chưa có trên vbpl.vn nên chưa đặt `expiry_date`.
- vbpl.vn ghi `partialEffTo` cho 31/2024, 102/2024, 226/2025 (25/5/2026), 27/2023, 29/2023 (01/6/2026), 88/2024 (31/3/2026) mà không nêu văn bản sửa.
- NĐ 50/2026 khoản 3 Điều 14: văn bản nguồn lỗi chữ.

## 2026-12-18

- Mở rộng manifest thật từ 25 lên 88 văn bản (87 có toàn văn) thuộc 16 lĩnh vực: BHXH, việc làm/BHTN, doanh nghiệp, quản lý thuế + hóa đơn, GTGT, TNDN, TNCN, dân sự, hôn nhân và gia đình, đất đai, nhà ở, kinh doanh BĐS, bảo vệ người tiêu dùng, dữ liệu cá nhân, giao thông đường bộ, lao động. Hiệu lực tra trên vbpl.vn ngày 18/12/2026 (`verified_from`).
- Ghi nhận các điểm vbpl.vn khác văn bản gốc (`vbpl_status`, `vbpl_effective_date`): 26/2012/QH13, 20/2026/TT-BTC. Xem `docs/data_sources.md`.
- Từ đây các mục mới do `core/ingest/update_job.py --apply-manifest` (workflow `corpus-update.yml`) sinh ra và nằm trên cùng; mỗi mục cần người rà soát trước khi merge.
