"""Semantic cache: câu hỏi gần như trùng (cosine rất cao, cùng mốc thời gian) trả lại kết quả cũ.

Xóa theo doc_id khi văn bản liên quan được cập nhật. Bản trong bộ nhớ đủ cho một
tiến trình; nhiều replica thì chuyển sang bảng pgvector hoặc Redis.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from core.retrieval.dense import Embedder


@dataclass
class CacheEntry:
    vec: np.ndarray
    as_of: str
    doc_ids: set[str]
    payload: dict
    created: float


class SemanticCache:
    def __init__(self, embedder: Embedder, threshold: float = 0.97, ttl: float = 86400, max_items: int = 5000):
        self.embedder, self.threshold, self.ttl, self.max_items = embedder, threshold, ttl, max_items
        self.items: list[CacheEntry] = []

    def get(self, question: str, as_of: str) -> dict | None:
        if not self.items:
            return None
        q = self.embedder.embed([question])[0]
        now = time.time()
        best, best_sim = None, self.threshold
        for e in self.items:
            if e.as_of != as_of or now - e.created > self.ttl:
                continue
            sim = float(e.vec @ q)
            if sim >= best_sim:
                best, best_sim = e, sim
        return best.payload if best else None

    def put(self, question: str, as_of: str, doc_ids: set[str], payload: dict) -> None:
        vec = self.embedder.embed([question])[0]
        now = time.time()
        self.items = [e for e in self.items if now - e.created <= self.ttl]  # dọn mục hết hạn
        self.items.append(CacheEntry(vec, as_of, set(doc_ids), payload, now))
        if len(self.items) > self.max_items:
            self.items = self.items[-self.max_items:]

    def invalidate_docs(self, doc_ids: set[str]) -> int:
        before = len(self.items)
        self.items = [e for e in self.items if not (e.doc_ids & doc_ids)]
        return before - len(self.items)
