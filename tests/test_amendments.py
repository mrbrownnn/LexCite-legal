"""C2: lịch sử sửa đổi trong bộ nhớ (cùng ngữ nghĩa CTE core.store.postgres.amendment_chain)."""
from core.graph.amendments import amendment_chain_memory, describe_chain
from core.models import Edge, EdgeType

BASE, AMEND = "01/2090/QH99", "02/2094/QH99"


def test_chain_on_fixture(corpus):
    chain = amendment_chain_memory(corpus.edges, f"{BASE}:D2:K1")
    assert [(c.edge.src, c.edge.dst, c.depth) for c in chain] == [(f"{AMEND}:D1:K1", f"{BASE}:D2:K1", 1)]
    # Xem cả Điều -> thấy sửa đổi khoản con; Điều bị bãi bỏ
    assert any(c.edge.dst == f"{BASE}:D2:K1" for c in amendment_chain_memory(corpus.edges, f"{BASE}:D2"))
    assert [c.edge.type for c in amendment_chain_memory(corpus.edges, f"{BASE}:D3")] == [EdgeType.BAI_BO]
    assert amendment_chain_memory(corpus.edges, "45/2019/QH14:D35:K1") == []
    items = describe_chain(corpus, amendment_chain_memory(corpus.edges, f"{BASE}:D2:K1"))
    assert items[0]["type"] == "SUA_DOI_BO_SUNG" and items[0]["src_doc_id"] == AMEND and items[0]["src_doc_title"]


def test_transitive_and_whole_document():
    edges = [
        Edge("B:D1:K1", "A:D2:K1", EdgeType.SUA_DOI_BO_SUNG),
        Edge("C:D1", "B:D1", EdgeType.SUA_DOI_BO_SUNG),      # văn bản sửa đổi bị sửa tiếp (tác động Điều cha)
        Edge("D", "A", EdgeType.THAY_THE),                     # thay thế cả văn bản (tổ tiên)
        Edge("E:D1", "?tên Điều", EdgeType.SUA_DOI_BO_SUNG),  # đích chưa xác định: bỏ
        Edge("F:D1", "A:D2:K1", EdgeType.DAN_CHIEU),           # không phải cạnh sửa đổi
    ]
    chain = amendment_chain_memory(edges, "A:D2:K1")
    assert [(c.edge.src, c.depth) for c in chain] == [("B:D1:K1", 1), ("D", 1), ("C:D1", 2)]
    assert len(amendment_chain_memory(edges, "A:D2:K1", max_depth=1)) == 2
    # vòng lặp không treo
    loop = [Edge("X:D1", "Y:D1", EdgeType.SUA_DOI_BO_SUNG), Edge("Y:D1", "X:D1", EdgeType.SUA_DOI_BO_SUNG)]
    assert len(amendment_chain_memory(loop, "Y:D1")) == 2
