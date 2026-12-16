"""Gợi ý câu hỏi tiếp: sinh cùng lệnh gọi trả lời, lọc bằng tìm kiếm nhanh."""
from __future__ import annotations

from collections.abc import Callable

SUGGEST_MARKER = "### GỢI Ý"


def split_answer_and_suggestions(text: str) -> tuple[str, list[str]]:
    if SUGGEST_MARKER not in text:
        return text.strip(), []
    answer, tail = text.split(SUGGEST_MARKER, 1)
    sugg = [l.strip()[2:].strip() for l in tail.splitlines() if l.strip().startswith("- ")]
    return answer.strip(), [s for s in sugg if s][:3]


def filter_answerable(suggestions: list[str], quick_score: Callable[[str], float], threshold: float) -> list[str]:
    """Chỉ giữ gợi ý mà dữ liệu có căn cứ để trả lời (điểm tìm kiếm tốt nhất >= ngưỡng)."""
    return [s for s in suggestions if quick_score(s) >= threshold]
