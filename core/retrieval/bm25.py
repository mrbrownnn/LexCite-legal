"""BM25 trong bộ nhớ trên văn bản đã tách từ (dev/eval). Production dùng Postgres (core/store/postgres.py)."""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterable

from core.models import Chunk, ScoredChunk
from core.text.normalize import word_tokenize


class BM25Index:
    def __init__(self, chunks: Iterable[Chunk], *, k1: float = 1.5, b: float = 0.75,
                 tokenize: Callable[[str], list[str]] = word_tokenize,
                 doc_text: Callable[[Chunk], str] | None = None):
        self.k1, self.b, self.tokenize = k1, b, tokenize
        self.chunks: list[Chunk] = list(chunks)
        self.tf: list[Counter] = []
        self.len: list[int] = []
        df: Counter = Counter()
        for c in self.chunks:
            toks = tokenize(doc_text(c) if doc_text else c.embed_text)
            tf = Counter(toks)
            self.tf.append(tf)
            self.len.append(len(toks))
            df.update(tf.keys())
        n = len(self.chunks) or 1
        self.avgdl = sum(self.len) / n if self.len else 0.0
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 30, filter_fn: Callable[[Chunk], bool] | None = None) -> list[ScoredChunk]:
        q = [t for t in self.tokenize(query) if t in self.idf]
        if not q:
            return []
        scores: list[tuple[float, int]] = []
        for i, tf in enumerate(self.tf):
            if filter_fn and not filter_fn(self.chunks[i]):
                continue
            s = 0.0
            dl = self.len[i]
            for t in q:
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
            if s > 0:
                scores.append((s, i))
        scores.sort(reverse=True)
        return [ScoredChunk(self.chunks[i], s, source="bm25") for s, i in scores[:k]]
