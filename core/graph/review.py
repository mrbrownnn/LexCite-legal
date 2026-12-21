"""Áp quyết định duyệt tay (bảng legal_edge_reviews) lên graph trong bộ nhớ.

- Cạnh chưa chắc chắn được duyệt -> chuyển sang corpus.edges (dùng khi mở rộng graph, lịch sử sửa đổi...).
- Cạnh bị bác (chắc chắn hay không) -> bỏ khỏi cả hai danh sách.
Cạnh có đích chưa xác định ("?khoản 1 Điều 2 ...") không duyệt được ở đây (cần sửa đích; xem core/graph/llm_confirm.py).

Lưu ý: hiệu lực từng phiên bản điều khoản (core/graph/validity.py) tính lúc nạp kho; duyệt một cạnh sửa đổi chỉ
đổi phiên bản hiệu lực sau lần nạp kho kế tiếp.
"""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from core.models import Edge

if TYPE_CHECKING:
    from core.corpus import Corpus

EdgeKey = tuple[str, str, str]


def edge_key(e: Edge) -> EdgeKey:
    return (e.src, e.dst, str(e.type))


def reviewable(e: Edge) -> bool:
    return not e.dst.startswith("?")


def apply_edge_reviews(corpus: Corpus, decisions: dict[EdgeKey, bool]) -> dict[str, int]:
    """decisions: (src, dst, type) -> verified. Trả về số cạnh đã duyệt / bỏ."""
    if not decisions:
        return {"approved": 0, "rejected": 0}
    approved, kept_uncertain = [], []
    for e in corpus.uncertain_edges:
        v = decisions.get(edge_key(e))
        if v is True and reviewable(e):
            approved.append(replace(e, confidence=1.0, method="review"))
        elif v is not False:
            kept_uncertain.append(e)
    edges = [e for e in corpus.edges if decisions.get(edge_key(e)) is not False]
    rejected = len(corpus.edges) - len(edges) + len(corpus.uncertain_edges) - len(kept_uncertain) - len(approved)
    have = {edge_key(e) for e in edges}
    corpus.edges = edges + [e for e in approved if edge_key(e) not in have]
    corpus.uncertain_edges = kept_uncertain
    corpus._index_edges()
    return {"approved": len(approved), "rejected": rejected}


async def load_edge_reviews(conn) -> dict[EdgeKey, bool]:
    rows = await conn.fetch("SELECT src, dst, type, verified FROM legal_edge_reviews")
    return {(r["src"], r["dst"], r["type"]): r["verified"] for r in rows}
