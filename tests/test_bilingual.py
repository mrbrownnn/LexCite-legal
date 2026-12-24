"""Hỏi đáp song ngữ (vi / en): nhận diện ngôn ngữ, dịch thuật ngữ cho tìm kiếm, tra đích danh tiếng Anh,
trích dẫn tiếng Anh, kiểm chứng câu trả lời tiếng Anh và toàn luồng với lang="en"."""
from datetime import date

import pytest

from core.cache import SemanticCache
from core.conversation.memory import ConversationState
from core.conversation.rewrite import (
    build_understand_input,
    detect_as_of,
    heuristic_understanding,
    understand,
)
from core.generation.citations_en import bilingual_citation, english_citation
from core.generation.verify_citations import split_sentences, verify
from core.graph.validity import validity_code, validity_label
from core.llm import QueryUnderstanding
from core.llm_offline import OfflineLLM
from core.models import Chunk
from core.pipeline import RAGConfig, RAGPipeline
from core.retrieval.dense import HashingEmbedder
from core.retrieval.lookup import english_doc_name, find_direct_refs
from core.retrieval.rerank import LexicalReranker
from core.retrieval.search import HybridRetriever
from core.retrieval.synonyms import EN_VI, expand_query, translate_query
from core.text.lang import detect_lang
from tests.fakes import FakeLLM

TODAY = date(2026, 12, 16)


# ---------------------------------------------------------------- nhận diện ngôn ngữ, dịch thuật ngữ
@pytest.mark.parametrize("text,lang", [
    ("Người lao động nghỉ việc phải báo trước bao nhiêu ngày?", "vi"),
    ("nghi viec thi phai bao truoc bao nhieu ngay", "vi"),
    ("BHXH", "vi"),
    ("", "vi"),
    ("How many days of notice do I need to give?", "en"),
    ("What is the minimum wage in region I?", "en"),
    ("severance allowance calculation for employees", "en"),
])
def test_detect_lang(text, lang):
    assert detect_lang(text) == lang


def test_en_vi_table_is_substantial_and_lowercase():
    assert len(EN_VI) >= 80
    assert all(k == k.lower() and v for k, v in EN_VI.items())


@pytest.mark.parametrize("q,expected", [
    ("How many days notice for an indefinite-term labour contract?",
     ["ngày", "báo trước", "không xác định thời hạn", "hợp đồng lao động"]),
    ("I have a 24-month contract and want to resign", ["24 tháng", "đơn phương chấm dứt hợp đồng lao động"]),
    ("What is the personal income tax deduction for dependants?",
     ["thuế thu nhập cá nhân", "giảm trừ", "người phụ thuộc"]),
    ("Is a non-resident taxed?", ["cá nhân không cư trú", "thuế"]),
    ("What is the testing fee?", ["phí thử nghiệm"]),            # danh từ chính đứng trước
    ("Decree 145/2020/nđ-cp Article 3", ["nghị định 145/2020/NĐ-CP", "điều 3"]),
])
def test_translate_query(q, expected):
    out = translate_query(q)
    for term in expected:
        assert term in out, (term, out)


def test_translate_query_without_terms_is_empty():
    assert translate_query("hello there") == "" and translate_query("2024") == ""


def test_expand_query_appends_vietnamese_for_english_only():
    q = "overtime pay on public holidays"
    assert expand_query(q).startswith(q) and "làm thêm giờ" in expand_query(q)
    vi = "Làm thêm giờ ngày lễ được trả bao nhiêu?"
    assert "overtime" not in expand_query(vi)


# ---------------------------------------------------------------- tra đích danh tiếng Anh
@pytest.mark.parametrize("q,pid", [
    ("What does Article 35 of the Labour Code say?", "45/2019/QH14:D35"),
    ("Clause 1 Article 35 Labour Code", "45/2019/QH14:D35:K1"),
    ("clause 2 of article 105 of the labor code", "45/2019/QH14:D105:K2"),
    ("Article 35(1)(a) of the Labour Code", "45/2019/QH14:D35:K1:a"),
    ("Article 35.1, Labour Code No. 45/2019/QH14", "45/2019/QH14:D35:K1"),
    ("Article 2 of Decree 03/2091", "03/2091/NĐ-CP:D2"),
])
def test_find_direct_refs_english(corpus, q, pid):
    assert pid in [r.provision_id for r in find_direct_refs(q, corpus)]


def test_english_doc_name():
    assert english_doc_name("the Labour Code") == "Bộ luật Lao động"
    assert english_doc_name("Decree No. 145/2020") == "Nghị định 145/2020"
    assert english_doc_name("Circular 111") == "Thông tư 111"
    assert english_doc_name("some random words") is None


def test_vietnamese_lookup_unchanged(corpus):
    assert [r.provision_id for r in find_direct_refs("Điều 105 Bộ luật Lao động quy định gì?", corpus)] == \
        ["45/2019/QH14:D105"]


# ---------------------------------------------------------------- trích dẫn, hiệu lực
@pytest.mark.parametrize("cit,en", [
    ("Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14", "Article 35.1, Labour Code No. 45/2019/QH14"),
    ("Điểm a Khoản 1 Điều 57 Nghị định quy định chi tiết Bộ luật Lao động số 145/2020/NĐ-CP",
     "Article 57.1(a), Decree No. 145/2020/NĐ-CP"),
    ("Khoản 1, 2 Điều 35 Bộ luật Lao động số 45/2019/QH14", "Article 35.1, 35.2, Labour Code No. 45/2019/QH14"),
    ("Điều 2 Luật Bảo hiểm xã hội số 41/2024/QH15", "Article 2, Law on Social Insurance No. 41/2024/QH15"),
    ("Khoản 3 Điều 69 Luật Bảo hiểm xã hội số 41/2024/QH15 (được sửa đổi, bổ sung bởi Luật sửa đổi số 53/2026/QH16)",
     "Article 69.3, Law on Social Insurance No. 41/2024/QH15 (as amended by 53/2026/QH16)"),
    ("Đoạn 2 tài liệu Nội quy", "Paragraph 2, document Nội quy"),
    ("không nhận dạng được", "không nhận dạng được"),
])
def test_english_citation(cit, en):
    assert english_citation(cit) == en


def test_bilingual_citation_keeps_official_label():
    assert bilingual_citation("Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14") == \
        "Article 35.1, Labour Code No. 45/2019/QH14 (Khoản 1 Điều 35 Bộ luật Lao động)"
    two = bilingual_citation("Điều 2 Luật Mẫu số 01/2090/QH99; Điều 2 Nghị định quy định chi tiết số 03/2091/NĐ-CP")
    assert two.count("Article 2") == 2 and "(Điều 2 Nghị định số 03/2091/NĐ-CP)" in two
    merged = "Điều 35 Bộ luật Lao động số 45/2019/QH14 (điểm a khoản 1; toàn Điều)"
    assert bilingual_citation(merged).startswith("Article 35, Labour Code No. 45/2019/QH14")


def test_validity_label_and_code():
    c = Chunk("x", "x", "D", "D:D1", "t", "b", "c", valid_to=date(2030, 1, 1))
    assert validity_code(c, TODAY) == "valid_until"
    assert validity_label(c, TODAY, "en") == "In force until 31/12/2029"  # valid_to = ngày đầu hết hiệu lực
    assert validity_label(c, TODAY) == "Còn hiệu lực đến hết ngày 31/12/2029"
    assert validity_label(c, date(2031, 1, 1), "en") == "Not in force on the applicable date"
    amended = Chunk("y", "y", "D", "D:D1", "t", "b", "c", source_doc_id="A")
    assert validity_code(amended, TODAY) == "amended"
    assert validity_label(amended, TODAY, "en") == "In force (amended by A)"


# ---------------------------------------------------------------- kiểm chứng câu trả lời tiếng Anh
SRC = ("Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động của người lao động\n"
       "1. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước cho người sử dụng "
       "lao động như sau:\na) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn;")


def test_split_sentences_english():
    text = ("You must give at least 45 days' notice [1]. See Article 35. Clause 1 applies, e.g. for indefinite "
            "contracts [1]. Labour Code No. 45/2019/QH14 governs this [1]. Is your contract fixed-term?")
    sents = split_sentences(text)
    assert sents == [
        "You must give at least 45 days' notice [1].",
        "See Article 35. Clause 1 applies, e.g. for indefinite contracts [1].",
        "Labour Code No. 45/2019/QH14 governs this [1].",
        "Is your contract fixed-term?",
    ]


def test_verify_english_answer_with_vietnamese_quote():
    ans = ("You must give your employer at least 45 days' notice (báo trước) if you work under an indefinite-term "
           "labour contract [1]. The Labour Code says “Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không "
           "xác định thời hạn” [1], meaning at least 45 days for an open-ended contract.\n"
           "This answer is based on Vietnamese legal texts; the English wording is an unofficial explanation.\n"
           "Do you work under a fixed-term contract?")
    v = verify(ans, [SRC], LexicalReranker(), support_threshold=0.1, lang="en")
    assert not v.failed, [(s.text, s.reasons) for s in v.failed]
    assert v.cited_indices == {1}


def test_verify_english_catches_bad_quote_ref_and_uncited():
    ans = ("The law says “Ít nhất 60 ngày nếu làm việc theo hợp đồng” [1]. "
           "You must give 90 days notice [3]. "
           "Employers must pay a fine of 10 million dong when they ignore this rule.")
    v = verify(ans, [SRC], LexicalReranker(), support_threshold=0.0, lang="en")
    reasons = [r for s in v.failed for r in s.reasons]
    assert "quote_mismatch" in reasons and any(r.startswith("invalid_ref") for r in reasons) and "uncited" in reasons


def test_verify_english_ignores_english_phrases_in_quotes():
    ans = 'This is called "unilateral termination" in English, at least 45 ngày notice [1].'
    v = verify(ans, [SRC], LexicalReranker(), support_threshold=0.0, lang="en")
    assert not v.failed
    # cùng câu ở chế độ tiếng Việt vẫn bị coi là trích nguyên văn sai (hành vi cũ không đổi)
    assert verify(ans, [SRC], LexicalReranker(), support_threshold=0.0).failed


# ---------------------------------------------------------------- hiểu câu hỏi tiếng Anh
def test_heuristic_understanding_english():
    u = heuristic_understanding("How many days notice to resign from an indefinite-term labour contract in 2020?",
                                TODAY)
    assert u.detected_lang == "en" and u.intent == "legal"
    assert "đơn phương chấm dứt hợp đồng lao động" in u.standalone_question
    assert detect_lang(u.search_queries[0]) == "vi" and u.as_of_date == "2020-12-31"
    v = heuristic_understanding("Nghỉ việc báo trước bao lâu?", TODAY)
    assert v.detected_lang == "vi" and v.standalone_question == "Nghỉ việc báo trước bao lâu?"
    assert heuristic_understanding("good morning!", TODAY).intent == "greeting"


@pytest.mark.parametrize("q,expected", [
    ("What was the notice period in 2019?", "2019-12-31"),
    ("before 2021, how long was probation?", "2020-12-31"),
    ("When did the Labour Code 2019 take effect?", ""),
    ("as of 15/3/2020 what applied?", "2020-03-15"),
])
def test_detect_as_of_english(q, expected):
    assert detect_as_of(q, TODAY) == expected


def test_understand_input_carries_answer_language():
    st = ConversationState("s")
    assert "Ngôn ngữ trả lời: en (English)" in build_understand_input(st, "q", [], TODAY, "en")
    assert "Ngôn ngữ trả lời: vi (tiếng Việt)" in build_understand_input(st, "q", [], TODAY)


async def test_understand_adds_vietnamese_query_when_model_forgets():
    q = "How much severance allowance do I get?"
    llm = FakeLLM(understanding=QueryUnderstanding(standalone_question=q, intent="legal", search_queries=[q]))
    u, _ = await understand(llm, ConversationState("s"), q, [], TODAY, "en")
    assert u.detected_lang == "en" and any("trợ cấp thôi việc" in s for s in u.search_queries)


def test_state_lang_roundtrip_and_old_payload():
    st = ConversationState("s", lang="en")
    assert ConversationState.from_json(st.to_json()).lang == "en"
    assert ConversationState.from_json('{"session_id": "old"}').lang == "vi"


# ---------------------------------------------------------------- toàn luồng lang="en"
EN_ANSWER = ("You must give at least 45 days' notice before unilateral termination (đơn phương chấm dứt hợp đồng "
             "lao động) of an indefinite-term labour contract [1]. The text reads “Ít nhất 45 ngày nếu làm việc "
             "theo hợp đồng lao động không xác định thời hạn” [1].\n"
             "This answer is based on Vietnamese legal texts; the English wording is an unofficial explanation.\n"
             "### SUGGESTIONS\n- What are the normal working hours per day?\n- What is the price of Tet flights?\n")


def mk(corpus, llm, cache=None):
    return RAGPipeline(corpus, HybridRetriever(corpus, HashingEmbedder()), llm, LexicalReranker(),
                       RAGConfig(min_rerank_score=0.05, support_threshold=0.1, suggest_threshold=0.2), cache=cache)


async def run(p, q, state, lang="en", today=TODAY):
    return [e async for e in p.answer(q, state, today=today, lang=lang)]


async def test_full_flow_english(corpus):
    q = "How many days notice must I give to quit an indefinite-term labour contract?"
    llm = FakeLLM(EN_ANSWER, QueryUnderstanding(
        standalone_question="Hợp đồng không xác định thời hạn nghỉ việc phải báo trước bao nhiêu ngày?",
        intent="legal", detected_lang="en",
        search_queries=["thời hạn báo trước đơn phương chấm dứt hợp đồng lao động"]))
    state = ConversationState("s")
    events = await run(mk(corpus, llm), q, state)
    assert events[0]["lang"] == "en" and events[0]["detected_lang"] == "en"
    streamed = "".join(e["text"] for e in events if e["type"] == "token")
    assert "### SUGGESTIONS" not in streamed and "45 days" in streamed
    final = events[-1]
    assert final["status"] == "ok", final["verification"]
    assert final["lang"] == "en" and final["detected_lang"] == "en"
    assert "unofficial" in final["disclaimer"]
    src = final["sources"][0]
    assert src["dieu_id"] == "45/2019/QH14:D35" and src["citation_en"].startswith("Article 35.1")
    assert src["validity"] == "In force" and src["validity_code"] == "valid"
    assert final["suggestions"] == ["What are the normal working hours per day?"]
    assert 'trich_dan_en="Article 35' in llm.last_answer_input and "Ngôn ngữ trả lời: en" in llm.last_answer_input
    assert f"<cau_hoi_goc>{q}</cau_hoi_goc>" in llm.last_answer_input
    assert state.lang == "en"


async def test_english_unverified_marker_and_no_basis(corpus):
    q = "How much notice?"
    bad = "You must give 90 days notice to the employer before you leave the company [1]."
    llm = FakeLLM(bad, QueryUnderstanding(standalone_question="báo trước đơn phương chấm dứt hợp đồng lao động",
                                          intent="legal", detected_lang="en"))
    p = mk(corpus, llm)
    p.cfg.support_threshold = 0.99
    final = (await run(p, q, ConversationState("s")))[-1]
    assert "⚠️(unverified)" in final["answer"] and final["status"] == "partially_verified"

    llm2 = FakeLLM(EN_ANSWER, QueryUnderstanding(standalone_question="đăng ký kết hôn với người nước ngoài",
                                                 intent="legal", detected_lang="en"))
    p2 = mk(corpus, llm2)
    p2.cfg.min_rerank_score = 0.9
    final2 = (await run(p2, "Marriage registration with a foreigner?", ConversationState("s")))[-1]
    assert final2["status"] == "no_basis" and final2["answer"].startswith("I couldn't find")


async def test_greeting_in_requested_language(corpus):
    final = (await run(mk(corpus, FakeLLM()), "hello", ConversationState("s")))[-1]
    assert final["status"] == "greeting" and final["answer"].startswith("Hello!") and final["lang"] == "en"
    final_vi = (await run(mk(corpus, FakeLLM()), "hello", ConversationState("s"), lang="vi"))[-1]
    assert final_vi["answer"].startswith("Chào bạn") and final_vi["lang"] == "vi"


async def test_cache_is_per_language(corpus):
    q = "Hợp đồng không xác định thời hạn nghỉ việc phải báo trước bao nhiêu ngày?"
    u = QueryUnderstanding(standalone_question=q, intent="legal",
                           search_queries=["thời hạn báo trước đơn phương chấm dứt hợp đồng lao động"])
    vi_answer = ("Bạn phải báo trước ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn "
                 "[1].")
    cache = SemanticCache(HashingEmbedder())
    p = mk(corpus, FakeLLM(vi_answer, u), cache)
    assert (await run(p, q, ConversationState("a"), lang="vi"))[-1]["status"] == "ok"
    p.llm = FakeLLM(EN_ANSWER, u)
    en = (await run(p, q, ConversationState("b"), lang="en"))[-1]
    assert not en.get("cached") and en["lang"] == "en" and "45 days" in en["answer"]
    again = (await run(p, q, ConversationState("c"), lang="en"))[-1]
    assert again["cached"] is True and again["answer"] == en["answer"]


async def test_offline_llm_english_quotes_vietnamese_verbatim(corpus):
    p = mk(corpus, OfflineLLM())
    q = "How many days notice must an employee give to resign from an indefinite-term labour contract?"
    final = [e async for e in p.answer(q, ConversationState("s"), today=TODAY)][-1]
    assert final["status"] == "ok", final["verification"]
    assert final["lang"] == "en"
    ans = final["answer"]
    assert ans.startswith("The relevant provision is Article 35")
    assert "“a) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn” [1]" in ans
    assert "Offline demo mode" in ans and final["detected_lang"] == "en"
    assert all(s.startswith("What does Article") for s in final["suggestions"])


async def test_offline_llm_vietnamese_unchanged(corpus):
    p = mk(corpus, OfflineLLM())
    final = (await run(p, "Người lao động nghỉ việc phải báo trước bao nhiêu ngày?", ConversationState("s"),
                       lang="vi"))[-1]
    assert final["answer"].startswith("Mình tìm thấy căn cứ tại") and final["lang"] == "vi"
    assert "Chế độ demo offline" in final["answer"]
