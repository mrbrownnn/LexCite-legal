"""C1: kéo khoản định nghĩa (cạnh DINH_NGHIA) khi câu hỏi nhắc thuật ngữ của văn bản đã tìm thấy."""
from core.graph.expand import expand_definitions
from core.models import ScoredChunk

BLLD = "45/2019/QH14"


def hit(corpus, pid, today, score=0.9):
    return ScoredChunk(corpus.chunks_for_provision(pid, today)[0], score, source="rerank")


def test_pulls_defining_clause(corpus, today):
    hits = [hit(corpus, f"{BLLD}:D35:K1", today)]
    extra = expand_definitions(corpus, "Người sử dụng lao động có được đơn phương chấm dứt không?", hits, today)
    pids = [e.chunk.provision_id for e in extra]
    assert f"{BLLD}:D3:K2" in pids
    assert all(e.source == "definition" and e.score < 0.9 for e in extra)


def test_longer_term_shadows_shorter(corpus, today):
    hits = [hit(corpus, f"{BLLD}:D35:K1", today)]
    extra = expand_definitions(corpus, "người sử dụng lao động", hits, today, max_extra=5)
    # "người lao động" không xuất hiện độc lập trong câu hỏi -> không kéo D3:K1
    assert [e.chunk.provision_id for e in extra] == [f"{BLLD}:D3:K2"]


def test_bounded_deduped_and_scoped(corpus, today):
    k2 = hit(corpus, f"{BLLD}:D3:K2", today)
    hits = [hit(corpus, f"{BLLD}:D35:K1", today), k2]
    q = "người lao động và người sử dụng lao động"
    extra = expand_definitions(corpus, q, hits, today, max_extra=5)
    assert k2.chunk.chunk_id not in {e.chunk.chunk_id for e in extra}
    assert len(expand_definitions(corpus, q, hits[:1], today, max_extra=1)) == 1
    assert expand_definitions(corpus, q, hits, today, max_extra=0) == []
    # văn bản khác (không định nghĩa thuật ngữ này) -> không kéo gì
    other = [ScoredChunk(c, 0.9) for c in corpus.chunks.values() if c.doc_id == "01/2090/QH99"][:1]
    assert expand_definitions(corpus, q, other, today) == []
    assert expand_definitions(corpus, "thời giờ làm việc", hits, today) == []


async def test_pipeline_appends_definitions_after_rerank(corpus, today):
    from core.pipeline import RAGConfig, RAGPipeline
    from core.retrieval.dense import HashingEmbedder
    from core.retrieval.rerank import LexicalReranker
    from core.retrieval.search import HybridRetriever

    q = "Người sử dụng lao động phải thông báo thời giờ làm việc thế nào?"  # top 3: Điều 105, Điều 35
    ret = HybridRetriever(corpus, HashingEmbedder())
    off = RAGPipeline(corpus, ret, None, LexicalReranker(), RAGConfig(use_lookup=False, top_k=3))
    on = RAGPipeline(corpus, ret, None, LexicalReranker(), RAGConfig(use_lookup=False, top_k=3, use_definitions=True))
    base, t_off = await off.retrieve([q], today)
    hits, t_on = await on.retrieve([q], today)
    assert [h.chunk.chunk_id for h in hits[: len(base)]] == [h.chunk.chunk_id for h in base]  # không đẩy hit nào ra
    added = hits[len(base):]
    assert 0 < len(added) <= 2 and all(h.source == "definition" for h in added)
    assert f"{BLLD}:D3:K2" in {h.chunk.provision_id for h in added}
    assert all(h.score <= min(b.score for b in base) for h in added)
    assert t_on.top_score == t_off.top_score

