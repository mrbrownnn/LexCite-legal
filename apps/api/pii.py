"""Che dữ liệu cá nhân trong log: số điện thoại, số CCCD 12 chữ số, email."""
from __future__ import annotations

import logging
import re

RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
RE_CCCD = re.compile(r"(?<!\d)\d{12}(?!\d)")
RE_PHONE = re.compile(r"(?<![\w])(?:\+?84|0)(?:[\s.-]?\d){9,10}(?!\d)")


def mask_pii(text: str) -> str:
    text = RE_EMAIL.sub("[email]", text)
    text = RE_CCCD.sub("[cccd]", text)
    return RE_PHONE.sub("[sđt]", text)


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
