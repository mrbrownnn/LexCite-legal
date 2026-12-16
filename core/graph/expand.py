"""Mở rộng một bước bằng graph và xếp theo thứ bậc pháp lý."""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from core.models import EdgeType, ScoredChunk

if TYPE_CHECKING:
    from core.corpus import Corpus


def _dieu_of(pid: str) -> str:
    parts = pid.split("@")[0].split(":")
    return ":".join(parts[:2])


def expand_one_hop(
    corpus: Corpus,
    hits: list[ScoredChunk],
    as_of: date,
    *,
    max_extra: int = 5,
) -> list[ScoredChunk]:
    """Thêm điều khoản được dẫn chiếu và văn bản hướng dẫn trực tiếp của các hit.

    Điểm của chunk thêm vào = điểm hit gốc * hệ số, để reranker quyết định giữ hay bỏ.
    """
    seen = {h.chunk.chunk_id for h in hits}
    extra: list[ScoredChunk] = []

    def add(pid: str, score: float) -> None:
        for c in corpus.chunks_for_provision(pid, as_of):
            if c.chunk_id not in seen and len(extra) < max_extra:
                seen.add(c.chunk_id)
                extra.append(ScoredChunk(c, score, source="graph"))

    for h in hits:
        pid = h.chunk.provision_id
        # Dẫn chiếu đi ra từ khoản này (hoặc từ Điều chứa nó).
        for e in corpus.out_edges(pid, {EdgeType.DAN_CHIEU}) + corpus.out_edges(_dieu_of(pid), {EdgeType.DAN_CHIEU}):
            add(e.dst, h.score * 0.8)
        # Văn bản hướng dẫn chi tiết khoản / Điều này.
        for target in (pid, _dieu_of(pid)):
            for e in corpus.in_edges(target, {EdgeType.HUONG_DAN}):
                # src là cả văn bản hướng dẫn: lấy các chunk của nó có nhắc tới Điều đích.
                dieu_num = _dieu_of(pid).split(":D")[-1]
                for c in corpus.chunks_for_provision(e.src.split(":")[0], as_of):
                    if f"Điều {dieu_num}" in c.text and c.chunk_id not in seen and len(extra) < max_extra:
                        seen.add(c.chunk_id)
                        extra.append(ScoredChunk(c, h.score * 0.7, source="graph"))
        if len(extra) >= max_extra:
            break
    return hits + extra


def order_by_hierarchy(items: list[ScoredChunk]) -> list[ScoredChunk]:
    """Giữ thứ tự theo điểm, nhưng khi hai chunk gần điểm nhau thì Luật đứng trước Thông tư."""
    return sorted(items, key=lambda s: (-round(s.score, 1), s.chunk.rank, -s.score))
