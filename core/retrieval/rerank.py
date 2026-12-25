"""Reranker cross-encoder (bge-reranker-v2-m3 qua TEI) — dùng cả cho bước kiểm chứng trích dẫn."""
from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from typing import Protocol

import httpx

from core.models import Chunk, ScoredChunk
from core.text.normalize import simple_tokenize


class Reranker(Protocol):
    """`cross_lingual` (thuộc tính tùy chọn, mặc định True): điểm có nghĩa khi truy vấn và văn bản khác ngôn ngữ."""

    def score(self, query: str, texts: list[str]) -> list[float]: ...


class TEIReranker:
    """POST /rerank của Text Embeddings Inference. Điểm trả về trong [0, 1] (sigmoid)."""

    cross_lingual = True  # bge-reranker-v2-m3

    def __init__(self, base_url: str, timeout: float = 60.0, batch_size: int = 64):
        self.base_url, self.batch_size = base_url.rstrip("/"), batch_size
        self._client = httpx.Client(timeout=timeout)

    def score(self, query: str, texts: list[str]) -> list[float]:
        scores = [0.0] * len(texts)
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            r = self._client.post(f"{self.base_url}/rerank",
                                  json={"query": query, "texts": batch, "truncate": True, "raw_scores": False})
            r.raise_for_status()
            for item in r.json():
                scores[start + item["index"]] = float(item["score"])
        return scores


class LexicalReranker:
    """Reranker giả lập theo độ phủ từ khóa, chỉ dùng cho test/eval offline.

    Không so được câu tiếng Anh với nguồn tiếng Việt (chỉ khớp chữ số và vài thuật ngữ dịch): cross_lingual=False
    để bước kiểm chứng không dùng điểm này cho câu trả lời tiếng Anh.
    """

    cross_lingual = False

    def score(self, query: str, texts: list[str]) -> list[float]:
        q = set(simple_tokenize(query))
        qb = {f"{a}_{b}" for a, b in zip(simple_tokenize(query), simple_tokenize(query)[1:])}
        out = []
        for t in texts:
            toks = simple_tokenize(t)
            ts, tb = set(toks), {f"{a}_{b}" for a, b in itertools.pairwise(toks)}
            uni = len(q & ts) / (len(q) or 1)
            bi = len(qb & tb) / (len(qb) or 1)
            out.append(0.4 * uni + 0.6 * bi)
        return out


# Cụm chỉ thời điểm: hiệu lực đã được lọc theo ngày áp dụng, cross-encoder không cần (và hay bị nhiễu bởi) chúng.
_TIME_RE = re.compile(r"\b(?:(?:vào |trong |từ |tính đến )?năm \d{4}|hiện nay|hiện hành|hiện tại|bây giờ)\b,?\s*",
                      re.IGNORECASE)


def strip_time(query: str) -> str:
    out = _TIME_RE.sub("", query).strip()
    return out[:1].upper() + out[1:] if out else query


def short_text(c: Chunk) -> str:
    """Tên văn bản + tiêu đề Điều + nội dung (bỏ Chương/Mục trong breadcrumb)."""
    parts = c.breadcrumb.split(" › ")
    keep = [parts[0]] + [p for p in parts[1:] if p.startswith(("Điều ", "Khoản ", "Điểm "))] if parts else []
    return f"{' › '.join(keep)}\n{c.search_text}"


def rerank(reranker: Reranker, query: str, candidates: list[ScoredChunk], top_k: int = 8, *,
           text_fn: Callable[[Chunk], str] | None = None) -> list[ScoredChunk]:
    if not candidates:
        return []
    scores = reranker.score(query, [(text_fn or (lambda c: c.embed_text))(c.chunk) for c in candidates])
    ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)[:top_k]
    return [ScoredChunk(c.chunk, s, source="rerank") for c, s in ranked]
