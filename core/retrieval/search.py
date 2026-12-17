"""Tìm kiếm kết hợp trên Corpus: BM25 + vector -> RRF, có lọc hiệu lực và lĩnh vực."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from core.corpus import Corpus
from core.models import Chunk, ScoredChunk
from core.retrieval.bm25 import BM25Index
from core.retrieval.dense import DenseIndex, Embedder
from core.retrieval.fusion import rrf
from core.retrieval.synonyms import SPELLING_VARIANTS, expand_query
from core.telemetry import stage
from core.text.normalize import word_tokenize

_LEADING_ZERO = re.compile(r"^0+(?=\d)")


def bm25_tokenize(text: str) -> list[str]:
    """Tách từ cho BM25 + gộp biến thể: chính tả (hàng/hằng) và số có số 0 đầu ("01 tháng" = "1 tháng")."""
    return [_LEADING_ZERO.sub("", SPELLING_VARIANTS.get(t, t)) for t in word_tokenize(text)]


def _dieu_title(c: Chunk) -> str:
    """Tiêu đề Điều lấy từ breadcrumb ("... › Điều 35 Quyền đơn phương ... › Khoản 1")."""
    for part in c.breadcrumb.split(" › "):
        if part.startswith("Điều "):
            return part
    return ""


@dataclass
class SearchFilters:
    as_of: date
    legal_field: str = ""
    doc_ids: tuple[str, ...] = ()

    def __call__(self, c: Chunk) -> bool:
        if not c.is_valid_at(self.as_of):
            return False
        if self.legal_field and c.legal_field and c.legal_field != self.legal_field:
            return False
        return not (self.doc_ids and c.doc_id not in self.doc_ids)


class HybridRetriever:
    """title_boost: số lần lặp thêm tiêu đề Điều trong văn bản BM25; expand: mở rộng truy vấn BM25 bằng
    bảng cách nói đời thường -> thuật ngữ (core/retrieval/synonyms.py); variants: gộp biến thể chính tả
    (hàng/hằng) và số 0 đầu (01/1)."""

    def __init__(self, corpus: Corpus, embedder: Embedder | None, *, title_boost: int = 0, expand: bool = True,
                 variants: bool = False, bm25_weight: float = 1.0):
        chunks = list(corpus.chunks.values())
        self.expand, self.bm25_weight = expand, bm25_weight
        self.bm25 = BM25Index(chunks, tokenize=bm25_tokenize if variants else word_tokenize,
                              doc_text=(lambda c: " ".join([_dieu_title(c)] * title_boost + [c.embed_text]))
                              if title_boost else None)
        self.dense = DenseIndex(chunks, embedder) if embedder else None

    def search(self, queries: list[str], filters: SearchFilters, *, k_each: int = 30,
               use_bm25: bool = True, use_dense: bool = True, limit: int = 50) -> list[ScoredChunk]:
        lists: list[tuple[list[ScoredChunk], float]] = []
        for q in queries:
            if use_bm25:
                with stage("bm25", k=k_each):
                    lists.append((self.bm25.search(expand_query(q) if self.expand else q, k_each, filters),
                                  self.bm25_weight))
            if use_dense and self.dense is not None:
                with stage("dense", k=k_each):
                    lists.append((self.dense.search(q, k_each, filters), 1.0))
        lists = [(l, w) for l, w in lists if l]
        if not lists:
            return []
        if len(lists) == 1:
            return lists[0][0][:limit]
        with stage("fusion", lists=len(lists)):
            return rrf([l for l, _ in lists], limit=limit, weights=[w for _, w in lists])
