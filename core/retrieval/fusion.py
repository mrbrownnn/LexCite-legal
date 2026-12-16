"""Reciprocal Rank Fusion."""
from __future__ import annotations

from core.models import ScoredChunk


def rrf(result_lists: list[list[ScoredChunk]], *, k: int = 60, limit: int = 50,
        weights: list[float] | None = None) -> list[ScoredChunk]:
    scores: dict[str, float] = {}
    by_id: dict[str, ScoredChunk] = {}
    for li, results in enumerate(result_lists):
        w = weights[li] if weights else 1.0
        for rank, sc in enumerate(results):
            cid = sc.chunk.chunk_id
            scores[cid] = scores.get(cid, 0.0) + w / (k + rank + 1)
            by_id.setdefault(cid, sc)
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [ScoredChunk(by_id[cid].chunk, s, source="rrf") for cid, s in ranked]
