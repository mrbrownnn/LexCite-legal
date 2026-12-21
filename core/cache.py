"""Semantic cache: câu hỏi gần như trùng (cosine rất cao, cùng mốc thời gian, cùng ngôn ngữ) trả lại kết quả cũ.

Hai bản cùng giao diện:
- `SemanticCache`: trong bộ nhớ một tiến trình (test, dev, eval). Phương thức đồng bộ.
- `PgSemanticCache`: bảng `semantic_cache` (pgvector, db/migrations/012_multi_replica.sql) dùng chung cho mọi
  replica API. Phương thức là coroutine; lỗi DB coi như trượt cache (không làm hỏng câu trả lời).

Phạm vi (`scope`): "public" cho câu trả lời chỉ dựa trên kho công khai; "org:<org_id>:<phiên bản>" khi có tài liệu
riêng của tổ chức — mục của tổ chức này không bao giờ trả cho tổ chức khác, và đổi tài liệu riêng (phiên bản khác)
làm mục cũ hết khớp. Mục bị xóa theo doc_id khi văn bản liên quan được cập nhật; `version` là phiên bản kho
công khai: mục ghi với phiên bản khác không được trả về.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass

import numpy as np

from core.retrieval.dense import Embedder

log = logging.getLogger(__name__)

PUBLIC_SCOPE = "public"


def scope_org(scope: str) -> str | None:
    """org_id trong scope "org:<uuid>:..." (None với kho công khai)."""
    if not scope.startswith("org:"):
        return None
    return str(uuid.UUID(scope.split(":", 2)[1]))


@dataclass
class CacheEntry:
    vec: np.ndarray
    as_of: str
    doc_ids: set[str]
    payload: dict
    created: float
    scope: str = PUBLIC_SCOPE
    version: str = ""


class SemanticCache:
    def __init__(self, embedder: Embedder, threshold: float = 0.97, ttl: float = 86400, max_items: int = 5000):
        self.embedder, self.threshold, self.ttl, self.max_items = embedder, threshold, ttl, max_items
        self.items: list[CacheEntry] = []
        self.version = ""

    def get(self, question: str, as_of: str, scope: str = PUBLIC_SCOPE) -> dict | None:
        if not self.items:
            return None
        try:
            q = self.embedder.embed([question])[0]
        except Exception as exc:  # noqa: BLE001 - cache không được làm hỏng câu trả lời
            log.warning("semantic cache: embed lỗi: %s", exc)
            return None
        now = time.time()
        best, best_sim = None, self.threshold
        for e in self.items:
            if (e.as_of != as_of or e.scope != scope or e.version != self.version
                    or now - e.created > self.ttl):
                continue
            sim = float(e.vec @ q)
            if sim >= best_sim:
                best, best_sim = e, sim
        return best.payload if best else None

    def put(self, question: str, as_of: str, doc_ids: set[str], payload: dict, scope: str = PUBLIC_SCOPE) -> None:
        vec = self.embedder.embed([question])[0]
        now = time.time()
        self.items = [e for e in self.items if now - e.created <= self.ttl]  # dọn mục hết hạn
        self.items.append(CacheEntry(vec, as_of, set(doc_ids), payload, now, scope, self.version))
        if len(self.items) > self.max_items:
            self.items = self.items[-self.max_items:]

    def invalidate_docs(self, doc_ids: set[str]) -> int:
        before = len(self.items)
        self.items = [e for e in self.items if not (e.doc_ids & doc_ids)]
        return before - len(self.items)

    def clear(self) -> int:
        n, self.items = len(self.items), []
        return n

    def set_version(self, version: str) -> None:
        self.version = version


class PgSemanticCache:
    """Semantic cache trên Postgres + pgvector, dùng chung giữa các replica.

    `pool`: asyncpg pool đã đăng ký codec vector (core.store.postgres.create_pool). Embedding của câu hỏi được đệm
    lên 1024 chiều (cột vector(1024)); tìm chính xác (không dùng chỉ mục ANN) trong nhóm cùng scope + mốc thời gian
    + phiên bản kho, nên số mục tối đa (`max_items`) cũng là giới hạn chi phí mỗi lần tra.
    """

    PRUNE_EVERY = 50

    def __init__(self, pool, embedder: Embedder, threshold: float = 0.97, ttl: float = 86400, max_items: int = 5000,
                 version: str = ""):
        from core.store.postgres import EMBED_DIM, PaddedEmbedder

        self.pool = pool
        self.embedder = PaddedEmbedder(embedder, EMBED_DIM) if getattr(embedder, "dim", EMBED_DIM) < EMBED_DIM \
            else embedder
        self.threshold, self.ttl, self.max_items, self.version = threshold, ttl, max_items, version
        self._puts = 0

    async def _embed(self, question: str) -> np.ndarray:
        import asyncio

        return (await asyncio.to_thread(self.embedder.embed, [question]))[0]

    @staticmethod
    async def _ctx(con, org: str | None, bypass: bool = False) -> None:
        await con.execute("SELECT set_config('app.org_id', $1, true), set_config('app.bypass_rls', $2, true)",
                          org or "", "on" if bypass else "off")

    async def get(self, question: str, as_of: str, scope: str = PUBLIC_SCOPE) -> dict | None:
        try:
            q = await self._embed(question)
            org = scope_org(scope)
            async with self.pool.acquire() as con, con.transaction():
                await self._ctx(con, org)
                row = await con.fetchrow(
                    "SELECT payload, 1 - (embedding <=> $1) AS sim FROM semantic_cache "
                    "WHERE scope = $2 AND cache_key = $3 AND corpus_version = $4 "
                    "AND org_id IS NOT DISTINCT FROM $5::uuid "
                    "AND created_at > now() - make_interval(secs => $6) "
                    "ORDER BY embedding <=> $1 LIMIT 1",
                    q, scope, as_of, self.version, org, float(self.ttl))
        except Exception as exc:  # noqa: BLE001 - lỗi cache = trượt cache
            log.warning("semantic cache (postgres): đọc lỗi: %s", exc)
            return None
        if row is None or float(row["sim"]) < self.threshold:
            return None
        payload = row["payload"]
        if isinstance(payload, str):
            import json

            payload = json.loads(payload)
        return payload

    async def put(self, question: str, as_of: str, doc_ids: set[str], payload: dict,
                  scope: str = PUBLIC_SCOPE) -> None:
        import json

        try:
            vec = await self._embed(question)
            org = scope_org(scope)
            data = json.dumps(payload, ensure_ascii=False, default=str)
            async with self.pool.acquire() as con, con.transaction():
                await self._ctx(con, org)
                await con.execute(
                    "INSERT INTO semantic_cache (scope, org_id, cache_key, corpus_version, embedding, doc_ids, payload) "
                    "VALUES ($1, $2::uuid, $3, $4, $5, $6::text[], $7::text::jsonb)",
                    scope, org, as_of, self.version, vec, sorted(doc_ids), data)
            self._puts += 1
            if self._puts % self.PRUNE_EVERY == 1:
                await self.prune()
        except Exception as exc:  # noqa: BLE001
            log.warning("semantic cache (postgres): ghi lỗi: %s", exc)

    async def prune(self) -> int:
        """Xóa mục hết hạn và mục cũ nhất vượt max_items (toàn bảng)."""
        async with self.pool.acquire() as con, con.transaction():
            await self._ctx(con, None, bypass=True)
            a = await con.execute("DELETE FROM semantic_cache WHERE created_at < now() - make_interval(secs => $1)",
                                  float(self.ttl))
            b = await con.execute("DELETE FROM semantic_cache WHERE id <= (SELECT id FROM semantic_cache "
                                  "ORDER BY id DESC OFFSET $1 LIMIT 1)", self.max_items)
        return int(a.split()[-1]) + int(b.split()[-1])

    async def invalidate_docs(self, doc_ids: set[str]) -> int:
        try:
            async with self.pool.acquire() as con, con.transaction():
                await self._ctx(con, None, bypass=True)
                res = await con.execute("DELETE FROM semantic_cache WHERE doc_ids && $1::text[]", sorted(doc_ids))
            return int(res.split()[-1])
        except Exception as exc:  # noqa: BLE001
            log.warning("semantic cache (postgres): xóa theo văn bản lỗi: %s", exc)
            return 0

    async def clear(self) -> int:
        """Xóa mục của kho công khai (mục của tổ chức đã gắn phiên bản tài liệu riêng và phiên bản kho)."""
        try:
            async with self.pool.acquire() as con, con.transaction():
                await self._ctx(con, None, bypass=True)
                res = await con.execute("DELETE FROM semantic_cache WHERE corpus_version <> $1 OR scope = $2",
                                        self.version, PUBLIC_SCOPE)
            return int(res.split()[-1])
        except Exception as exc:  # noqa: BLE001
            log.warning("semantic cache (postgres): xóa lỗi: %s", exc)
            return 0

    def set_version(self, version: str) -> None:
        self.version = version
