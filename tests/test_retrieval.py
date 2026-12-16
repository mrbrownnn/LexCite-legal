from datetime import date

from core.models import Chunk, ScoredChunk
from core.retrieval.bm25 import BM25Index
from core.retrieval.dense import HashingEmbedder
from core.retrieval.fusion import rrf
from core.retrieval.lookup import find_direct_refs
from core.retrieval.rerank import LexicalReranker, rerank
from core.retrieval.search import HybridRetriever, SearchFilters


def _c(i: str) -> Chunk:
    return Chunk(i, i, "d", "d:D1", "t", "b", "c")


def test_rrf_merges_and_ranks():
    a = [ScoredChunk(_c("x"), 1), ScoredChunk(_c("y"), 1)]
    b = [ScoredChunk(_c("y"), 1), ScoredChunk(_c("z"), 1)]
    out = [s.chunk.chunk_id for s in rrf([a, b])]
    assert out[0] == "y" and set(out) == {"x", "y", "z"}


def test_bm25_finds_notice_period(corpus):
    idx = BM25Index(corpus.chunks.values())
    res = idx.search("báo trước 45 ngày hợp đồng không xác định thời hạn", 5)
    assert res[0].chunk.provision_id.startswith("45/2019/QH14:D35:K1")


def test_hybrid_filters_by_validity(corpus):
    r = HybridRetriever(corpus, HashingEmbedder())
    q = ["mức phí thử nghiệm mỗi lần"]
    before = r.search(q, SearchFilters(as_of=date(2092, 1, 1)))
    after = r.search(q, SearchFilters(as_of=date(2095, 1, 1)))
    assert any("100.000" in s.chunk.text for s in before)
    assert not any("100.000" in s.chunk.text for s in before if s.chunk.valid_to and s.chunk.valid_to <= date(2092, 1, 1))
    assert all(s.chunk.is_valid_at(date(2095, 1, 1)) for s in after)
    assert not any("100.000" in s.chunk.text for s in after)
    assert any("150.000" in s.chunk.text for s in after)


def test_hybrid_field_filter(corpus):
    r = HybridRetriever(corpus, HashingEmbedder())
    res = r.search(["người lao động"], SearchFilters(as_of=date(2026, 1, 1), legal_field="mau"))
    assert all(s.chunk.legal_field == "mau" for s in res)


def test_lookup_direct(corpus):
    refs = find_direct_refs("Điều 105 Bộ luật Lao động quy định gì?", corpus)
    assert [r.provision_id for r in refs] == ["45/2019/QH14:D105"]
    refs = find_direct_refs("khoản 1 Điều 35 BLLĐ", corpus)
    assert refs[0].provision_id == "45/2019/QH14:D35:K1"
    refs = find_direct_refs("điểm a khoản 2 Điều 35 của 45/2019/QH14", corpus)
    assert refs[0].provision_id == "45/2019/QH14:D35:K2:a"
    assert find_direct_refs("Điều 5 của luật không tồn tại", corpus) == []


def test_lexical_rerank_orders(corpus):
    cands = [ScoredChunk(c, 0) for c in corpus.chunks.values()]
    top = rerank(LexicalReranker(), "thời giờ làm việc bình thường không quá 08 giờ", cands, top_k=3)
    assert top[0].chunk.provision_id == "45/2019/QH14:D105:K1"
