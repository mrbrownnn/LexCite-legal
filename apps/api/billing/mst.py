"""Kiểm tra mã số thuế (MST) Việt Nam.

Cấu trúc (Điều 5 Thông tư 105/2020/TT-BTC về đăng ký thuế):
- 10 chữ số "N1N2...N9N10": doanh nghiệp, tổ chức, hộ/cá nhân kinh doanh; N10 là chữ số kiểm tra.
- 13 ký tự "N1...N10-N11N12N13": đơn vị phụ thuộc (chi nhánh), 10 số đầu là MST của đơn vị chủ quản.
- 12 chữ số: số định danh cá nhân dùng làm MST của cá nhân (Thông tư 86/2024/TT-BTC, áp dụng từ 01/7/2025) —
  không có chữ số kiểm tra công khai nên chỉ kiểm tra định dạng.

Chữ số kiểm tra N10 (quy tắc của ngành thuế, dùng rộng rãi trong các phần mềm kế toán):
    N10 = 10 - (31*N1 + 29*N2 + 23*N3 + 19*N4 + 17*N5 + 13*N6 + 7*N7 + 5*N8 + 3*N9) mod 11
kết quả 10 (tổng chia hết cho 11) là MST không hợp lệ. Ví dụ đúng: 0100109106, 0101243150.
"""
from __future__ import annotations

import re

WEIGHTS = (31, 29, 23, 19, 17, 13, 7, 5, 3)
_TEN = re.compile(r"^\d{10}$")
_BRANCH = re.compile(r"^(\d{10})-(\d{3})$")
_PERSONAL_ID = re.compile(r"^\d{12}$")


def normalize(raw: str) -> str:
    return re.sub(r"[\s.]", "", raw or "")


def check_digit_ok(ten: str) -> bool:
    if not _TEN.match(ten):
        return False
    r = 10 - sum(int(d) * w for d, w in zip(ten[:9], WEIGHTS, strict=True)) % 11
    return r != 10 and r == int(ten[9])


def is_valid(raw: str) -> bool:
    s = normalize(raw)
    if _TEN.match(s):
        return check_digit_ok(s)
    m = _BRANCH.match(s)
    if m:
        return check_digit_ok(m.group(1)) and m.group(2) != "000"
    return bool(_PERSONAL_ID.match(s))
