from datetime import date

from core.cache import SemanticCache
from core.conversation.memory import ConversationState
from core.llm import QueryUnderstanding
from core.pipeline import RAGConfig, RAGPipeline
from core.retrieval.dense import HashingEmbedder
from core.retrieval.rerank import LexicalReranker
from core.retrieval.search import HybridRetriever
from tests.fakes import FakeLLM

GOOD = ("Bạn phải báo trước ít nhất 45 ngày nếu làm việc theo hợp đồng lao động không xác định thời hạn [1].\n"
        "### GỢI Ý\n- Thời giờ làm việc bình thường là bao nhiêu giờ?\n- Giá vé máy bay Tết?\n")


def mk(corpus, llm, **cfg):
    return RAGPipeline(corpus, HybridRetriever(corpus, HashingEmbedder()), llm, LexicalReranker(),
                       RAGConfig(min_rerank_score=0.05, support_threshold=0.1, suggest_threshold=0.2, **cfg))


async def run(p, q, state, today=date(2026, 12, 16)):
    return [e async for e in p.answer(q, state, today=today)]


def U(q, **kw):
    return QueryUnderstanding(standalone_question=q, intent=kw.pop("intent", "legal"),
                              search_queries=kw.pop("search_queries", [q]), **kw)


async def test_full_flow(corpus):
    q = "Nghỉ việc với hợp đồng không xác định thời hạn thì phải báo trước bao nhiêu ngày?"
    llm = FakeLLM(GOOD, U(q, search_queries=["thời hạn báo trước đơn phương chấm dứt hợp đồng lao động"]))
    events = await run(mk(corpus, llm), q, ConversationState("s"))
    types = [e["type"] for e in events]
    assert types[0] == "understanding" and "sources" in types and types[-1] == "final"
    assert types.index("sources") < types.index("token")  # bảng nguồn hiện trước khi model viết xong
    streamed = "".join(e["text"] for e in events if e["type"] == "token")
    assert "### GỢI Ý" not in streamed and "45 ngày" in streamed
    final = events[-1]
    assert final["status"] == "ok", final["verification"]
    assert final["sources"][0]["dieu_id"] == "45/2019/QH14:D35"
    assert "Điều 35" in final["sources"][0]["article_text"]  # model thấy cả Điều
    assert final["suggestions"] == ["Thời giờ làm việc bình thường là bao nhiêu giờ?"]
    assert [u["purpose"] for u in final["usage"]] == ["understand", "answer"]
    assert "<nguon so=\"1\"" in llm.last_answer_input


async def test_wrong_guessed_field_does_not_hide_the_right_article(corpus, monkeypatch):
    """Model đoán nhầm lĩnh vực có thật trong kho: câu trả lời vẫn dựa trên đúng Điều, không bị từ chối."""
    q = "Nghỉ việc với hợp đồng không xác định thời hạn thì phải báo trước bao nhiêu ngày?"
    for c in corpus.chunks.values():  # lĩnh vực đoán nhầm cũng có điều khoản đang hiệu lực
        if c.dieu_id != "45/2019/QH14:D35":
            monkeypatch.setattr(c, "legal_field", "khac")
    llm = FakeLLM(GOOD, U(q, search_queries=["thời hạn báo trước đơn phương chấm dứt hợp đồng lao động"], legal_field="khac"))
    final = (await run(mk(corpus, llm), q, ConversationState("s")))[-1]
    assert final["status"] == "ok" and final["sources"][0]["dieu_id"] == "45/2019/QH14:D35"


async def test_cache_hit_keeps_event_order(corpus):
    """Câu trả lời từ semantic cache vẫn phát sources -> token -> final (client mở bảng nguồn nhờ `sources`)."""
    q = "Nghỉ việc với hợp đồng không xác định thời hạn thì phải báo trước bao nhiêu ngày?"
    llm = FakeLLM(GOOD, U(q, search_queries=["thời hạn báo trước đơn phương chấm dứt hợp đồng lao động"]))
    p = RAGPipeline(corpus, HybridRetriever(corpus, HashingEmbedder()), llm, LexicalReranker(),
                    RAGConfig(min_rerank_score=0.05, support_threshold=0.1, suggest_threshold=0.2),
                    cache=SemanticCache(HashingEmbedder()))
    first = await run(p, q, ConversationState("a"))
    assert first[-1]["status"] == "ok" and not first[-1].get("cached")
    events = await run(p, q, ConversationState("b"))
    types = [e["type"] for e in events]
    assert events[-1]["cached"] is True and "answer" not in llm.calls[2:]
    assert types == ["understanding", "sources", "token", "final"]
    assert events[1]["sources"] == first[-1]["sources"]
    assert events[2]["text"] == first[-1]["answer"]


async def test_no_basis(corpus):
    q = "Thủ tục đăng ký kết hôn với người nước ngoài?"
    llm = FakeLLM(GOOD, U(q))
    p = mk(corpus, llm)
    p.cfg.min_rerank_score = 0.6
    final = (await run(p, q, ConversationState("s")))[-1]
    assert final["status"] == "no_basis" and "answer" not in llm.calls


async def test_greeting_skips_llm(corpus):
    llm = FakeLLM(GOOD)
    final = (await run(mk(corpus, llm), "xin chào", ConversationState("s")))[-1]
    assert final["status"] == "greeting" and llm.calls == []


async def test_direct_lookup(corpus):
    q = "Điều 105 Bộ luật Lao động quy định gì?"
    llm = FakeLLM("Thời giờ làm việc bình thường không quá 08 giờ trong 01 ngày [1].", U(q))
    events = await run(mk(corpus, llm), q, ConversationState("s"))
    final = events[-1]
    assert final["trace"]["direct"] == ["45/2019/QH14:D105"]
    assert final["sources"][0]["dieu_id"] == "45/2019/QH14:D105"


async def test_validity_as_of_past(corpus):
    q = "Mức phí thử nghiệm là bao nhiêu?"
    llm = FakeLLM("Mức phí thử nghiệm là 150.000 đồng mỗi lần [1].", U(q))
    final = (await run(mk(corpus, llm), q, ConversationState("s"), today=date(2095, 1, 1)))[-1]
    texts = " ".join(s["article_text"] for s in final["sources"])
    assert "150.000" in texts and "100.000" not in texts
    assert "sửa đổi" in final["sources"][0]["article_text"]


async def test_fallback_regenerates(corpus):
    q = "Phải báo trước bao nhiêu ngày khi nghỉ việc?"
    bad = "Bạn phải báo trước 90 ngày [5]. Người lao động được nghỉ 20 ngày phép mỗi năm."
    llm = FakeLLM(bad, U(q, search_queries=["báo trước đơn phương chấm dứt hợp đồng lao động"]),
                  fallback_answer="Bạn phải báo trước ít nhất 45 ngày nếu làm việc theo hợp đồng lao động "
                                  "không xác định thời hạn [1].")
    events = await run(mk(corpus, llm), q, ConversationState("s"))
    assert "answer_fallback" in llm.calls
    assert any(e["type"] == "replace" for e in events)
    assert events[-1]["status"] == "regenerated"


async def test_follow_up_uses_state(corpus):
    state = ConversationState("s")
    q1 = "Hợp đồng không xác định thời hạn nghỉ việc báo trước bao lâu?"
    p = mk(corpus, FakeLLM(GOOD, U(q1, user_facts=["hợp đồng không xác định thời hạn"])))
    await run(p, q1, state)
    assert state.active_provisions and state.user_facts == ["hợp đồng không xác định thời hạn"]
    q2 = "Thế còn hợp đồng 12 tháng?"
    llm2 = FakeLLM("Ít nhất 30 ngày nếu hợp đồng có thời hạn từ 12 tháng đến 36 tháng [1].",
                   U("Hợp đồng xác định thời hạn 12 tháng thì phải báo trước bao lâu khi nghỉ việc?",
                     intent="follow_up", missing_info=["x"], clarify_question="Bạn là người lao động phải không?",
                     clarify_options=["Đúng", "Không"]))
    p.llm = llm2
    final = (await run(p, q2, state))[-1]
    assert "<hoi_lai>" in llm2.last_answer_input
    assert final["clarify"]["options"] == ["Đúng", "Không"]
    assert "hợp đồng không xác định thời hạn" in llm2.last_answer_input  # dữ kiện cũ được mang theo


def test_merge_citations_same_article():
    from core.pipeline import _merge_citations
    assert _merge_citations(["Khoản 2 Điều 35 Bộ luật Lao động số 45/2019/QH14",
                             "Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14"]) == \
        "Khoản 1, 2 Điều 35 Bộ luật Lao động số 45/2019/QH14"
    assert _merge_citations(["Điểm a Khoản 1 Điều 35 X số 1", "Khoản 2 Điều 35 X số 1"]) == \
        "Điều 35 X số 1 (điểm a khoản 1; khoản 2)"
    assert _merge_citations(["Khoản 1 Điều 3 A", "Khoản 1 Điều 4 A"]) == "Khoản 1 Điều 3 A; Khoản 1 Điều 4 A"
