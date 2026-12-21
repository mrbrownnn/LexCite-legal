"""Che dữ liệu cá nhân (PII).

- mask_pii: cho log — số điện thoại, số CCCD 12 chữ số, email.
- mask_for_llm: cho câu hỏi trước khi gửi tới bất kỳ LLM nào (Nghị định 13/2023/NĐ-CP: tối thiểu hóa dữ liệu
  gửi cho bên xử lý). Thêm số CMND 9 chữ số và số tài khoản / thẻ ngân hàng khi có ngữ cảnh rõ ràng, số thẻ dài
  13-19 chữ số. Không che số hiệu văn bản (45/2019/QH14), số Điều, số tiền có dấu phân cách, năm.
  Bản gốc vẫn được lưu trong lịch sử hội thoại của chính người dùng; tìm kiếm không cần các số này.
"""
from __future__ import annotations

import logging
import re

RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
RE_CCCD = re.compile(r"(?<!\d)\d{12}(?!\d)")
RE_PHONE = re.compile(r"(?<![\w])(?:\+?84|0)(?:[\s.-]?\d){9,10}(?!\d)")

# Số đứng riêng (không dính chữ, dấu / hay chữ số khác: tránh số hiệu văn bản kiểu 45/2019/QH14, số tiền 5.000.000).
_EDGE_L, _EDGE_R = r"(?<![\w/.,-])", r"(?![\w/]|[.,-]?\d)"
_NUM_SEP = _EDGE_L + r"(\d(?:[ -]?\d){{{lo},{hi}}})" + _EDGE_R   # sau từ khóa: cho phép nhóm "1234 5678"
_ID_CONTEXT = r"(?:cmnd|cccd|cmt|ch[uứ]ng\s+minh(?:\s+nh[aâ]n\s+d[aâ]n|\s+th[uư])?|c[aă]n\s+c[uư][oớ]c(?:\s+c[oô]ng\s+d[aâ]n)?|" \
              r"s[oố]\s+đ[iị]nh\s+danh|h[oộ]\s+chi[eế]u|passport|national\s+id|id\s+card|identity\s+card)"
_BANK_CONTEXT = r"(?:s[oố]\s+t(?:ài\s+khoản|k)|stk|t[aà]i\s+kho[aả]n(?:\s+ng[aâ]n\s+h[aà]ng)?|" \
                r"th[eẻ]\s+(?:atm|ng[aâ]n\s+h[aà]ng|t[ií]n\s+d[uụ]ng)|bank\s+account|account\s+(?:no\.?|number)|" \
                r"card\s+(?:no\.?|number)|iban)"
_GAP = r"[^\n\d]{0,25}?"  # "số CMND của tôi là 123456789"
RE_ID_CTX = re.compile(rf"({_ID_CONTEXT}{_GAP})" + _NUM_SEP.format(lo=7, hi=11), re.IGNORECASE)
RE_BANK_CTX = re.compile(rf"({_BANK_CONTEXT}{_GAP})" + _NUM_SEP.format(lo=5, hi=18), re.IGNORECASE)
# CCCD không cần từ khóa: 12 chữ số bắt đầu bằng 0 (mã tỉnh 001-096), liền hoặc nhóm 4-4-4 / 3-3-3-3.
RE_CCCD_LLM = re.compile(_EDGE_L + r"0(?:\d{11}|\d{3} \d{4} \d{4}|\d{2} \d{3} \d{3} \d{3})" + _EDGE_R)
RE_LONG_NUMBER = re.compile(_EDGE_L + r"(?:\d{13,19}|\d{4}(?:[ -]\d{4}){3}(?:[ -]?\d{1,3})?)" + _EDGE_R)  # số thẻ
# Như RE_PHONE nhưng không bắt giữa số tiền có dấu phân cách (5.000.000-10.000.000)
RE_PHONE_STRICT = re.compile(r"(?<![\w.,/+-])(?:\+?84|0)(?:[ .-]?\d){9,10}(?![\w/]|[.,-]?\d)")

# Nhãn trung tính (câu hỏi tiếng Việt hay tiếng Anh đều hiểu được)
LLM_MASKS = {"email": "[EMAIL]", "id": "[ID_NUMBER]", "bank": "[BANK_ACCOUNT]", "phone": "[PHONE]"}


def mask_pii(text: str) -> str:
    text = RE_EMAIL.sub("[email]", text)
    text = RE_CCCD.sub("[cccd]", text)
    return RE_PHONE.sub("[sđt]", text)


def mask_for_llm(text: str) -> tuple[str, dict[str, int]]:
    """Che PII trong câu hỏi trước khi gửi LLM. Trả về (văn bản đã che, số lần che theo loại)."""
    counts: dict[str, int] = {}

    def sub(pattern: re.Pattern, kind: str, s: str, keep_prefix: bool = False) -> str:
        def repl(m: re.Match) -> str:
            counts[kind] = counts.get(kind, 0) + 1
            return (m.group(1) if keep_prefix else "") + LLM_MASKS[kind]
        return pattern.sub(repl, s)

    text = sub(RE_EMAIL, "email", text)
    text = sub(RE_BANK_CTX, "bank", text, keep_prefix=True)
    text = sub(RE_ID_CTX, "id", text, keep_prefix=True)
    text = sub(RE_PHONE_STRICT, "phone", text)
    text = sub(RE_CCCD_LLM, "id", text)
    text = sub(RE_LONG_NUMBER, "bank", text)
    return text, counts


class PIIFilter(logging.Filter):
    """Che PII trong msg và từng tham số (giữ nguyên record.args để formatter như uvicorn.access vẫn chạy)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_pii(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(mask_pii(a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: mask_pii(v) if isinstance(v, str) else v for k, v in record.args.items()}
        return True


def install_pii_filter() -> None:
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for h in root.handlers:
        if not any(isinstance(f, PIIFilter) for f in h.filters):
            h.addFilter(PIIFilter())
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        for h in logging.getLogger(name).handlers:
            if not any(isinstance(f, PIIFilter) for f in h.filters):
                h.addFilter(PIIFilter())
