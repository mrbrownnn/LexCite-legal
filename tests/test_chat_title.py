"""Tiêu đề hội thoại lấy từ câu hỏi đầu tiên: không cắt cứng kèm "…" (giao diện tự rút gọn bằng CSS)."""
from apps.api.routes.chat import TITLE_MAX, title_from_question


def test_title_keeps_the_whole_question():
    q = "How many days' notice must an employee give to quit an indefinite-term labour contract in Vietnam?"
    assert len(q) > 80
    assert title_from_question(q) == q


def test_title_collapses_whitespace():
    assert title_from_question("  Nghỉ thai sản\n bao lâu?  ") == "Nghỉ thai sản bao lâu?"


def test_very_long_question_is_cut_at_a_word_boundary():
    q = "từ " * 200
    t = title_from_question(q)
    assert len(t) <= TITLE_MAX and not t.endswith(" ") and "…" not in t
    assert q.startswith(t)
