"""Embedding và tìm kiếm vector.

- TEIEmbedder: gọi Text Embeddings Inference tự host (ví dụ BAAI/bge-m3).
- HashingEmbedder: embedding giả lập theo n-gram, chỉ để chạy test và eval
  offline khi chưa bật TEI. Không dùng cho production.
"""
from __future__ import annotations

import hashlib
import itertools
from collections.abc import Callable, Iterable
from typing import Protocol

import httpx
import numpy as np

from core.models import Chunk, ScoredChunk
from core.text.normalize import simple_tokenize


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> np.ndarray: ...


class TEIEmbedder:
    """Client cho HuggingFace Text Embeddings Inference: POST /embed."""

    def __init__(self, base_url: str, dim: int = 1024, batch_size: int = 32, timeout: float = 60.0):
        self.base_url, self.dim, self.batch_size = base_url.rstrip("/"), dim, batch_size
        self._client = httpx.Client(timeout=timeout)

    def embed(self, texts: list[str]) -> np.ndarray:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            r = self._client.post(f"{self.base_url}/embed",
                                  json={"inputs": texts[i:i + self.batch_size], "normalize": True, "truncate": True})
            r.raise_for_status()
            out.extend(r.json())
        return np.asarray(out, dtype=np.float32)


class HashingEmbedder:
    """Embedding băm âm tiết + bigram. Chỉ dùng cho test/eval offline."""

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        toks = simple_tokenize(text)
        grams = toks + [f"{a}_{b}" for a, b in itertools.pairwise(toks)]
        for g in grams:
            h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "little")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), dtype=np.float32)


class DenseIndex:
    def __init__(self, chunks: Iterable[Chunk], embedder: Embedder):
        self.chunks = list(chunks)
        self.embedder = embedder
        self.matrix = embedder.embed([c.embed_text for c in self.chunks]) if self.chunks else np.zeros((0, embedder.dim))

    def search(self, query: str, k: int = 30, filter_fn: Callable[[Chunk], bool] | None = None) -> list[ScoredChunk]:
        if not self.chunks:
            return []
        q = self.embedder.embed([query])[0]
        sims = self.matrix @ q
        order = np.argsort(-sims)
        out: list[ScoredChunk] = []
        for i in order:
            c = self.chunks[int(i)]
            if filter_fn and not filter_fn(c):
                continue
            out.append(ScoredChunk(c, float(sims[i]), source="dense"))
            if len(out) >= k:
                break
        return out
