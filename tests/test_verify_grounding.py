"""Kiểm chứng trích dẫn trên văn bản thật (Điều 139, Điều 35 BLLĐ): ý đúng phải đạt, ý sai phải bị bắt.

Test nhanh dùng LexicalReranker / reranker giả; test với bge-reranker-v2-m3 thật đánh dấu slow và chỉ chạy khi
model đã có trong cache HuggingFace.
"""
from __future__ import annotations

import pytest

from apps.api.rag_traces import sample_decision
from core.generation.verify_citations import (
    article_numbers,
    cited_in_order,
    claim_numbers,
    renumber_citations,
    source_numbers,
    support_segments,
    verify,
)
from core.retrieval.rerank import LexicalReranker
from tests.test_local_models import _model_cached

# Bản đang có hiệu lực (khoản 1 sửa bởi Luật Dân số 113/2025/QH15), đúng như pipeline đưa vào bước kiểm chứng.
D139 = """Điều 139. Nghỉ thai sản
1. Lao động nữ được nghỉ thai sản trước và sau khi sinh con là 06 tháng; trường hợp sinh con thứ hai, lao động nữ được nghỉ thai sản trước và sau khi sinh con là 07 tháng; thời gian nghỉ trước khi sinh không quá 02 tháng. Trường hợp lao động nữ sinh đôi trở lên thì tính từ con thứ hai trở đi, cứ mỗi con, người mẹ được nghỉ thêm 01 tháng. (được sửa đổi, bổ sung bởi văn bản số 113/2025/QH15)
2. Trong thời gian nghỉ thai sản, lao động nữ được hưởng chế độ thai sản theo quy định của pháp luật về bảo hiểm xã hội.
3. Hết thời gian nghỉ thai sản theo quy định tại khoản 1 Điều này, nếu có nhu cầu, lao động nữ có thể nghỉ thêm một thời gian không hưởng lương sau khi thỏa thuận với người sử dụng lao động.
4. Trước khi hết thời gian nghỉ thai sản theo quy định tại khoản 1 Điều này, lao động nữ có thể trở lại làm việc khi đã nghỉ ít nhất được 04 tháng nhưng người lao động phải báo trước, được người sử dụng lao động đồng ý và có xác nhận của cơ sở khám bệnh, chữa bệnh có thẩm quyền về việc đi làm sớm không có hại cho sức khỏe của người lao động. Trong trường hợp này, ngoài tiền lương của những ngày làm việc do người sử dụng lao động trả, lao động nữ vẫn tiếp tục được hưởng trợ cấp thai sản theo quy định của pháp luật về bảo hiểm xã hội.
5. Lao động nam khi vợ sinh con, người lao động nhận nuôi con nuôi dưới 06 tháng tuổi, lao động nữ mang thai hộ và người lao động là người mẹ nhờ mang thai hộ được nghỉ việc hưởng chế độ thai sản theo quy định của pháp luật về bảo hiểm xã hội."""
L139 = ("Khoản 1, 4 Điều 139 Bộ luật Lao động số 45/2019/QH14\n"
        "Article 139.1, 139.4, Labour Code No. 45/2019/QH14")

D35 = """Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động của người lao động
1. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước cho người sử dụng lao động như sau:
a) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn;
b) Ít nhất 30 ngày nếu làm việc theo hợp đồng lao động xác định thời hạn có thời hạn từ 12 tháng đến 36 tháng;
c) Ít nhất 03 ngày làm việc nếu làm việc theo hợp đồng lao động xác định thời hạn có thời hạn dưới 12 tháng;
d) Đối với một số ngành, nghề, công việc đặc thù thì thời hạn báo trước được thực hiện theo quy định của Chính phủ.
2. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động không cần báo trước trong trường hợp sau đây:
a) Không được bố trí theo đúng công việc, địa điểm làm việc hoặc không được bảo đảm điều kiện làm việc theo thỏa thuận, trừ trường hợp quy định tại Điều 29 của Bộ luật này;
b) Không được trả đủ lương hoặc trả lương không đúng thời hạn, trừ trường hợp quy định tại khoản 4 Điều 97 của Bộ luật này;
c) Bị người sử dụng lao động ngược đãi, đánh đập hoặc có lời nói, hành vi nhục mạ, hành vi làm ảnh hưởng đến sức khỏe, nhân phẩm, danh dự; bị cưỡng bức lao động;
d) Bị quấy rối tình dục tại nơi làm việc;
đ) Lao động nữ mang thai phải nghỉ việc theo quy định tại khoản 1 Điều 138 của Bộ luật này;
e) Đủ tuổi nghỉ hưu theo quy định tại Điều 169 của Bộ luật này, trừ trường hợp các bên có thỏa thuận khác;
g) Người sử dụng lao động cung cấp thông tin không trung thực theo quy định tại khoản 1 Điều 16 của Bộ luật này làm ảnh hưởng đến việc thực hiện hợp đồng lao động."""
L35 = "Khoản 1, 2 Điều 35 Bộ luật Lao động số 45/2019/QH14\nArticle 35.1, 35.2, Labour Code No. 45/2019/QH14"

SOURCES = [D139, D35]
LABELS = [L139, L35]
KNOWN = article_numbers(LABELS + SOURCES)

# Ba ý bị gắn "unverified" trên dashboard (đều có căn cứ ở Điều 139) và các ý đúng khác.
TRUE_EN = [
    "Prenatal leave may not exceed 02 months [1].",
    "Prenatal leave may not exceed 2 months [1].",
    ("If she gives birth to twins or more, from the second child onward, the mother gets 1 additional month of leave "
    "for each child [1]."),
    ("Before the leave ends, she may return to work after taking at least 04 months of leave, with prior notice, the "
    "employer's consent and a medical confirmation [1]."),
    "The employee may terminate the contract without notice if sexually harassed at the workplace [2].",
    "The employee is not paid in full or is paid late, except in the case under Article 97.4 [2].",
]
TRUE_VI = [
    "Thời gian nghỉ trước khi sinh không quá 2 tháng [1].",
    "Lao động nữ sinh con thứ hai được nghỉ thai sản 07 tháng [1].",
    ("Người lao động có quyền đơn phương chấm dứt hợp đồng không cần báo trước khi bị quấy rối tình dục tại nơi làm "
    "việc [2]."),
]
WRONG_NUMBER = [
    ("en", "Prenatal leave may not exceed 03 months [1]."),
    ("en", "She may return to work after taking at least 3 months of leave [1]."),
    ("vi", "Thời gian nghỉ trước khi sinh không quá 03 tháng [1]."),
    ("vi", "Người lao động phải báo trước ít nhất 60 ngày nếu làm việc theo hợp đồng không xác định thời hạn [2]."),
]
WRONG_SUBJECT = [
    ("en", ("The employer may terminate the contract without notice if the employee is sexually harassed at the "
           "workplace [2].")),
    ("en", "The employer is entitled to 06 months of maternity leave [1]."),
    ("vi", ("Người sử dụng lao động có quyền đơn phương chấm dứt hợp đồng không cần báo trước khi bị quấy rối tình dục "
           "tại nơi làm việc [2].")),
]
WRONG_ARTICLE = [
    ("en", "Under Article 141 of the Labour Code, prenatal leave may not exceed 02 months [1]."),  # Điều không có
    ("en", "Female employees are entitled to 06 months of maternity leave before and after childbirth [2]."),  # sai nguồn
    ("vi", "Lao động nữ được nghỉ thai sản 06 tháng [2]."),  # sai nguồn
]


def _check(sent: str, reranker, lang: str):
    v = verify(sent, SOURCES, reranker, lang=lang, known_articles=KNOWN, labels=LABELS)
    assert len(v.sentences) == 1, v.sentences
    return v.sentences[0]


# ---------------------------------------------------------------- số liệu
@pytest.mark.parametrize(("text", "values"), [
    ("không quá 02 tháng", ["2"]),
    ("15,5 triệu đồng/tháng", ["15.5", "15500000"]),
    ("VND 15.5 million", ["15.5", "15500000"]),
    ("150.000 đồng", ["150000"]),
    ("150,000 dong", ["150000"]),
    ("8%", ["8"]),
])
def test_number_normalisation(text, values):
    found = claim_numbers(text)
    assert len(found) == 1 and set(values) <= found[0]


def test_article_refs_and_doc_numbers_are_not_claim_numbers():
    s = "Under Article 139.1, Labour Code No. 45/2019/QH14 (khoản 1 Điều 139), Article 139 (1-4), it is 06 months [1]."
    assert claim_numbers(s) == [{"6"}]
    nums = source_numbers([D139], [L139])
    assert {"2", "6", "7", "1", "4", "2019", "45", "113", "2025"} <= nums
    assert "3" not in nums and "5" not in nums  # số thứ tự khoản 3, 5 không phải số liệu


@pytest.mark.parametrize(("lang", "sent"), WRONG_NUMBER)
def test_changed_number_fails_with_lexical(lang, sent):
    chk = _check(sent, LexicalReranker(), lang)
    assert not chk.ok and any(r.startswith("number_mismatch") for r in chk.reasons)


# ---------------------------------------------------------------- tiếng Anh + reranker đơn ngữ
@pytest.mark.parametrize("sent", TRUE_EN)
def test_english_claims_with_lexical_reranker_are_not_scored(sent):
    """Lexical không so được tiếng Anh với tiếng Việt: không chấm điểm (báo support_unchecked) thay vì báo sai."""
    chk = _check(sent, LexicalReranker(), "en")
    assert chk.ok and chk.support_unchecked and chk.support is None


def test_support_unchecked_is_counted():
    v = verify(" ".join(TRUE_EN[:3]), SOURCES, LexicalReranker(), lang="en", known_articles=KNOWN, labels=LABELS)
    assert v.support_unchecked == 3 and not v.failed


@pytest.mark.parametrize("sent", TRUE_VI)
def test_true_vietnamese_claims_pass_with_lexical(sent):
    chk = _check(sent, LexicalReranker(), "vi")
    assert chk.ok, chk.reasons


@pytest.mark.parametrize(("lang", "sent"), WRONG_ARTICLE[:1])
def test_unknown_article_fails(lang, sent):
    chk = _check(sent, LexicalReranker(), lang)
    assert not chk.ok and any(r.startswith("unknown_article") for r in chk.reasons)


def test_wrong_source_fails_on_numbers_with_lexical():
    chk = _check(WRONG_ARTICLE[2][1], LexicalReranker(), "vi")
    assert not chk.ok and any(r.startswith("number_mismatch") for r in chk.reasons)


# ---------------------------------------------------------------- chấm theo khoản
class _TruncatingReranker:
    """Giả lập cross-encoder bị cắt ở giới hạn token: chỉ thấy 400 ký tự đầu của văn bản."""

    cross_lingual = True

    def score(self, query, texts):
        inner = LexicalReranker()
        return inner.score(query, [t[:400] for t in texts])


def test_clause_level_scoring_reaches_text_past_the_truncation_limit():
    sent = ("Lao động nữ có thể trở lại làm việc khi đã nghỉ ít nhất được 04 tháng nếu được người sử dụng lao động "
            "đồng ý [1].")
    chk = _check(sent, _TruncatingReranker(), "vi")
    assert chk.ok and chk.support >= 0.2, (chk.reasons, chk.support)


def test_support_segments_keep_article_header_and_clause_lead():
    segs = support_segments(D35)
    sexual = next(s for s in segs if "quấy rối tình dục" in s)
    assert sexual.startswith("Điều 35.") and "không cần báo trước" in sexual
    assert all(len(s) < 1700 for s in segs) and len(segs) == 13  # 2 câu dẫn + 11 điểm
    k4 = [s for s in support_segments(D139) if s.endswith("bảo hiểm xã hội.") and "Trong trường hợp này" in s]
    assert k4 and k4[-1].split("\n")[-1].startswith("Trong trường hợp này")  # câu cuối của khoản 4 được chấm riêng


def test_pointer_sentence_matches_source_label():
    labels = ["Khoản 1 Điều 1 quy-che-sao-mai số u-1; Khoản 2 Điều 1 quy-che-sao-mai số u-1"]
    src = ["Điều 1. Phụ cấp\n1. Mỗi nhân viên được hưởng phụ cấp ăn trưa 730.000 đồng mỗi tháng.\n2. Trả cùng lương."]
    ok = verify("Mình tìm thấy căn cứ tại Khoản 1 Điều 1 quy-che-sao-mai số u-1; Khoản 2 Điều 1 quy-che-sao-mai số "
                "u-1 [1].", src, LexicalReranker(), labels=labels, known_articles=article_numbers(labels + src))
    assert not ok.failed
    bad = verify("Mình tìm thấy căn cứ tại Khoản 1 Điều 7 quy-che-sao-mai [1].", src, LexicalReranker(),
                 labels=labels, known_articles=article_numbers(labels + src))
    assert bad.failed


def test_offer_sentence_is_exempt():
    v = verify("Nếu bạn muốn, mình có thể nói tiếp trường hợp người sử dụng lao động được đơn phương chấm dứt hợp "
               "đồng.", SOURCES, LexicalReranker())
    assert not v.failed


# ---------------------------------------------------------------- đánh số lại theo thứ tự xuất hiện
def test_renumber_by_first_appearance():
    text, order = renumber_citations("A [3]. B [2][3]. C [2, 5]. D [9].", 5)
    assert text == "A [1]. B [2][1]. C [2, 3]. D [9]." and order == [3, 2, 5, 1, 4]
    assert cited_in_order("A [3]. B [2][3]. C [2, 5]. D [9].", 5) == [3, 2, 5]


def test_renumber_identity_and_ranges():
    assert renumber_citations("A [1]. B [2].", 3) == ("A [1]. B [2].", [1, 2, 3])
    assert renumber_citations("A [2-3].", 3) == ("A [1, 2].", [2, 3, 1])


# ---------------------------------------------------------------- lấy mẫu rag_traces
def test_failed_verification_is_always_sampled():
    assert sample_decision("regenerated", 0.1, lambda: 0.99, verification_failed=True) == (
        True, "always:verification_failed", 1.0)
    assert sample_decision("regenerated", 0.1, lambda: 0.99)[0] is False


# ---------------------------------------------------------------- bge-reranker-v2-m3 thật
_BGE = _model_cached("BAAI/bge-reranker-v2-m3")
slow_bge = pytest.mark.skipif(not _BGE, reason="bge-reranker-v2-m3 chưa có trong cache")


@pytest.fixture(scope="module")
def bge():
    from core.retrieval.local_models import CrossEncoderReranker
    return CrossEncoderReranker()


@pytest.mark.slow
@slow_bge
@pytest.mark.parametrize(("lang", "sent"), [("en", s) for s in TRUE_EN] + [("vi", s) for s in TRUE_VI])
def test_true_claims_pass_with_bge(bge, lang, sent):
    chk = _check(sent, bge, lang)
    assert chk.ok, (chk.reasons, chk.support)


@pytest.mark.slow
@slow_bge
@pytest.mark.parametrize(("lang", "sent"), WRONG_NUMBER + WRONG_SUBJECT + WRONG_ARTICLE)
def test_wrong_claims_fail_with_bge(bge, lang, sent):
    chk = _check(sent, bge, lang)
    assert not chk.ok, (chk.reasons, chk.support)


# ---------------------------------------------------------------- xuất PDF/DOCX: cùng cách tách nguồn
def test_export_split_matches_answer_markers():
    from apps.api.exports import split_sources

    final = {"answer": "A [1]. B [2][1].", "cited": [1, 2],
             "sources": [{"n": i, "citation": f"Điều {i}"} for i in (1, 2, 3, 4)]}
    cited, related = split_sources(final)
    assert [s["n"] for s in cited] == [1, 2] and [s["n"] for s in related] == [3, 4]
    # câu trả lời cũ (chưa đánh số lại, "cited" chỉ gồm câu đã kiểm chứng): vẫn lấy theo [n] trong văn bản
    legacy = {"answer": "A [3]. B [2].", "cited": [3], "sources": final["sources"]}
    cited, related = split_sources(legacy)
    assert [s["n"] for s in cited] == [3, 2] and [s["n"] for s in related] == [1, 4]


# ---------------------------------------------------------------- toàn luồng: đánh số lại ở backend
async def test_pipeline_renumbers_sources_by_first_citation(corpus):
    from core.conversation.memory import ConversationState
    from core.llm import QueryUnderstanding
    from tests.fakes import FakeLLM
    from tests.test_bilingual import mk

    u = QueryUnderstanding(standalone_question="thời hạn báo trước đơn phương chấm dứt hợp đồng lao động",
                           intent="legal", search_queries=["báo trước đơn phương chấm dứt hợp đồng lao động"])
    probe = [e async for e in mk(corpus, FakeLLM("x", u)).answer("q", ConversationState("p"), lang="vi")][-1]
    assert len(probe["sources"]) >= 2
    last = len(probe["sources"])
    answer = f"Nội dung thứ nhất có căn cứ [{last}]. Nội dung thứ hai có căn cứ [{last}][1]."
    events = [e async for e in mk(corpus, FakeLLM(answer, u)).answer("q", ConversationState("s"), lang="vi")]
    final = events[-1]
    assert "Nội dung thứ nhất có căn cứ [1]." in final["answer"] and "[1][2]" in final["answer"]
    assert [s["n"] for s in final["sources"]] == list(range(1, last + 1))
    assert final["sources"][0]["dieu_id"] == probe["sources"][last - 1]["dieu_id"]
    assert final["sources"][1]["dieu_id"] == probe["sources"][0]["dieu_id"]
    assert final["cited"] == [1, 2]
    assert any(e["type"] == "replace" and e["text"] == final["answer"] for e in events)
