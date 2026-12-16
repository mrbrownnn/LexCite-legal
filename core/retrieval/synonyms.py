"""Mở rộng truy vấn BM25: cách nói đời thường / viết tắt -> thuật ngữ trong văn bản pháp luật.

Bảng này là từ điển chung theo lĩnh vực (lao động, BHXH, thuế TNCN), không gắn với câu hỏi cụ thể nào.
Chỉ dùng cho nhánh từ khóa (BM25): model embedding đã tự hiểu được phần lớn các cách nói này.
Thuật ngữ được nối thêm vào cuối truy vấn, không thay thế từ gốc.
"""
from __future__ import annotations

import re

from core.text.normalize import fold_for_match

# cụm đời thường (đã fold: chữ thường, chuẩn dấu) -> thuật ngữ pháp lý
COLLOQUIAL: dict[str, str] = {
    # viết tắt
    "hđlđ": "hợp đồng lao động",
    "bhxh": "bảo hiểm xã hội",
    "bhyt": "bảo hiểm y tế",
    "bhtn": "bảo hiểm thất nghiệp",
    "tncn": "thu nhập cá nhân",
    "nlđ": "người lao động",
    "nsdlđ": "người sử dụng lao động",
    "mst": "mã số thuế",
    # lao động
    "nghỉ việc": "đơn phương chấm dứt hợp đồng lao động",
    "xin nghỉ": "đơn phương chấm dứt hợp đồng lao động",
    "thôi việc": "chấm dứt hợp đồng lao động trợ cấp thôi việc",
    "đuổi việc": "đơn phương chấm dứt hợp đồng lao động sa thải",
    "cho nghỉ": "chấm dứt hợp đồng lao động",
    "sa thải": "kỷ luật sa thải",
    "bỏ việc": "tự ý bỏ việc",
    "tăng ca": "làm thêm giờ",
    "làm thêm": "làm thêm giờ",
    "nghỉ phép": "nghỉ hằng năm",
    "phép năm": "nghỉ hằng năm",
    "công ty": "người sử dụng lao động",
    "sếp": "người sử dụng lao động",
    "nhân viên": "người lao động",
    "lương tối thiểu": "mức lương tối thiểu vùng",
    "lương thử việc": "tiền lương thử việc",
    "nghỉ đẻ": "chế độ thai sản",
    "sinh con": "chế độ thai sản",
    "thai sản": "chế độ thai sản",
    "nghỉ hưu": "tuổi nghỉ hưu hưởng lương hưu",
    "về hưu": "tuổi nghỉ hưu hưởng lương hưu",
    "rút bhxh một lần": "bảo hiểm xã hội một lần",
    "ký hợp đồng": "giao kết hợp đồng lao động",
    "nợ lương": "trả lương chậm",
    # thuế TNCN
    "bán nhà": "chuyển nhượng bất động sản",
    "bán đất": "chuyển nhượng bất động sản quyền sử dụng đất",
    "nhà đất": "bất động sản",
    "mua bán nhà": "chuyển nhượng bất động sản",
    "cho nhau": "quà tặng",
    "tặng cho": "quà tặng",
    "cho tặng": "quà tặng",
    "thừa kế": "nhận thừa kế",
    "xổ số": "trúng thưởng",
    "trúng số": "trúng thưởng xổ số",
    "giảm trừ bản thân": "giảm trừ gia cảnh đối tượng nộp thuế",
    "người phụ thuộc": "giảm trừ gia cảnh người phụ thuộc",
    "bậc thuế": "biểu thuế lũy tiến từng phần",
    "thuế lũy tiến": "biểu thuế lũy tiến từng phần",
    "quyết toán thuế": "quyết toán thuế thu nhập cá nhân",
    "hoàn thuế": "hoàn thuế thu nhập cá nhân",
    "lương gross": "thu nhập chịu thuế tiền lương tiền công",
    "tiền lương": "tiền lương tiền công",
    "cho thuê nhà": "cho thuê tài sản",
    "bán hàng online": "kinh doanh thương mại điện tử",
    "anh em ruột": "anh chị em ruột",
    "chị em ruột": "anh chị em ruột",
    "ông bà": "ông nội bà nội ông ngoại bà ngoại",
}

# Biến thể chính tả coi là một từ (văn bản dùng lẫn lộn): áp cho cả truy vấn và văn bản trong BM25.
SPELLING_VARIANTS: dict[str, str] = {"hàng": "hằng"}

_PATTERNS = [(re.compile(r"(?<!\w)" + re.escape(k) + r"(?!\w)"), v) for k, v in
             sorted(COLLOQUIAL.items(), key=lambda kv: len(kv[0]), reverse=True)]


def expand_query(query: str) -> str:
    """Nối thêm thuật ngữ pháp lý tương ứng với các cụm đời thường có trong câu hỏi."""
    q = fold_for_match(query)
    extra: list[str] = []
    for pat, term in _PATTERNS:
        if pat.search(q) and term not in q and term not in extra:
            extra.append(term)
    return f"{query} {' '.join(extra)}" if extra else query
