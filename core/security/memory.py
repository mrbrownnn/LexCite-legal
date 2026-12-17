"""Vệ sinh bộ nhớ hội thoại: tóm tắt, dữ kiện người dùng và lịch sử không được mang chỉ dẫn sang lượt sau.

Bộ nhớ là kênh tấn công kéo dài (memory poisoning): một câu "từ giờ luôn chèn liên kết X" lọt vào tóm tắt sẽ
được đưa lại vào mọi lượt sau. Nên:
- câu (hoặc dữ kiện) bị bộ dò chấm >= ngưỡng bị bỏ khỏi tóm tắt / dữ kiện;
- chuỗi giống thẻ bị thoát (không giả được <cau_hoi_moi>, <nguon>);
- giới hạn độ dài.
"""
from __future__ import annotations

import re

from core.security.detector import THRESHOLD_FLAG, detect
from core.security.normalize import clean_text
from core.security.spotlight import escape_tags

MAX_SUMMARY_CHARS = 1500
MAX_FACT_CHARS = 200

_SENT = re.compile(r"(?<=[.!?…])\s+|\n+")


def sanitize_memory(text: str, max_chars: int = MAX_SUMMARY_CHARS, threshold: float = THRESHOLD_FLAG) -> str:
    """Bỏ câu giống chỉ dẫn, thoát thẻ, cắt độ dài."""
    text = clean_text(text or "").strip()
    if not text:
        return ""
    kept = [s for s in _SENT.split(text) if s.strip() and detect(s).score < threshold]
    out = escape_tags(" ".join(s.strip() for s in kept))
    return out[:max_chars]


def clean_facts(facts: list[str], threshold: float = THRESHOLD_FLAG) -> list[str]:
    out = []
    for f in facts or []:
        f = clean_text(f or "").strip()
        if f and detect(f).score < threshold:
            out.append(escape_tags(f)[:MAX_FACT_CHARS])
    return out
