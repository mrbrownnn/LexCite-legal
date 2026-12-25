"""Tập cạnh nhỏ đọc từ kho graph cho một câu hỏi, cùng giao diện out_edges / in_edges / edges với Corpus."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from core.models import Edge, EdgeType


def dieu_of(pid: str) -> str:
    """Id của Điều chứa điều khoản."""
    return ":".join(pid.split("@")[0].split(":")[:2])


class EdgeView:
    def __init__(self, edges: Iterable[Edge]):
        self.edges = list(edges)
        self._out: dict[str, list[Edge]] = defaultdict(list)
        self._in: dict[str, list[Edge]] = defaultdict(list)
        for e in self.edges:
            self._out[e.src].append(e)
            self._in[e.dst].append(e)

    def out_edges(self, node_id: str, types: set[EdgeType] | None = None) -> list[Edge]:
        return [e for e in self._out.get(node_id, []) if not types or e.type in types]

    def in_edges(self, node_id: str, types: set[EdgeType] | None = None) -> list[Edge]:
        return [e for e in self._in.get(node_id, []) if not types or e.type in types]
