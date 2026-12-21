# Migration cơ sở dữ liệu

`python -m apps.api.migrate` (hoặc `make migrate`) áp dụng mọi file `*.sql` trong thư mục này theo thứ tự
tên, mỗi file một transaction, và ghi tên file vào `schema_migrations`. File đã ghi sẽ không chạy lại, nên
**không sửa hay đổi tên migration đã áp dụng** — thêm file mới.

## Quy ước đánh số

```
NNN_mo_ta_ngan_snake_case.sql
```

- `NNN` là số thứ tự ba chữ số, đệm số 0: lấy tiền tố lớn nhất hiện có cộng một.
- Mỗi tiền tố chỉ dùng cho đúng một file. `tests/test_migrations.py` báo lỗi khi có tiền tố trùng mới
  hoặc tên không khớp mẫu.
- Hai nhánh cùng chọn một số: nhánh merge sau đổi số file của mình trước khi merge (file đó chưa được áp
  dụng ở đâu).
- Viết migration an toàn khi chạy trên CSDL đã có dữ liệu; dùng `IF NOT EXISTS`, `CREATE OR REPLACE`
  khi rẻ.

## Ngoại lệ lịch sử

`005_injection_score.sql` và `005_rag_traces.sql` cùng tiền tố `005_`. Cả hai đã được ghi trong
`schema_migrations` ở các môi trường đang chạy với đúng tên này nên giữ nguyên; thứ tự áp dụng là thứ tự
chữ cái. Test chỉ cho phép đúng cặp này.
