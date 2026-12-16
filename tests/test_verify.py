import random

import pytest

from core.conversation.suggest import split_answer_and_suggestions
from core.generation.verify_citations import (
    mark_unverified,
    parse_citations,
    quotes_in,
    split_sentences,
    verify,
)
from core.retrieval.rerank import LexicalReranker

SOURCES = [
    ("Điều 35. 1. Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước "
     "a) Ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn;"),
    "Điều 105. 1. Thời giờ làm việc bình thường không quá 08 giờ trong 01 ngày và không quá 48 giờ trong 01 tuần.",
]


def test_split_keeps_citation_with_sentence():
    s = split_sentences("Bạn phải báo trước 45 ngày [1]. Thời giờ làm việc không quá 08 giờ [2].")
    assert s == ["Bạn phải báo trước 45 ngày [1].", "Thời giờ làm việc không quá 08 giờ [2]."]
    s = split_sentences("Phải báo trước 45 ngày. [1] Làm việc tối đa 08 giờ [2].")
    assert s[0].endswith("[1]")


def test_verify_ok():
    ans = ("Bạn phải báo trước ít nhất 45 ngày nếu làm việc theo hợp đồng không xác định thời hạn [1]. "
           "Thời giờ làm việc bình thường “không quá 08 giờ trong 01 ngày” [2].")
    r = verify(ans, SOURCES, LexicalReranker(), support_threshold=0.1)
    assert r.fail_ratio == 0 and r.cited_indices == {1, 2}


def test_verify_catches_bad_ref_quote_and_uncited():
    ans = ("Bạn phải báo trước 60 ngày [3]. "
           "Luật ghi “không quá 10 giờ trong 01 ngày” [2]. "
           "Người lao động được nghỉ 20 ngày phép mỗi năm.")
    r = verify(ans, SOURCES, None)
    reasons = [s.reasons for s in r.sentences]
    assert any("invalid_ref" in x[0] for x in reasons if x)
    assert ["quote_mismatch"] in reasons
    assert ["uncited"] in reasons
    assert r.fail_ratio == 1.0
    assert "⚠️" in mark_unverified(ans, r)


def test_verify_low_support():
    ans = "Mức phạt hành chính là 50 triệu đồng [1]."
    r = verify(ans, SOURCES, LexicalReranker(), support_threshold=0.2)
    assert r.failed and "low_support" in r.failed[0].reasons


def test_question_and_disclaimer_exempt():
    r = verify("Bạn đang ký loại hợp đồng nào?", SOURCES, None)
    assert r.fail_ratio == 0


def test_split_suggestions():
    a, s = split_answer_and_suggestions("Trả lời [1].\n### GỢI Ý\n- Câu một?\n- Câu hai?\n")
    assert a == "Trả lời [1]." and s == ["Câu một?", "Câu hai?"]


# ---------------------------------------------------------------------------- tách câu tiếng Việt
FRAGMENTS = [
    "Công ty có trụ sở tại TP. Hồ Chí Minh phải đăng ký thay đổi",
    "Doanh nghiệp ở Tp. Hà Nội được hưởng ưu đãi",
    "Mức phạt từ 1.000.000 đồng đến 3.000.000 đồng",
    "Theo Điều 3. Phạm vi điều chỉnh thì luật áp dụng cho mọi người lao động",
    "Các khoản phụ cấp, trợ cấp v.v. đều tính vào tiền lương",
    "Tỷ lệ đóng là 8,5% hoặc 10.5% tùy trường hợp",
    "Người lao động được nghỉ 12 ngày phép mỗi năm",
    "Luật ghi “Người sử dụng lao động phải báo trước. Trừ trường hợp quy định tại khoản 2” rất rõ",
    'Văn bản viết "thời hạn báo trước. Ít nhất 30 ngày" cho hợp đồng xác định thời hạn',
    "Ông Nguyễn V. A là người đại diện theo pháp luật",
]
CITES = ["[1]", "[2]", "[1][3]", "[1, 3]", "[2-3]"]


@pytest.mark.parametrize("seed", range(25))
def test_split_roundtrip_random(seed):
    rng = random.Random(seed)
    sents = [f"{rng.choice(FRAGMENTS)} {rng.choice(CITES)}." for _ in range(rng.randint(1, 6))]
    assert split_sentences(" ".join(sents)) == sents


@pytest.mark.parametrize("seed", range(10))
def test_split_citation_after_period_stays_with_sentence(seed):
    rng = random.Random(seed)
    sents = [f"{rng.choice(FRAGMENTS)}. {rng.choice(CITES)}" for _ in range(rng.randint(2, 4))]
    assert split_sentences(" ".join(sents)) == sents


def test_split_list_items_and_headers():
    text = ("Bạn được nghỉ trong các trường hợp sau [1]:\n- a) Kết hôn: nghỉ 03 ngày [1].\n"
            "- b) Con đẻ kết hôn: nghỉ 01 ngày [1].\n### GỢI Ý\n1. Nghỉ phép năm thế nào?")
    s = split_sentences(text)
    assert s[1] == "- a) Kết hôn: nghỉ 03 ngày [1]." and s[2].startswith("- b)")
    assert all("GỢI Ý" not in x for x in s)


def test_split_question_and_exclamation():
    assert split_sentences("Bạn ký hợp đồng loại nào? Mình sẽ trả lời cụ thể hơn!") == [
        "Bạn ký hợp đồng loại nào?", "Mình sẽ trả lời cụ thể hơn!"]


def test_parse_citations_forms():
    assert parse_citations("x [1][3].") == [1, 3]
    assert parse_citations("x [1, 3].") == [1, 3]
    assert parse_citations("x [1; 2] [2].") == [1, 2]
    assert parse_citations("x [2-4].") == [2, 3, 4]
    assert parse_citations("x [2–3].") == [2, 3]
    assert parse_citations("không có") == []


def test_quotes_straight_curly_and_guillemets():
    s = 'A “không quá 08 giờ trong 01 ngày” và "không quá 48 giờ trong 01 tuần" và «ít nhất 45 ngày nếu»'
    assert quotes_in(s) == ["không quá 08 giờ trong 01 ngày", "không quá 48 giờ trong 01 tuần", "ít nhất 45 ngày nếu"]


def test_verify_multi_citation_forms_and_straight_quotes():
    ans = ('Thời giờ làm việc "không quá 08 giờ trong 01 ngày" [2]. '
           "Bạn phải báo trước ít nhất 45 ngày và làm không quá 08 giờ một ngày [1, 2].")
    r = verify(ans, SOURCES, None)
    assert r.fail_ratio == 0 and r.cited_indices == {1, 2}
    bad = verify('Luật ghi "không quá 10 giờ trong 01 ngày" [1][2].', SOURCES, None)
    assert bad.failed and "quote_mismatch" in bad.failed[0].reasons


@pytest.mark.parametrize("sent", [
    "Bạn đang làm việc theo loại hợp đồng nào?",
    "Lưu ý: mức phạt có thể thay đổi theo từng thời kỳ.",
    "Thông tin tham khảo, không thay thế tư vấn pháp lý.",
    "Chào bạn, mình có thể giúp gì về quy định lao động?",
    "Mình chưa tìm thấy căn cứ cho phần mức bồi thường trong các nguồn hiện có.",
    "Nếu bạn cho mình biết loại hợp đồng, mình sẽ trả lời chính xác hơn về thời hạn.",
])
def test_exempt_sentences(sent):
    assert verify(sent, SOURCES, None).fail_ratio == 0


def test_uncited_legal_sentence_starting_with_ban_is_flagged():
    r = verify("Bạn phải báo trước ít nhất 45 ngày khi nghỉ việc.", SOURCES, None)
    assert r.failed and r.failed[0].reasons == ["uncited"]
