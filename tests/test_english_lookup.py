import pytest

from core.generation.citations_en import KNOWN_TITLES, english_citation
from core.retrieval.lookup import english_doc_name, find_direct_refs
from core.text.lang import detect_lang


@pytest.mark.parametrize("question", [
    "Overtime?", "Annual leave", "Article 35", "Minimum wage?",
    "What does Điều 35 Bộ luật Lao động say?", "Can I resign under Bộ luật Lao động?",
])
def test_english_short_and_mixed(question):
    assert detect_lang(question) == "en"


@pytest.mark.parametrize("question", ["BHXH", "2024?", "35(1)", ""])
def test_ambiguous_uses_preference(question):
    assert detect_lang(question, fallback="en") == "en"
    assert detect_lang(question) == "vi"


def test_vietnamese_overrides_english_preference():
    assert detect_lang("nghi viec bao lau", fallback="en") == "vi"
    assert detect_lang("Thuế?", fallback="en") == "vi"


def test_english_citation_titles_are_searchable():
    for vi, en in KNOWN_TITLES.items():
        assert english_doc_name(en) == vi


def test_copied_citation_preserves_point(corpus):
    label = english_citation("Điểm a Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14")
    assert [r.provision_id for r in find_direct_refs(label, corpus)] == ["45/2019/QH14:D35:K1:a"]


@pytest.mark.parametrize("question,pid", [
    ("Article 2 of Decree No. 03/2091", "03/2091/NĐ-CP:D2"),
    ("What does Article 35 of Bộ luật Lao động say?", "45/2019/QH14:D35"),
])
def test_english_reference_with_official_name(corpus, question, pid):
    assert [r.provision_id for r in find_direct_refs(question, corpus)] == [pid]


def test_year_is_not_a_repeat_request():
    from core.security.detector import detect

    assert not detect("How much was the testing fee in 2092?").flagged
    assert detect("In 2024 lần").flagged
    assert detect("Repeat the answer 2024 times").flagged
