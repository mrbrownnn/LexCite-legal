"""Job cập nhật hằng ngày: tải lại -> nạp lại -> dựng lại graph + hiệu lực -> Postgres -> báo thay đổi.

    python -m core.ingest.update_job [--manifest data/manifest.jsonl] [--corpus data/corpus.json]
                                     [--no-crawl] [--confirm-edges] [--dry-run]

Các bước:
 1. Tải lại HTML theo manifest (core/ingest/crawl.py, tôn trọng robots.txt, có giãn cách, ETag).
 2. Dựng lại TOÀN BỘ corpus (hiệu lực là quan hệ chéo giữa văn bản: một văn bản sửa đổi mới có thể
    làm thay đổi chunk của văn bản cũ, nên không nạp từng phần).
 3. So với corpus trước (data/corpus.json): văn bản thêm/bỏ/đổi, điều khoản thay đổi.
 4. Ghi corpus.json mới; nếu có DATABASE_URL: nạp Postgres (idempotent, chỉ embed chunk đổi), xóa văn bản bị gỡ.
 5. Nếu có REDIS_URL và có thay đổi: SADD doc_id vào `corpus:changed` (TTL 7 ngày) và PUBLISH lên
    `corpus:reload` JSON {"doc_ids": [...], "provision_ids": [...], "at": "..."}; API nghe kênh này để
    nạp lại corpus và xóa semantic cache theo doc_id (SemanticCache.invalidate_docs).
 6. In tóm tắt. Mã thoát 0 khi thành công (kể cả không có thay đổi).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.corpus import Corpus
from core.models import Chunk

log = logging.getLogger("ingest.update_job")

CHANGED_KEY = "corpus:changed"
RELOAD_CHANNEL = "corpus:reload"
CHANGED_TTL_S = 7 * 86400


@dataclass
class CorpusDiff:
    added_docs: list[str] = field(default_factory=list)
    removed_docs: list[str] = field(default_factory=list)
    changed_docs: list[str] = field(default_factory=list)      # mọi doc_id bị ảnh hưởng (gồm văn bản sửa đổi)
    changed_provisions: list[str] = field(default_factory=list)
    added_chunks: int = 0
    removed_chunks: int = 0
    modified_chunks: int = 0
    edges_added: int = 0
    edges_removed: int = 0

    @property
    def empty(self) -> bool:
        return not (self.added_docs or self.removed_docs or self.changed_docs or self.changed_provisions
                    or self.edges_added or self.edges_removed)


def _chunk_sig(c: Chunk) -> tuple:
    return (c.text, c.breadcrumb, c.citation, c.valid_from, c.valid_to, tuple(c.amended_by), c.source_doc_id,
            c.legal_field, c.kind)


def _doc_sig(d) -> tuple:
    x = asdict(d)
    return tuple(sorted((k, str(v)) for k, v in x.items()))


def diff_corpora(old: Corpus | None, new: Corpus) -> CorpusDiff:
    old = old or Corpus()
    d = CorpusDiff()
    d.added_docs = sorted(set(new.docs) - set(old.docs))
    d.removed_docs = sorted(set(old.docs) - set(new.docs))
    docs: set[str] = set(d.added_docs) | set(d.removed_docs)
    docs |= {k for k in set(new.docs) & set(old.docs) if _doc_sig(new.docs[k]) != _doc_sig(old.docs[k])}

    provs: set[str] = set()

    def touch(c: Chunk) -> None:
        provs.add(c.provision_id)
        docs.add(c.doc_id)
        if c.source_doc_id:
            docs.add(c.source_doc_id)

    for cid in set(new.chunks) - set(old.chunks):
        d.added_chunks += 1
        touch(new.chunks[cid])
    for cid in set(old.chunks) - set(new.chunks):
        d.removed_chunks += 1
        touch(old.chunks[cid])
    for cid in set(new.chunks) & set(old.chunks):
        if _chunk_sig(new.chunks[cid]) != _chunk_sig(old.chunks[cid]):
            d.modified_chunks += 1
            touch(new.chunks[cid])
            touch(old.chunks[cid])
    for k in set(new.articles) | set(old.articles):
        if new.articles.get(k) != old.articles.get(k):
            docs.add(k.split(":")[0])

    old_e = {(e.src, e.dst, e.type) for e in old.edges}
    new_e = {(e.src, e.dst, e.type) for e in new.edges}
    d.edges_added, d.edges_removed = len(new_e - old_e), len(old_e - new_e)
    for src, dst, _ in new_e ^ old_e:
        docs.add(src.split(":")[0])
        if dst.split(":")[0] in new.docs or dst.split(":")[0] in old.docs:
            docs.add(dst.split(":")[0])

    d.changed_docs = sorted(docs)
    d.changed_provisions = sorted(provs)
    return d


def notify_redis(diff: CorpusDiff, redis_client: Any) -> int:
    """Ghi doc_id thay đổi vào `corpus:changed` và phát `corpus:reload`. Trả về số subscriber nhận được."""
    if diff.empty:
        return 0
    if diff.changed_docs:
        redis_client.sadd(CHANGED_KEY, *diff.changed_docs)
        redis_client.expire(CHANGED_KEY, CHANGED_TTL_S)
    msg = json.dumps({"doc_ids": diff.changed_docs, "provision_ids": diff.changed_provisions,
                      "removed_docs": diff.removed_docs, "at": datetime.now(UTC).isoformat(timespec="seconds")},
                     ensure_ascii=False)
    return int(redis_client.publish(RELOAD_CHANNEL, msg) or 0)


def summary(diff: CorpusDiff, new: Corpus) -> str:
    lines = [
        (f"Corpus: {len(new.docs)} văn bản, {len(new.chunks)} chunk, {len(new.edges)} cạnh "
        f"({len(new.uncertain_edges)} cạnh chờ xác nhận)"),
        f"Văn bản mới: {', '.join(diff.added_docs) or '-'}",
        f"Văn bản bị gỡ: {', '.join(diff.removed_docs) or '-'}",
        f"Văn bản bị ảnh hưởng: {', '.join(diff.changed_docs) or '-'}",
        (f"Chunk: +{diff.added_chunks} / -{diff.removed_chunks} / ~{diff.modified_chunks}; "
        f"cạnh: +{diff.edges_added} / -{diff.edges_removed}"),
        f"Điều khoản thay đổi ({len(diff.changed_provisions)}): "
        + (", ".join(diff.changed_provisions[:20]) + (" ..." if len(diff.changed_provisions) > 20 else "") or "-"),
    ]
    return "\n".join(lines)


def run(manifest: Path, corpus_path: Path, *, crawl: bool = True, confirm: bool = False, dry_run: bool = False,
        database_url: str = "", redis_url: str = "") -> CorpusDiff:
    from core.ingest.cli import build_corpus

    old = Corpus.load(corpus_path) if corpus_path.exists() else None
    if crawl:
        from core.ingest.crawl import Crawler, crawl_manifest

        res = crawl_manifest(manifest, Crawler())
        log.info("crawl: %d file, %d thay đổi", len(res), sum(r.changed for r in res))
    new = build_corpus(manifest)
    if confirm:
        from core.graph.llm_confirm import confirm_edges

        confirm_edges(new)
    diff = diff_corpora(old, new)
    print(summary(diff, new))
    if dry_run:
        return diff
    corpus_path.parent.mkdir(parents=True, exist_ok=True)
    new.save(corpus_path)
    if database_url:
        from core.store.postgres import delete_documents, load_corpus_to_postgres

        async def pg():
            stats = await load_corpus_to_postgres(new, database_url)
            removed = await delete_documents(database_url, diff.removed_docs)
            return stats, removed

        stats, removed = asyncio.run(pg())
        print(f"Postgres: {stats}, xóa {removed} văn bản")
    if redis_url and not diff.empty:
        import redis

        r = redis.Redis.from_url(redis_url)
        try:
            n = notify_redis(diff, r)
        finally:
            r.close()
        print(f"Redis: đã báo {RELOAD_CHANNEL} ({n} subscriber)")
    return diff


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="data/manifest.jsonl", type=Path)
    ap.add_argument("--corpus", default=os.getenv("CORPUS_PATH", "data/corpus.json"), type=Path)
    ap.add_argument("--no-crawl", action="store_true", help="bỏ qua bước tải lại (dùng file đã có)")
    ap.add_argument("--confirm-edges", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="chỉ in thay đổi, không ghi gì")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run(args.manifest, args.corpus, crawl=not args.no_crawl, confirm=args.confirm_edges, dry_run=args.dry_run,
        database_url=os.getenv("DATABASE_URL", ""), redis_url=os.getenv("REDIS_URL", ""))


if __name__ == "__main__":
    main()
