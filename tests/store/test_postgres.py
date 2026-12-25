"""Test core/store/postgres.py trên Postgres + pgvector thật.

Khởi động container (cổng riêng, không đụng container của agent khác):
    docker run -d --name legal-infra-pg -e POSTGRES_PASSWORD=test -e POSTGRES_DB=legal_infra \
        -p 55433:5432 pgvector/pgvector:pg16
Hoặc đặt STORE_TEST_DATABASE_URL. Test tự bỏ qua nếu không kết nối được.
CẢNH BÁO: fixture xóa sạch schema public của database này trước khi chạy migration.
"""
from __future__ import annotations

import asyncio
import os
from datetime import date
from pathlib import Path

import pytest

from core.corpus import Corpus
from core.ingest.cli import build_corpus
from core.ingest.metadata import extract_metadata
from core.retrieval.search import SearchFilters
from core.store.postgres import (
    PgRetriever,
    create_pool,
    load_corpus_from_postgres,
    load_corpus_to_postgres,
    make_embedder,
)

asyncpg = pytest.importorskip("asyncpg")

ROOT = Path(__file__).resolve().parents[2]
DSN = os.getenv("STORE_TEST_DATABASE_URL", "postgresql://postgres:test@localhost:55433/legal_infra")
BASE, AMEND = "01/2090/QH99", "02/2094/QH99"

PRIVATE_TEXT = """QUY CHẾ NỘI BỘ
Số: 01/2025/QC-ACME
QUYẾT ĐỊNH
BAN HÀNH QUY CHẾ LÀM THÊM GIỜ CỦA CÔNG TY ACME
Điều 1. Thời giờ làm thêm
1. Nhân viên Công ty Acme làm thêm không quá 15 giờ mỗi tuần theo quy chế nội bộ zebraquokka.
Điều 2. Hiệu lực
Quy chế này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2025.
"""


async def _apply_migrations() -> None:
    con = await asyncpg.connect(DSN, timeout=3)
    try:
        await con.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
        for f in sorted((ROOT / "db" / "migrations").glob("*.sql")):
            await con.execute(f.read_text(encoding="utf-8"))
    finally:
        await con.close()


@pytest.fixture(scope="module")
def json_corpus() -> Corpus:
    return build_corpus(ROOT / "data" / "manifest.jsonl")


@pytest.fixture(scope="module")
def pg_ready(json_corpus) -> str:
    try:
        asyncio.run(_apply_migrations())
    except (TimeoutError, OSError, asyncpg.PostgresError) as e:
        pytest.skip(f"Postgres không truy cập được ({DSN}): {e}")

    async def load():
        await load_corpus_to_postgres(json_corpus, DSN)

    asyncio.run(load())
    return DSN


@pytest.fixture
async def pool(pg_ready):
    p = await create_pool(pg_ready, max_size=3)
    yield p
    await p.close()


@pytest.fixture
def retriever(pool):
    return PgRetriever(pool, make_embedder(None))


async def test_search_notice_period(retriever):
    q = "Người lao động làm hợp đồng không xác định thời hạn muốn nghỉ việc thì phải báo trước bao nhiêu ngày?"
    hits = await retriever.search([q], SearchFilters(as_of=date(2026, 12, 16)), limit=10)
    assert hits
    top5 = [h.chunk.provision_id for h in hits[:5]]
    assert any(p.startswith("45/2019/QH14:D35") for p in top5), top5
    assert hits[0].source == "rrf"


async def test_bm25_only_and_dense_only(retriever):
    f = SearchFilters(as_of=date(2026, 12, 16))
    q = "thời hạn báo trước khi đơn phương chấm dứt hợp đồng lao động"
    bm = await retriever.search([q], f, use_dense=False)
    de = await retriever.search([q], f, use_bm25=False)
    assert bm and bm[0].source == "bm25"
    assert de and de[0].source == "dense"


async def test_validity_filter(retriever):
    q = "mức phí thử nghiệm mỗi lần"
    old = await retriever.search([q], SearchFilters(as_of=date(2092, 6, 1)), limit=20)
    new = await retriever.search([q], SearchFilters(as_of=date(2095, 1, 1)), limit=20)
    old_k1 = [h.chunk for h in old if h.chunk.provision_id == f"{BASE}:D2:K1"]
    new_k1 = [h.chunk for h in new if h.chunk.provision_id == f"{BASE}:D2:K1"]
    assert len(old_k1) == 1 and "100.000" in old_k1[0].text
    assert len(new_k1) == 1 and "150.000" in new_k1[0].text and new_k1[0].source_doc_id == AMEND
    assert not any("100.000" in h.chunk.text for h in new)
    # Điều 3 bị bãi bỏ từ 01/7/2094
    assert not any(h.chunk.provision_id.startswith(f"{BASE}:D3") for h in new)


async def test_legal_field_filter(retriever):
    hits = await retriever.search(["báo trước"], SearchFilters(as_of=date(2026, 12, 16), legal_field="mau"))
    assert all(h.chunk.legal_field in ("mau", "") for h in hits)


async def test_org_private_scope(pool, pg_ready):
    org = await pool.fetchval("INSERT INTO orgs (name) VALUES ('Acme') RETURNING id")
    other = await pool.fetchval("INSERT INTO orgs (name) VALUES ('Khác') RETURNING id")
    priv = Corpus()
    priv.add_document(extract_metadata(PRIVATE_TEXT, doc_id="01/2025/QC-ACME", title="Quy chế làm thêm giờ Acme"),
                      PRIVATE_TEXT)
    stats = await load_corpus_to_postgres(priv, pg_ready, org_id=org, pool=pool)
    assert stats["chunks"] >= 1

    f = SearchFilters(as_of=date(2026, 1, 1))
    q = ["quy chế nội bộ zebraquokka làm thêm"]
    emb = make_embedder(None)

    def ids(hits):
        return {h.chunk.doc_id for h in hits}

    assert "01/2025/QC-ACME" not in ids(await PgRetriever(pool, emb).search(q, f))
    assert "01/2025/QC-ACME" not in ids(await PgRetriever(pool, emb, org_id=other).search(q, f))
    scoped = await PgRetriever(pool, emb, org_id=org).search(q, f)
    assert "01/2025/QC-ACME" in ids(scoped)
    # Phạm vi tổ chức vẫn thấy kho công khai.
    both = await PgRetriever(pool, emb, org_id=org).search(["báo trước hợp đồng lao động"], f)
    assert "45/2019/QH14" in ids(both)

    # Kho công khai đọc lại không lẫn tài liệu riêng.
    public = await load_corpus_from_postgres(pool)
    assert "01/2025/QC-ACME" not in public.docs
    mine = await load_corpus_from_postgres(pool, org_id=org)
    assert set(mine.docs) == {"01/2025/QC-ACME"}


async def test_edges_are_not_in_postgres(pool):
    """Migration 014: cạnh ở Neo4j; Postgres chỉ giữ quyết định duyệt tay."""
    assert await pool.fetchval("SELECT to_regclass('legal_edges')") is None
    assert await pool.fetchval("SELECT to_regclass('legal_edge_reviews')") is not None
    loaded = await load_corpus_from_postgres(pool)
    assert loaded.edges == [] and loaded.uncertain_edges == []


async def test_roundtrip_and_idempotent(pool, pg_ready, json_corpus):
    loaded = await load_corpus_from_postgres(pool)
    assert len(loaded.docs) == len(json_corpus.docs)
    assert len(loaded.chunks) == len(json_corpus.chunks)
    assert len(loaded.articles) == len(json_corpus.articles)
    c = loaded.chunks[f"{BASE}:D2:K2"]
    assert c == json_corpus.chunks[f"{BASE}:D2:K2"]
    # Document.extra (official_fields, amends...) giữ nguyên: validity dựa vào nó khi CORPUS_SOURCE=postgres.
    assert {k: d.extra for k, d in loaded.docs.items()} == {k: d.extra for k, d in json_corpus.docs.items()}
    from core.ingest.update_job import diff_corpora

    loaded.edges = json_corpus.edges  # cạnh không nằm trong Postgres
    assert diff_corpora(loaded, json_corpus).empty

    # Nạp lại: không embed lại chunk không đổi, xóa chunk không còn tồn tại.
    stats = await load_corpus_to_postgres(json_corpus, pg_ready, pool=pool)
    assert stats["embedded"] == 0 and stats["deleted_chunks"] == 0
    await pool.execute(
        "INSERT INTO legal_chunks (chunk_id, provision_id, doc_id, dieu_id, text, breadcrumb, citation) "
        "VALUES ('45/2019/QH14:D999', '45/2019/QH14:D999', '45/2019/QH14', '45/2019/QH14:D999', 'x', 'x', 'x')")
    stats = await load_corpus_to_postgres(json_corpus, pg_ready, pool=pool)
    assert stats["deleted_chunks"] == 1
    assert await pool.fetchval("SELECT count(*) FROM legal_chunks WHERE org_id IS NULL") == len(json_corpus.chunks)


async def test_alert_metrics_from_usage_events(pool, pg_ready):
    from scripts.alert_check import collect_metrics

    org = await pool.fetchval("INSERT INTO orgs (name) VALUES ('Đo') RETURNING id")
    await pool.executemany(
        "INSERT INTO usage_events (org_id, kind, status, cost_usd, latency_ms) VALUES ($1, 'question', $2, $3, $4)",
        [(org, "ok", 0.01, 1000), (org, "ok", 0.01, 2000), (org, "error", 0, 9000)],
    )
    m = await collect_metrics(pg_ready, window_minutes=60)
    assert m.requests == 3 and m.errors == 1
    assert m.p95_ms > 2000 and abs(m.cost_today_usd - 0.02) < 1e-9


async def test_load_corpus_script_prunes_and_guards(pool, pg_ready, json_corpus, neo4j_graph):
    """scripts/load_corpus.load: idempotent, xóa văn bản đã gỡ, chặn khi mất quá nhiều văn bản."""
    from scripts.load_corpus import UnsafeLoad, load

    out = await load(json_corpus, pg_ready, neo4j_graph, migrate=False)  # Postgres đã có, graph còn trống
    assert out["loaded"]["embedded"] == 0 and out["diff"]["edges_added"] == len(json_corpus.edges)
    assert out["loaded"]["graph"]["changed_documents"] == len(json_corpus.docs)
    out = await load(json_corpus, pg_ready, neo4j_graph, migrate=False)
    assert out["loaded"]["embedded"] == 0 and out["diff"]["empty"]
    assert out["loaded"]["graph"]["changed_documents"] == 0
    assert out["totals"]["documents"] == len(json_corpus.docs) and out["totals"]["missing_embeddings"] == 0

    import copy

    smaller = copy.deepcopy(json_corpus)
    victim = next(d for d in sorted(smaller.docs) if d != BASE and d != AMEND)
    del smaller.docs[victim]
    smaller.chunks = {k: c for k, c in smaller.chunks.items() if victim not in (c.doc_id, c.source_doc_id)}
    smaller.articles = {k: v for k, v in smaller.articles.items() if k.split(":")[0] != victim}
    smaller.edges = [e for e in smaller.edges if e.src.split(":")[0] != victim]
    smaller.docs[BASE].extra = {"official_fields": ["status"], "amends": [AMEND], "notes": "Đã rà soát"}
    with pytest.raises(UnsafeLoad):
        await load(smaller, pg_ready, neo4j_graph, migrate=False, max_removed_ratio=0.0)
    out = await load(smaller, pg_ready, neo4j_graph, migrate=False, max_removed_ratio=1.0)
    assert out["loaded"]["removed_documents"] == 1 and out["diff"]["removed_docs"] == [victim]
    assert await pool.fetchval("SELECT count(*) FROM legal_documents WHERE doc_id = $1", victim) == 0
    assert await neo4j_graph.document_ids() == set(smaller.docs)
    back = await load_corpus_from_postgres(pool)
    assert back.docs[BASE].extra == smaller.docs[BASE].extra and back.docs[BASE].is_official("status")
    # Khôi phục cho các test sau
    await load(json_corpus, pg_ready, neo4j_graph, migrate=False)
    assert await pool.fetchval("SELECT count(*) FROM legal_documents WHERE org_id IS NULL") == len(json_corpus.docs)


async def test_load_stops_before_writing_when_neo4j_is_down(pool, pg_ready, json_corpus):
    """Không có Neo4j: dừng trước khi ghi Postgres, không để hai kho lệch nhau."""
    from core.store.neo4j_graph import Neo4jGraph
    from scripts.load_corpus import load

    before = await pool.fetchval("SELECT max(updated_at) FROM legal_documents")
    down = Neo4jGraph("bolt://127.0.0.1:1", "neo4j", "x", timeout=0.5)
    try:
        with pytest.raises(RuntimeError, match="Neo4j"):
            await load(json_corpus, pg_ready, down, migrate=False)
    finally:
        await down.close()
    assert await pool.fetchval("SELECT max(updated_at) FROM legal_documents") == before


async def test_alert_ops_from_billing_tables(pool, pg_ready):
    from scripts.alert_check import collect_ops

    org = await pool.fetchval("INSERT INTO orgs (name) VALUES ('Ops') RETURNING id")
    await pool.execute(
        "INSERT INTO payment_orders (org_id, method, provider, plan_id, months, amount_vnd, status, expires_at) "
        "VALUES ($1, 'payos', 'mock', 'pro', 1, 100000, 'failed', now())", org)
    m = await collect_ops(pg_ready, hours=6)
    assert m.failed_orders >= 1 and m.failed_invoices == 0
