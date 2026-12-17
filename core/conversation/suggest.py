"""Gợi ý câu hỏi tiếp: sinh cùng lệnh gọi trả lời, lọc bằng tìm kiếm nhanh."""
from __future__ import annotations

import re
from collections.abc import Callable

SUGGEST_MARKER = "### GỢI Ý"
SUGGEST_MARKER_EN = "### SUGGESTIONS"
SUGGEST_MARKERS = {"vi": SUGGEST_MARKER, "en": SUGGEST_MARKER_EN}
# Độ dài cần giữ lại khi stream để không lộ một phần marker ra màn hình.
MARKER_HOLD = max(len(m) for m in SUGGEST_MARKERS.values())
_RE_MARKER = re.compile("|".join(re.escape(m) for m in SUGGEST_MARKERS.values()))


def find_marker(text: str) -> int:
    """Vị trí marker gợi ý đầu tiên (của bất kỳ ngôn ngữ nào) hoặc -1."""
    m = _RE_MARKER.search(text)
    return m.start() if m else -1


def split_answer_and_suggestions(text: str) -> tuple[str, list[str]]:
    m = _RE_MARKER.search(text)
    if not m:
        return text.strip(), []
    answer, tail = text[: m.start()], text[m.end():]
    sugg = [l.strip()[2:].strip() for l in tail.splitlines() if l.strip().startswith("- ")]
    return answer.strip(), [s for s in sugg if s][:3]


def filter_answerable(suggestions: list[str], quick_score: Callable[[str], float], threshold: float) -> list[str]:
    """Chỉ giữ gợi ý mà dữ liệu có căn cứ để trả lời (điểm tìm kiếm tốt nhất >= ngưỡng)."""
    return [s for s in suggestions if quick_score(s) >= threshold]
