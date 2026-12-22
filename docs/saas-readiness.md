# Đánh giá trước khi mở bán dịch vụ hỏi đáp song ngữ

Ngày 21/12/2026. Phạm vi gồm cấu hình production, chat, truy xuất, trích dẫn và đánh giá tiếng Anh. Đây là rà soát mã và thử nghiệm cục bộ. Chưa xác nhận môi trường triển khai thực tế.

## Quyết định và đánh đổi

| Ưu tiên | Phát hiện và quyết định | Điều kiện phát hành |
|---|---|---|
| P0 | Trong `apps/api/routes/billing.py` và `billing_vn.py`, chế độ mock có thể kích hoạt gói mà không thu tiền. API và jobs nay dừng khi production bật mock. Điều này buộc sửa cấu hình trước khi nâng cấp. | Đặt `BILLING_PROVIDER=stripe` và `EINVOICE_PROVIDER=none` hoặc `sepay`. Kiểm tra mua gói, webhook lặp, hủy và hoàn tiền trong sandbox của nhà cung cấp trước khi bán. |
| P0 | `core/llm_offline.py` chỉ trích nguyên văn với lời dẫn tiếng Anh. Giữ chế độ này để demo và dự phòng. | Xác nhận model đang phục vụ thực tế, thử mất kết nối và hiển thị rõ chế độ trích nguồn khi chuyển dự phòng. |
| P0 | Báo cáo cũ [trên 87 văn bản](../eval/results/real_offline_en.md) tìm được nguồn trong top 10 cho 22/26 câu, từ chối đúng 0/5 câu ngoài phạm vi. Tăng ngưỡng theo 5 câu dễ làm mất câu hợp lệ. | Rà soát nhãn độc lập, thêm câu ngoài phạm vi và hội thoại, đo lại với chính model production. Kiểm tra thủ công từng câu sai, hiệu lực và trích dẫn trước khi mở rộng. |
| P1 | `useChat.ts` từng cố định ngôn ngữ theo giao diện. Nay API ưu tiên lựa chọn rõ ràng, sau đó dùng câu hỏi, cuối cùng dùng locale nếu mơ hồ. Tạo lại giữ ngôn ngữ đã lưu. | Kiểm thử trình duyệt với giao diện Việt và Anh, đổi ngôn ngữ giữa các lượt, sửa câu, tạo lại và tải lại lịch sử. |
| P1 | Trích dẫn tiếng Việt cho phép đối chiếu nguyên văn. Bản tiếng Anh hỗ trợ đọc và tìm lại Điều, Khoản, Điểm. | Duyệt bản giải thích tiếng Anh với người có chuyên môn song ngữ, nhất là ngoại lệ, điều kiện và ngày hiệu lực. |

## Tái lập đánh giá demo

Chạy từ thư mục gốc với corpus mẫu đã nạp.

```sh
LLM_PROVIDER=offline .venv/bin/python -m eval.run --lang en --generate --out /tmp/legal-en.md
```

Bộ mẫu có 4 văn bản, 20 câu có đáp án, 5 câu thiếu căn cứ và 2 hội thoại. Lần chạy cục bộ đạt Recall@10 là 20/20, từ chối đúng 4/5, citation_precision 0,50 và unverified_rate 0,30. Trường hợp duy nhất cần hỏi lại chưa được xử lý. Các chỉ số này đo chế độ offline trên mẫu nhỏ. Chưa chấm độ đúng của diễn giải bằng model thật.
