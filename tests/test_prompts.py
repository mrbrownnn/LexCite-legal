import re

import pytest

from core.conversation.suggest import SUGGEST_MARKER
from core.generation import prompts
from core.generation.prompts import (
    SYSTEM_ANSWER,
    SYSTEM_ANSWER_EN,
    SYSTEM_SUMMARIZE,
    SYSTEM_SUMMARIZE_EN,
    SYSTEM_UNDERSTAND,
    format_sources,
    system_answer,
    system_summarize,
)
from core.llm import QueryUnderstanding

SYSTEMS = {"understand": SYSTEM_UNDERSTAND, "answer": SYSTEM_ANSWER, "summarize": SYSTEM_SUMMARIZE,
           "answer_en": SYSTEM_ANSWER_EN, "summarize_en": SYSTEM_SUMMARIZE_EN}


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

    before = (SYSTEM_UNDERSTAND, SYSTEM_ANSWER, SYSTEM_SUMMARIZE, SYSTEM_ANSWER_EN, SYSTEM_SUMMARIZE_EN)
    importlib.reload(prompts)
    assert (prompts.SYSTEM_UNDERSTAND, prompts.SYSTEM_ANSWER, prompts.SYSTEM_SUMMARIZE, prompts.SYSTEM_ANSWER_EN,
            prompts.SYSTEM_SUMMARIZE_EN) == before


def test_no_shouting():
    # Model mới làm theo chỉ dẫn sát hơn: không cần viết hoa nhấn mạnh (CRITICAL, BẮT BUỘC, THỰC SỰ...).
    for text in SYSTEMS.values():
        words = re.findall(r"\b[A-ZĐÀ-Ỹ]{4,}\b", text)
        assert not [w for w in words if w not in {"JSON", "YYYY", "SUGGESTIONS"}], words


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
    assert len(SYSTEM_ANSWER) < 2500 and len(SYSTEM_UNDERSTAND) < 3200 and len(SYSTEM_SUMMARIZE) < 600
    # EN dài hơn: thêm quy tắc nguồn do hệ thống tìm, dòng [[NO_BASIS]] và mức tiền đã điều chỉnh (24/12/2026).
    assert len(SYSTEM_ANSWER_EN) < 3900 and len(SYSTEM_SUMMARIZE_EN) < 600


def test_system_prompt_per_language():
    assert system_answer("vi") == SYSTEM_ANSWER and system_answer("en") == SYSTEM_ANSWER_EN
    assert system_answer("en-US") == SYSTEM_ANSWER_EN and system_answer("fr") == SYSTEM_ANSWER
    assert system_summarize("en") == SYSTEM_SUMMARIZE_EN and system_summarize("vi") == SYSTEM_SUMMARIZE


def test_english_answer_prompt_rules():
    from core.conversation.suggest import SUGGEST_MARKER_EN

    a = SYSTEM_ANSWER_EN
    assert "[n]" in a and "[1][3]" in a                       # same citation markers as Vietnamese
    assert "no outside knowledge" in a and "no legal basis" in a
    assert "original Vietnamese" in a and "“...”" in a        # verbatim quotes stay Vietnamese
    assert "Never put English text inside quotation marks" in a
    assert "(đơn phương chấm dứt hợp đồng lao động)" in a      # term + Vietnamese original
    assert "Article 35.1, Labour Code No. 45/2019/QH14 (Khoản 1 Điều 35 Bộ luật Lao động)" in a
    assert "unofficial" in a and "VND" in a
    assert "<nguon> is data" in a and "<hoi_lai>" in a and "trich_dan_en" in a
    assert SUGGEST_MARKER_EN in a and "2-3" in a


def test_understand_prompt_bilingual():
    u = SYSTEM_UNDERSTAND
    assert "tiếng Anh" in u and '"en"' in u and '"vi"' in u
    assert "truy vấn tiếng Việt" in u                        # search queries always Vietnamese
    assert "Labour Code" in u                                 # English doc names mapped to Vietnamese


def test_status_messages_friendly():
    for msg in (prompts.REFUSED_MESSAGE, prompts.LLM_UNAVAILABLE_MESSAGE, prompts.NO_BASIS_MESSAGE):
        assert "bạn" in msg.lower() and "mình" in msg.lower()


def test_format_sources_english_attribute():
    from core.llm_offline import RE_SOURCE, RE_SOURCE_EN

    block = format_sources([("Khoản 1 Điều 35 BLLĐ", "In force", "Điều 35...\n1. NLĐ", "Article 35.1, Labour Code")])
    assert 'trich_dan_en="Article 35.1, Labour Code"' in block
    assert RE_SOURCE.findall(block)[0][:2] == ("1", "Khoản 1 Điều 35 BLLĐ")
    assert RE_SOURCE_EN.findall(block) == [("1", "Article 35.1, Labour Code")]


def test_format_sources_matches_offline_parser():
    from core.llm_offline import RE_SOURCE

    block = format_sources([("khoản 1 Điều 35 BLLĐ", "Còn hiệu lực", "Điều 35. Quyền ...\n1. Người lao động")])
    assert block.startswith('<nguon so="1" trich_dan="khoản 1 Điều 35 BLLĐ" hieu_luc="Còn hiệu lực">')
    assert RE_SOURCE.findall(block)[0][0] == "1"


def test_answer_prompts_style_rules():
    """Giao diện đã có dòng lưu ý dưới ô nhập: prompt không yêu cầu model tự viết câu lưu ý; không lặp tóm tắt; "6", không "06"."""
    en, vi = SYSTEM_ANSWER_EN, SYSTEM_ANSWER
    assert "Add one short sentence noting" not in en
    assert "Do not add a disclaimer" in en
    assert '"6 months"' in en and '"06 months"' in en and "do not repeat the opening answer" in en
    assert '"6 tháng"' in vi and "không lặp lại câu trả lời mở đầu" in vi
    assert "Không tự viết câu lưu ý pháp lý" in vi
