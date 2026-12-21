"""Lịch sử sửa đổi của một điều khoản (cạnh SUA_DOI_BO_SUNG / THAY_THE / BAI_BO, bắc cầu).

Cùng ngữ nghĩa với `core.store.postgres.amendment_chain` (recursive CTE trên legal_edges) để API trả cùng kết
quả dù corpus nằm trong file hay Postgres: một cạnh tác động tới nút X nếu đích của nó là X, là điều khoản con
của X (sửa khoản 1 khi xem cả Điều) hoặc là tổ tiên của X (thay thế cả văn bản). Từ mỗi điều khoản sửa đổi tìm
tiếp các cạnh sửa đổi chính nó, tối đa max_depth bước.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from core.models import Edge, EdgeType

if TYPE_CHECKING:
    from core.corpus import Corpus

AMEND_TYPES = (EdgeType.SUA_DOI_BO_SUNG, EdgeType.THAY_THE, EdgeType.BAI_BO)


def _related(a: str, b: str) -> bool:
    return a == b or a.startswith(b + ":") or b.startswith(a + ":")


@dataclass(frozen=True)
class ChainEdge:
    edge: Edge
    depth: int


def amendment_chain_memory(edges: Iterable[Edge], provision_id: str, *, types: Iterable[EdgeType] = AMEND_TYPES,
                           max_depth: int = 10) -> list[ChainEdge]:
    """Như CTE Postgres nhưng trên danh sách cạnh trong bộ nhớ. Sắp theo (độ sâu, src, dst)."""
    wanted = set(types)
    amend = [e for e in dict.fromkeys(edges) if e.type in wanted and not e.dst.startswith("?")]
    best: dict[tuple[str, str, EdgeType], ChainEdge] = {}
    frontier = [provision_id]
    for depth in range(1, max_depth + 1):
        nxt: list[str] = []
        for e in amend:
            if any(_related(e.dst, node) for node in frontier):
                key = (e.src, e.dst, e.type)
                if key not in best:
                    best[key] = ChainEdge(e, depth)
                    nxt.append(e.src)
        if not nxt:
            break
        frontier = nxt
    return sorted(best.values(), key=lambda c: (c.depth, c.edge.src, c.edge.dst))


def describe_chain(corpus: Corpus, chain: Iterable[ChainEdge]) -> list[dict]:
    """Thêm thông tin hiển thị: trích dẫn và tên văn bản sửa đổi, ngày hiệu lực."""
    out = []
    for c in chain:
        e = c.edge
        src_doc = corpus.docs.get(e.src.split(":")[0])
        chunks = corpus.chunks_for_provision(e.src)
        out.append({
            "src": e.src, "dst": e.dst, "type": str(e.type), "depth": c.depth, "evidence": e.evidence,
            "confidence": e.confidence,
            "src_citation": chunks[0].citation if chunks and chunks[0].provision_id == e.src else "",
            "src_doc_id": src_doc.doc_id if src_doc else e.src.split(":")[0],
            "src_doc_title": src_doc.display_name if src_doc else "",
            "effective_date": src_doc.effective_date.isoformat() if src_doc and src_doc.effective_date else None,
        })
    return out
