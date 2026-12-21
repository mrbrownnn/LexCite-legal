"""C3: áp quyết định duyệt tay lên graph trong bộ nhớ."""
from core.graph.review import apply_edge_reviews, edge_key
from core.models import Edge, EdgeType


def test_apply_edge_reviews(corpus):
    unsure = Edge("02/2094/QH99:D1:K1", "01/2090/QH99:D4", EdgeType.SUA_DOI_BO_SUNG, confidence=0.4)
    unresolved = Edge("02/2094/QH99:D1:K2", "?tên Điều", EdgeType.SUA_DOI_BO_SUNG, confidence=0.3)
    pending = Edge("03/2091/NĐ-CP", "01/2090/QH99:D9", EdgeType.HUONG_DAN, confidence=0.6)
    corpus.uncertain_edges = [unsure, unresolved, pending]
    wrong = next(e for e in corpus.edges if e.type == EdgeType.DAN_CHIEU)
    n_edges = len(corpus.edges)
    out = apply_edge_reviews(corpus, {edge_key(unsure): True, edge_key(unresolved): True, edge_key(wrong): False})
    assert out == {"approved": 1, "rejected": 1}
    approved = [e for e in corpus.edges if edge_key(e) == edge_key(unsure)]
    assert approved and approved[0].method == "review" and approved[0].confidence == 1.0
    assert wrong not in corpus.edges and len(corpus.edges) == n_edges
    assert corpus.uncertain_edges == [unresolved, pending]  # chưa xác định đích: không duyệt được
    assert approved[0] in corpus.in_edges("01/2090/QH99:D4")  # chỉ mục graph đã cập nhật
    assert apply_edge_reviews(corpus, {}) == {"approved": 0, "rejected": 0}
