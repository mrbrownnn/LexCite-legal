"""Chỉ số đánh giá."""
from __future__ import annotations

import statistics
from datetime import date

from core.models import ScoredChunk


def matches(retrieved_pid: str, relevant: str) -> bool:
    """Khớp nếu cùng điều khoản, hoặc một bên là cha của bên kia (Điều chứa Khoản, Khoản chứa Điểm)."""
    r = retrieved_pid.split("@")[0]
    return r == relevant or r.startswith(relevant + ":") or relevant.startswith(r + ":")


def recall_at_k(hits: list[ScoredChunk], relevant: list[str], k: int = 10) -> float:
    if not relevant:
        return 1.0
    top = [h.chunk.provision_id for h in hits[:k]]
    return sum(any(matches(p, rel) for p in top) for rel in relevant) / len(relevant)


def reciprocal_rank(hits: list[ScoredChunk], relevant: list[str]) -> float:
    for i, h in enumerate(hits, 1):
        if any(matches(h.chunk.provision_id, rel) for rel in relevant):
            return 1.0 / i
    return 0.0


def stale_count(hits: list[ScoredChunk], as_of: date, must_not: list[str] = ()) -> int:
    """Số chunk hết hiệu lực tại ngày áp dụng (hoặc thuộc danh sách cấm) lọt vào ngữ cảnh. Mục tiêu: 0."""
    return sum((not h.chunk.is_valid_at(as_of)) or any(matches(h.chunk.provision_id, m) for m in must_not)
               for h in hits)


def citation_pr(cited_pids: list[str], relevant: list[str]) -> tuple[float, float]:
    """Độ chính xác và độ phủ trích dẫn ở mức điều khoản."""
    if not cited_pids:
        return (0.0, 0.0 if relevant else 1.0)
    precision = sum(any(matches(c, r) for r in relevant) for c in cited_pids) / len(cited_pids) if relevant else 0.0
    recall = sum(any(matches(c, r) for c in cited_pids) for r in relevant) / len(relevant) if relevant else 1.0
    return precision, recall


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=100, method="inclusive")[int(p) - 1]


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
