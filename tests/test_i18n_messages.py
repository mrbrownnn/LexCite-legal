"""Thông báo song ngữ của lõi RAG: đủ hai ngôn ngữ, cùng placeholder, dự phòng tiếng Việt."""
import string

import pytest

from core.i18n_messages import LANGS, MESSAGES, msg, norm_lang


def _placeholders(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


@pytest.mark.parametrize("key", sorted(MESSAGES))
def test_every_key_has_both_languages_and_same_placeholders(key):
    entry = MESSAGES[key]
    assert set(entry) == set(LANGS), key
    assert all(entry[lang].strip() for lang in LANGS), key
    assert _placeholders(entry["vi"]) == _placeholders(entry["en"]), key


@pytest.mark.parametrize("key", sorted(MESSAGES))
def test_english_text_has_no_vietnamese_prose(key):
    # Tiếng Anh không được lẫn câu tiếng Việt (nhãn văn bản/thuật ngữ chỉ đến từ tham số).
    assert not any(w in MESSAGES[key]["en"] for w in ("Mình", "bạn", "căn cứ", "hiệu lực")), key


def test_msg_formats_and_normalizes_lang():
    assert msg("validity_amended", "en", doc="12/2022/QH15") == "In force (amended by 12/2022/QH15)"
    assert msg("validity_amended", "vi", doc="X") == "Còn hiệu lực (đã sửa đổi bởi X)"
    assert msg("validity_valid", "EN-us") == "In force"
    assert msg("validity_valid", "fr") == msg("validity_valid", "vi") == "Còn hiệu lực"
    assert msg("validity_valid", None) == "Còn hiệu lực"
    assert norm_lang("en") == "en" and norm_lang("vi-VN") == "vi" and norm_lang("") == "vi"
    with pytest.raises(KeyError):
        msg("no_such_key", "en")


def test_status_messages_tone():
    for key in ("no_basis", "refused", "llm_unavailable"):
        assert "bạn" in msg(key, "vi").lower() and "mình" in msg(key, "vi").lower()
        assert "Sorry" in msg(key, "en") or "I " in msg(key, "en")
    assert "unofficial" in msg("disclaimer", "en") and "Vietnamese" in msg("disclaimer", "en")


def test_legacy_constants_are_vietnamese():
    from core.generation import prompts

    assert prompts.NO_BASIS_MESSAGE == msg("no_basis", "vi")
    assert prompts.DISCLAIMER == msg("disclaimer", "vi")
    assert prompts.GREETING_MESSAGE == msg("greeting", "vi")
