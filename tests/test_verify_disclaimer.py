"""Câu miễn trừ cố định không bị chấm là "nguồn không hỗ trợ" dù model gắn [n] vào."""
from core.generation.verify_citations import verify
from core.retrieval.rerank import LexicalReranker

SRC = ["Điều 35. Người lao động phải báo trước ít nhất 45 ngày nếu làm việc theo hợp đồng không xác định thời hạn."]


def test_cited_english_disclaimer_is_exempt():
    ans = ("You must give at least 45 days' notice [1]. "
           "This answer is based on Vietnamese legal texts, and the English wording is an unofficial explanation [1].")
    res = verify(ans, SRC, LexicalReranker(), lang="en", support_threshold=0.0)
    disclaimer = res.sentences[-1]
    assert disclaimer.ok and disclaimer.citations == []
    assert len(res.checked) == 1


def test_cited_vietnamese_disclaimer_is_exempt():
    ans = "Người lao động phải báo trước 45 ngày [1]. Đây là thông tin tham khảo, không thay thế tư vấn pháp lý [1]."
    res = verify(ans, SRC, LexicalReranker(), support_threshold=0.0)
    assert res.sentences[-1].citations == [] and res.fail_ratio == 0


def test_no_basis_sentence_with_exception_still_checked():
    ans = "I found no legal basis for a shorter notice period except the cases in the sources [1]."
    res = verify(ans, SRC, LexicalReranker(), lang="en")
    assert res.sentences[0].citations == [1]
