from datetime import date

from core.graph.expand import expand_one_hop
from core.graph.validity import amended_content
from core.models import EdgeType, ScoredChunk

BASE, AMEND, DECREE = "01/2090/QH99", "02/2094/QH99", "03/2091/NĐ-CP"


def edges_of(corpus, t):
    return {(e.src, e.dst) for e in corpus.edges if e.type == t}


def test_dan_chieu(corpus):
    dc = edges_of(corpus, EdgeType.DAN_CHIEU)
    assert ("45/2019/QH14:D35:K2:a", "45/2019/QH14:D29") in dc
    assert ("45/2019/QH14:D35:K2:b", "45/2019/QH14:D97:K4") in dc
    assert (f"{BASE}:D3", f"{BASE}:D2") in dc


def test_sua_doi_bai_bo(corpus):
    assert (f"{AMEND}:D1:K1", f"{BASE}:D2:K1") in edges_of(corpus, EdgeType.SUA_DOI_BO_SUNG)
    assert (f"{AMEND}:D1:K2", f"{BASE}:D3") in edges_of(corpus, EdgeType.BAI_BO)


def test_huong_dan_and_thay_the(corpus):
    assert (DECREE, f"{BASE}:D2:K2") in edges_of(corpus, EdgeType.HUONG_DAN)
    assert (DECREE, "09/2080/NĐ-CP") in edges_of(corpus, EdgeType.THAY_THE)
    assert ("45/2019/QH14", "10/2012/QH13") in edges_of(corpus, EdgeType.THAY_THE)


def test_dinh_nghia(corpus):
    assert ("45/2019/QH14:D3:K1", "term:người lao động") in edges_of(corpus, EdgeType.DINH_NGHIA)


def test_amended_content():
    assert amended_content("1. Sửa đổi khoản 1 Điều 2 như sau:\n“1. Mới.”") == "1. Mới."


def test_validity_versions(corpus):
    before, after = date(2092, 1, 1), date(2095, 1, 1)
    old = corpus.chunks_for_provision(f"{BASE}:D2:K1", before)
    new = corpus.chunks_for_provision(f"{BASE}:D2:K1", after)
    assert len(old) == 1 and "100.000" in old[0].text
    assert len(new) == 1 and "150.000" in new[0].text
    assert new[0].source_doc_id == AMEND
    assert "được sửa đổi, bổ sung bởi" in new[0].citation
    # Điều 3 bị bãi bỏ từ 01/7/2094
    assert corpus.chunks_for_provision(f"{BASE}:D3", before)
    assert not corpus.chunks_for_provision(f"{BASE}:D3", after)
    # khoản không bị sửa vẫn còn
    assert corpus.chunks_for_provision(f"{BASE}:D2:K2", after)


def test_expand_adds_reference_and_guidance(corpus):
    as_of = date(2092, 1, 1)
    hit = corpus.chunks[f"{BASE}:D2:K2"]
    out = expand_one_hop(corpus, [ScoredChunk(hit, 1.0)], as_of)
    ids = {s.chunk.chunk_id for s in out}
    assert f"{DECREE}:D2" in ids or f"{DECREE}:D1" in ids

    hit3 = corpus.chunks[f"{BASE}:D3"]
    ids3 = {s.chunk.chunk_id for s in expand_one_hop(corpus, [ScoredChunk(hit3, 1.0)], as_of)}
    assert f"{BASE}:D2:K1" in ids3
