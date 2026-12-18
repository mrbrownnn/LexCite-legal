# Nhật ký thay đổi corpus

## 2026-12-18

- Mở rộng manifest thật từ 25 lên 88 văn bản (87 có toàn văn) thuộc 16 lĩnh vực: BHXH, việc làm/BHTN, doanh nghiệp, quản lý thuế + hóa đơn, GTGT, TNDN, TNCN, dân sự, hôn nhân và gia đình, đất đai, nhà ở, kinh doanh BĐS, bảo vệ người tiêu dùng, dữ liệu cá nhân, giao thông đường bộ, lao động. Hiệu lực tra trên vbpl.vn ngày 18/12/2026 (`verified_from`).
- Ghi nhận các điểm vbpl.vn khác văn bản gốc (`vbpl_status`, `vbpl_effective_date`): 26/2012/QH13, 20/2026/TT-BTC. Xem `docs/data_sources.md`.
- Từ đây các mục mới do `core/ingest/update_job.py --apply-manifest` (workflow `corpus-update.yml`) sinh ra và nằm trên cùng; mỗi mục cần người rà soát trước khi merge.
