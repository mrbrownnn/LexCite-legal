"""Nạp một corpus JSON (dựng bởi core.ingest.cli / update_job) vào Postgres (nội dung) và Neo4j (graph) — nguồn dữ liệu của production.

    python -m scripts.load_corpus --corpus data/corpus.real.json
    make load-corpus CORPUS=data/corpus.real.json           # cùng lệnh, DATABASE_URL mặc định compose dev

Idempotent, chạy lại bao nhiêu lần cũng được:
  1. áp dụng migration (bỏ qua bằng --no-migrate);
  2. so corpus mới với kho công khai đang có trong Postgres (diff theo văn bản / điều khoản / cạnh);
  3. upsert văn bản, chunk, toàn văn Điều vào Postgres; chỉ embed chunk mới hoặc đổi nội dung (--reembed: tất cả);
     rồi đồng bộ graph sang Neo4j (NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD), chỉ ghi văn bản có graph thay đổi;
  4. xóa văn bản công khai không còn trong corpus (tắt bằng --no-prune);
  5. có REDIS_URL và có thay đổi: phát `corpus:reload` để API đang chạy nạp lại và xóa cache (tắt bằng --no-notify).

An toàn: từ chối nạp corpus có ít hơn --min-docs văn bản, hoặc làm mất hơn --max-removed-ratio số văn bản đang có
(corpus dựng hỏng vì lỗi mạng sẽ không xóa sạch production). Ghi đè bằng --force.

Embedding theo EMBEDDER: `tei` (TEI_EMBED_URL, production), `st` (bge-m3 trong tiến trình), `hashing` (chỉ dev/CI).
Phải dùng CÙNG embedder với API; đổi embedder thì chạy lại với --reembed.
In ra một dòng JSON thống kê; mã thoát 0 khi thành công, 1 khi bị chặn bởi kiểm tra an toàn.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from copy import copy
from dataclasses import asdict
from pathlib import Path

from core.corpus import Corpus
from core.store.neo4j_graph import Neo4jGraph

log = logging.getLogger("load_corpus")


class UnsafeLoad(RuntimeError):
    pass


def safety_check(old: Corpus, new: Corpus, *, min_docs: int, max_removed_ratio: float, prune: bool) -> None:
    if len(new.docs) < min_docs:
        raise UnsafeLoad(f"corpus chỉ có {len(new.docs)} văn bản (< --min-docs {min_docs})")
    if prune and old.docs:
        removed = len(set(old.docs) - set(new.docs))
        if removed / len(old.docs) > max_removed_ratio:
            raise UnsafeLoad(f"sẽ xóa {removed}/{len(old.docs)} văn bản đang có (> {max_removed_ratio:.0%}); "
                             "kiểm tra corpus hoặc dùng --force")


async def _load_and_close(corpus: Corpus, dsn: str, graph: Neo4jGraph, **kw) -> dict:
    try:
        return await load(corpus, dsn, graph, **kw)
    finally:
        await graph.close()


async def load(corpus: Corpus, dsn: str, graph: Neo4jGraph, *, settings=None, prune: bool = True, reembed: bool = False,
               migrate: bool = True, min_docs: int = 1, max_removed_ratio: float = 0.2, force: bool = False,
               embedder=None) -> dict:
    """Nạp `corpus` vào Postgres `dsn` và Neo4j `graph`. Trả về thống kê + diff so với kho trước đó."""
    from core.graph.review import apply_edge_reviews, load_edge_reviews
    from core.ingest.update_job import diff_corpora
    from core.store.postgres import (
        create_pool,
        delete_documents,
        load_corpus_from_postgres,
        load_corpus_to_postgres,
    )

    if migrate:
        from apps.api.migrate import migrate as run_migrations

        applied = await run_migrations(dsn)
        if applied:
            log.info("migration: %s", ", ".join(applied))
    pool = await create_pool(dsn, max_size=2)
    try:
        old = await load_corpus_from_postgres(pool)
        if not await graph.ping():      # kiểm tra trước khi ghi Postgres, tránh nạp nửa chừng
            raise RuntimeError("không kết nối được Neo4j (NEO4J_URI)")
        old.edges, old.uncertain_edges = await graph.all_edges()
        if not force:
            safety_check(old, corpus, min_docs=min_docs, max_removed_ratio=max_removed_ratio, prune=prune)
        async with pool.acquire() as con:
            reviews = await load_edge_reviews(con)
        # Graph đang có đã mang quyết định duyệt; áp lên bản sao của corpus mới để diff không báo thay đổi giả.
        reviewed = copy(corpus)
        apply_edge_reviews(reviewed, reviews)
        diff = diff_corpora(old, reviewed)
        if not prune:
            diff.removed_docs = []
        stats = await load_corpus_to_postgres(corpus, settings if settings is not None else dsn, pool=pool,
                                              reembed=reembed, embedder=embedder)
        stats["removed_documents"] = await delete_documents(dsn, diff.removed_docs, pool=pool) if prune else 0
        async with pool.acquire() as con, con.transaction():
            await con.execute("SELECT set_config('app.bypass_rls', 'on', true)")
            counts = await con.fetchrow(
                "SELECT (SELECT count(*) FROM legal_documents WHERE org_id IS NULL) AS documents, "
                "(SELECT count(*) FROM legal_chunks WHERE org_id IS NULL) AS chunks, "
                "(SELECT count(*) FROM legal_chunks WHERE org_id IS NULL AND embedding IS NULL) AS missing_embeddings")
        stats["graph"] = await graph.sync(corpus, reviews=reviews, prune=prune)
    finally:
        await pool.close()
    return {"loaded": stats, "totals": dict(counts), "diff": {**asdict(diff), "empty": diff.empty},
            "_diff": diff}


def notify(diff, redis_url: str) -> int:
    from core.ingest.update_job import notify_redis

    if not redis_url or diff.empty:
        return 0
    import redis

    r = redis.Redis.from_url(redis_url)
    try:
        return notify_redis(diff, r)
    except redis.RedisError as exc:  # dữ liệu đã nạp; API sẽ thấy khi khởi động lại
        log.warning("không phát được corpus:reload (%s): khởi động lại api để nạp corpus mới", exc)
        return 0
    finally:
        r.close()


def _settings():
    """Settings của API (đọc .env) để chọn cùng embedder; thiếu apps/ thì đọc thẳng biến môi trường."""
    try:
        from apps.api.settings import get_settings

        return get_settings()
    except ImportError:  # pragma: no cover
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--corpus", type=Path, default=Path(os.getenv("CORPUS_PATH", "data/corpus.real.json")))
    ap.add_argument("--no-prune", dest="prune", action="store_false", help="không xóa văn bản không còn trong corpus")
    ap.add_argument("--reembed", action="store_true", help="embed lại mọi chunk (sau khi đổi embedder)")
    ap.add_argument("--no-migrate", dest="migrate", action="store_false")
    ap.add_argument("--no-notify", dest="notify", action="store_false", help="không phát corpus:reload qua Redis")
    ap.add_argument("--min-docs", type=int, default=int(os.getenv("LOAD_MIN_DOCS", "1")))
    ap.add_argument("--max-removed-ratio", type=float, default=float(os.getenv("LOAD_MAX_REMOVED_RATIO", "0.2")))
    ap.add_argument("--force", action="store_true", help="bỏ qua kiểm tra an toàn")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if not args.corpus.exists():
        print(f"không thấy corpus {args.corpus}", file=sys.stderr)
        return 1
    settings = _settings()
    dsn = os.getenv("DATABASE_URL") or (settings.DATABASE_URL if settings is not None else "")
    if not dsn:
        print("thiếu DATABASE_URL", file=sys.stderr)
        return 1
    corpus = Corpus.load(args.corpus)
    log.info("corpus %s: %d văn bản, %d chunk, %d cạnh", args.corpus, len(corpus.docs), len(corpus.chunks),
             len(corpus.edges))
    try:
        out = asyncio.run(_load_and_close(corpus, dsn, Neo4jGraph.from_env(settings), settings=settings, prune=args.prune, reembed=args.reembed,
                               migrate=args.migrate, min_docs=args.min_docs,
                               max_removed_ratio=args.max_removed_ratio, force=args.force))
    except UnsafeLoad as exc:
        print(f"DỪNG: {exc}", file=sys.stderr)
        return 1
    diff = out.pop("_diff")
    redis_url = os.getenv("REDIS_URL") or (settings.REDIS_URL if settings is not None else "")
    out["notified"] = notify(diff, redis_url) if args.notify else 0
    d = out["diff"]
    out["diff"] = {k: (len(v) if isinstance(v, list) else v) for k, v in d.items()}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
