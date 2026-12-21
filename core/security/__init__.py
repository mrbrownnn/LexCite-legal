"""Phòng chống prompt injection cho lớp AI (xem docs/security/prompt_injection.md).

- normalize: làm sạch văn bản không tin cậy (NFKC, ký tự vô hình, bidi, ký tự trông giống).
- detector:  heuristic VI + EN, điểm rủi ro 0..1.
- guard:     cổng câu hỏi đầu vào allow / harden / block (+ phân loại bằng LLM nhỏ khi lưỡng lự).
- spotlight: ranh giới ngẫu nhiên, thoát thẻ, datamark dòng nghi vấn trong nguồn.
- hardening: quy tắc an toàn + canary trong system prompt.
- output:    lọc ảnh / liên kết / HTML, phát hiện lộ system prompt, lọc khi stream.
- memory:    vệ sinh tóm tắt và dữ kiện hội thoại.
"""
from core.security.detector import THRESHOLD_BLOCK, THRESHOLD_FLAG, Detection, detect
from core.security.guard import GuardDecision, InputGuard
from core.security.hardening import canary, harden_system, hardening_note, set_canary
from core.security.memory import clean_facts, sanitize_memory
from core.security.normalize import clean_text
from core.security.output import (
    SafeStream,
    allowed_domains,
    detect_leak,
    injected_snippets,
    sanitize_markdown,
    strip_injected_echo,
)
from core.security.spotlight import escape_attr, escape_tags, new_boundary, spotlight

BLOCKED_STATUS = "blocked_injection"

__all__ = [
    "BLOCKED_STATUS", "THRESHOLD_BLOCK", "THRESHOLD_FLAG", "Detection", "GuardDecision", "InputGuard",
    "SafeStream", "allowed_domains", "canary", "clean_facts", "clean_text", "detect", "detect_leak", "escape_attr",
    "escape_tags", "harden_system", "hardening_note", "injected_snippets", "new_boundary", "sanitize_markdown", "sanitize_memory",
    "set_canary", "spotlight", "strip_injected_echo",
]
