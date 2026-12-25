"""Mở rộng một bước bằng graph và xếp theo thứ bậc pháp lý."""
from __future__ import annotations

import re
from datetime import date
from typing import TYPE_CHECKING

from core.graph.view import EdgeView, dieu_of
from core.models import EdgeType, ScoredChunk
from core.text.normalize import fold_for_match

if TYPE_CHECKING:
    from core.corpus import Corpus


def expand_one_hop(
    corpus: Corpus,
    hits: list[ScoredChunk],
    as_of: date,
    *,
    max_extra: int = 5,
    graph: EdgeView | None = None,
) -> list[ScoredChunk]:
    """Thêm điều khoản được dẫn chiếu và văn bản hướng dẫn trực tiếp của các hit.

    Điểm của chunk thêm vào = điểm hit gốc * hệ số, để reranker quyết định giữ hay bỏ.
    graph: cạnh đọc từ Neo4j; None = cạnh trong corpus (kho từ file, test).
    """
    g = graph if graph is not None else corpus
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
        for e in g.out_edges(pid, {EdgeType.DAN_CHIEU}) + g.out_edges(dieu_of(pid), {EdgeType.DAN_CHIEU}):
            add(e.dst, h.score * 0.8)
        # Văn bản hướng dẫn chi tiết khoản / Điều này.
        for target in (pid, dieu_of(pid)):
            for e in g.in_edges(target, {EdgeType.HUONG_DAN}):
                # src là cả văn bản hướng dẫn: lấy các chunk của nó có nhắc tới Điều đích.
                dieu_num = dieu_of(pid).split(":D")[-1]
                for c in corpus.chunks_for_provision(e.src.split(":")[0], as_of):
                    if f"Điều {dieu_num}" in c.text and c.chunk_id not in seen and len(extra) < max_extra:
                        seen.add(c.chunk_id)
                        extra.append(ScoredChunk(c, h.score * 0.7, source="graph"))
        if len(extra) >= max_extra:
            break
    return hits + extra


MIN_TERM_CHARS = 4  # bỏ thuật ngữ quá ngắn ("thuế", "giá"...): khớp gần như mọi câu hỏi


def _term_index(corpus: Corpus | EdgeView) -> dict[str, list[tuple[str, str]]]:
    """doc_id -> [(thuật ngữ đã fold, điều khoản định nghĩa)], thuật ngữ dài trước. Cache trên corpus."""
    cached = getattr(corpus, "_definitions_cache", None)
    if cached is not None and cached[0] is corpus.edges and cached[2] == len(corpus.edges):
        return cached[1]
    idx: dict[str, list[tuple[str, str]]] = {}
    for e in dict.fromkeys(corpus.edges):
        if e.type != EdgeType.DINH_NGHIA or not e.dst.startswith("term:"):
            continue
        term = fold_for_match(e.dst[5:])
        if len(term) >= MIN_TERM_CHARS:
            idx.setdefault(e.src.split(":")[0], []).append((term, e.src))
    for terms in idx.values():
        terms.sort(key=lambda t: (-len(t[0]), t[1]))
    corpus._definitions_cache = (corpus.edges, idx, len(corpus.edges))
    return idx


def expand_definitions(
    corpus: Corpus,
    question: str,
    hits: list[ScoredChunk],
    as_of: date,
    *,
    max_extra: int = 2,
    score_factor: float = 0.6,
    graph: EdgeView | None = None,
) -> list[ScoredChunk]:
    """Cạnh DINH_NGHIA lúc tìm kiếm: câu hỏi nhắc tới thuật ngữ được định nghĩa trong văn bản của một hit
    -> thêm khoản định nghĩa thuật ngữ đó (tối đa max_extra chunk, không trùng hit đã có).

    Chỉ xét văn bản của các hit (định nghĩa có phạm vi trong văn bản đó). Thuật ngữ dài khớp trước, và
    thuật ngữ nằm trong một thuật ngữ dài hơn đã khớp thì bỏ ("người lao động" trong "người lao động
    nước ngoài"). Trả về chỉ các chunk thêm vào; reranker quyết định giữ hay bỏ.
    """
    if max_extra <= 0 or not hits:
        return []
    q = fold_for_match(question)
    idx = _term_index(graph if graph is not None else corpus)
    seen = {h.chunk.chunk_id for h in hits}
    extra: list[ScoredChunk] = []
    doc_best: dict[str, float] = {}
    for h in hits:
        doc_best.setdefault(h.chunk.doc_id, h.score)
    for doc_id, best in doc_best.items():
        matched: list[str] = []
        for term, src in idx.get(doc_id, []):
            if any(term in m for m in matched):
                continue
            if not re.search(rf"(?<!\w){re.escape(term)}(?!\w)", q):
                continue
            matched.append(term)
            for c in corpus.chunks_for_provision(src, as_of):
                if c.chunk_id not in seen:
                    seen.add(c.chunk_id)
                    extra.append(ScoredChunk(c, best * score_factor, source="definition"))
                if len(extra) >= max_extra:
                    return extra
    return extra


def order_by_hierarchy(items: list[ScoredChunk]) -> list[ScoredChunk]:
    """Giữ thứ tự theo điểm, nhưng khi hai chunk gần điểm nhau thì Luật đứng trước Thông tư."""
    return sorted(items, key=lambda s: (-round(s.score, 1), s.chunk.rank, -s.score))
