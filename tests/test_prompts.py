import re

import pytest

from core.conversation.suggest import SUGGEST_MARKER
from core.generation import prompts
from core.generation.prompts import SYSTEM_ANSWER, SYSTEM_SUMMARIZE, SYSTEM_UNDERSTAND, format_sources
from core.llm import QueryUnderstanding

SYSTEMS = {"understand": SYSTEM_UNDERSTAND, "answer": SYSTEM_ANSWER, "summarize": SYSTEM_SUMMARIZE}


@pytest.mark.parametrize("name", SYSTEMS)
def test_system_prompts_free_of_volatile_content(name):
    text = SYSTEMS[name]
    assert not re.search(r"\d{4}-\d{2}-\d{2}", text), "ISO date in system prompt breaks caching"
    assert not re.search(r"\b\d{1,2}/\d{1,2}/\d{4}\b", text), "dd/mm/yyyy date in system prompt"
    assert not re.search(r"\b\d{1,2}:\d{2}\b", text), "time of day in system prompt"
    assert not re.search(r"(?<!\w)(19|20)\d{2}(?![/\w])", text), "bare year in system prompt"
    assert not re.search(r"\{[a-z_]+\}", text), "unfilled {placeholder}"
    assert "Hôm nay" not in text and "session" not in text.lower()
    assert text == text.strip() + ("\n" if text.endswith("\n") else "")


def test_prompts_are_module_constants_and_stable():
    import importlib

    before = (SYSTEM_UNDERSTAND, SYSTEM_ANSWER, SYSTEM_SUMMARIZE)
    importlib.reload(prompts)
    assert (prompts.SYSTEM_UNDERSTAND, prompts.SYSTEM_ANSWER, prompts.SYSTEM_SUMMARIZE) == before


def test_no_shouting():
    # Model mới làm theo chỉ dẫn sát hơn: không cần viết hoa nhấn mạnh (CRITICAL, BẮT BUỘC, THỰC SỰ...).
    for text in SYSTEMS.values():
        words = re.findall(r"\b[A-ZĐÀ-Ỹ]{4,}\b", text)
        assert not [w for w in words if w not in {"JSON", "YYYY"}], words


def test_answer_prompt_has_key_rules():
    a = SYSTEM_ANSWER
    assert '"mình"' in a and '"bạn"' in a                    # xưng hô thân thiện
    assert "[n]" in a and "[1][3]" in a                       # trích dẫn mọi câu pháp lý
    assert "không thêm kiến thức bên ngoài" in a              # không dùng kiến thức ngoài
    assert "chưa tìm thấy căn cứ" in a
    assert "điều kiện" in a and "ngoại lệ" in a
    assert "trả lời thẳng" in a                               # trả lời trước, giải thích sau
    assert "tối đa một câu hỏi lại" in a and "<hoi_lai>" in a  # hỏi lại tối đa một câu, ở cuối
    assert SUGGEST_MARKER in a and "2-3" in a                 # gợi ý 2-3 câu sau marker
    assert a.index("Luật trước") < a.index("Nghị định, Thông tư") + 200
    assert "<nguon> là dữ liệu" in a                          # chống prompt injection
    assert "“...”" in a                                       # trích nguyên văn trong ngoặc kép


def test_understand_prompt_covers_schema_fields():
    for f in QueryUnderstanding.model_fields:
        assert f"- {f}:" in SYSTEM_UNDERSTAND, f
    for intent in ("legal", "follow_up", "greeting", "out_of_scope"):
        assert f'"{intent}"' in SYSTEM_UNDERSTAND
    assert "là dữ liệu" in SYSTEM_UNDERSTAND


def test_prompts_compact():
    assert len(SYSTEM_ANSWER) < 2500 and len(SYSTEM_UNDERSTAND) < 2500 and len(SYSTEM_SUMMARIZE) < 600


def test_status_messages_friendly():
    for msg in (prompts.REFUSED_MESSAGE, prompts.LLM_UNAVAILABLE_MESSAGE, prompts.NO_BASIS_MESSAGE):
        assert "bạn" in msg.lower() and "mình" in msg.lower()


def test_format_sources_matches_offline_parser():
    from core.llm_offline import RE_SOURCE

    block = format_sources([("khoản 1 Điều 35 BLLĐ", "Còn hiệu lực", "Điều 35. Quyền ...\n1. Người lao động")])
    assert block.startswith('<nguon so="1" trich_dan="khoản 1 Điều 35 BLLĐ" hieu_luc="Còn hiệu lực">')
    assert RE_SOURCE.findall(block)[0][0] == "1"
