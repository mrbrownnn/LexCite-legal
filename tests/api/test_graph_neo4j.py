"""API với GRAPH_STORE=neo4j: khởi động, /readyz, lịch sử sửa đổi, duyệt cạnh, trả lời có mở rộng graph."""
from __future__ import annotations

import httpx
import pytest

from core.corpus import Corpus
from core.models import Edge, EdgeType
from core.store.neo4j_graph import Neo4jGraph
from tests.api.conftest import ROOT, ask, new_conv, register
from tests.api.test_sales import make_admin
from tests.graph_env import PASSWORD, URI, USER, wipe

BASE, AMEND, DECREE = "01/2090/QH99", "02/2094/QH99", "03/2091/NĐ-CP"
UNSURE = Edge(f"{AMEND}:D1:K1", f"{BASE}:D4", EdgeType.SUA_DOI_BO_SUNG, evidence="Sửa đổi Điều 4",
              confidence=0.4)
OTHER = Edge(f"{AMEND}:D1:K2", f"{BASE}:D1", EdgeType.SUA_DOI_BO_SUNG, confidence=0.3)
EDGES, HISTORY = "/api/v1/admin/graph-edges", "/api/v1/corpus/amendments"
REVIEW = f"{EDGES}/review"


@pytest.fixture
def demo() -> Corpus:
    return Corpus.load(ROOT / "data" / "corpus.json")


@pytest.fixture
def settings(settings, neo4j_graph, demo, tmp_path):
    """Kho từ file (corpus demo cộng hai cạnh chưa chắc chắn), cạnh trong Neo4j test (đã xóa sạch)."""
    demo.uncertain_edges = [UNSURE, OTHER]
    path = tmp_path / "corpus.json"
    demo.save(path)
    return settings.model_copy(update={"GRAPH_STORE": "neo4j", "NEO4J_URI": URI, "NEO4J_USER": USER,
                                       "NEO4J_PASSWORD": PASSWORD, "CORPUS_PATH": str(path)})


@pytest.fixture
async def clean_reviews(app):
    yield
    async with app.state.db.system_tx() as conn:
        await conn.execute("DELETE FROM legal_edge_reviews")


def body(e: Edge, verified: bool) -> dict:
    return {"src": e.src, "dst": e.dst, "type": str(e.type), "verified": verified}


async def history(client, pid: str) -> list[tuple]:
    r = await client.get(HISTORY, params={"provision_id": pid})
    assert r.status_code == 200, r.text
    return [(i["src"], i["type"], i["depth"]) for i in r.json()["items"]]


async def reviews(app) -> int:
    async with app.state.db.system_tx() as conn:
        return await conn.fetchval("SELECT count(*) FROM legal_edge_reviews")


async def test_startup_syncs_graph_and_readyz(app, client, neo4j_graph, demo):
    usable, pending = await neo4j_graph.all_edges()
    assert {(e.src, e.dst, e.type) for e in usable} == {(e.src, e.dst, e.type) for e in demo.edges}
    assert len(pending) == 2 and await neo4j_graph.document_ids() == set(demo.docs)
    # Neo4j là nguồn duy nhất: không còn bản sao cạnh trong RAM để đọc nhầm.
    corpus = app.state.rag.pipeline.corpus
    assert corpus.edges == [] and corpus.uncertain_edges == [] and corpus.out_edges(UNSURE.src) == []
    r = await client.get("/readyz")
    assert r.status_code == 200 and r.json()["graph"] is True and r.json()["status"] == "ok"


async def test_readyz_fails_when_neo4j_is_down(app, client, monkeypatch):
    down = Neo4jGraph("bolt://127.0.0.1:1", USER, "x", timeout=0.5)
    try:
        for ready in (True, False):  # đã từng sẵn sàng, hoặc chưa kiểm tra xong
            monkeypatch.setattr(app.state.rag, "graph", down)
            monkeypatch.setattr(app.state.rag, "graph_ready", ready)
            r = await client.get("/readyz")
            assert r.status_code == 503 and r.json()["graph"] is False and r.json()["db"] is True
    finally:
        monkeypatch.undo()
        await down.close()


async def test_amendment_history(client):
    assert await history(client, f"{BASE}:D2:K1") == [(f"{AMEND}:D1:K1", "SUA_DOI_BO_SUNG", 1)]
    assert await history(client, f"{BASE}:D3") == [(f"{AMEND}:D1:K2", "BAI_BO", 1)]
    assert await history(client, "45/2019/QH14:D35:K1") == []
    assert (await client.get(HISTORY, params={"provision_id": "99/9999/XX:D1"})).status_code == 404


async def test_review_edges(app, client, neo4j_graph, clean_reviews):
    u = await register(client)
    assert (await client.get(EDGES, headers=u["h"])).status_code == 403
    assert (await client.post(REVIEW, headers=u["h"], json=body(UNSURE, True))).status_code == 403
    h = (await make_admin(app, client))["h"]

    async def listed(status: str) -> list[str]:
        r = await client.get(EDGES, headers=h, params={"status": status})
        return sorted(i["dst"] for i in r.json()["items"])

    assert await listed("pending") == sorted([UNSURE.dst, OTHER.dst])
    assert await history(client, UNSURE.dst) == []  # chưa duyệt: không dùng (và vào cache đọc)
    r = await client.post(REVIEW, headers=h, json=body(UNSURE, True))
    assert r.status_code == 200 and r.json()["approved"] == 1, r.text
    assert await history(client, UNSURE.dst) == [(UNSURE.src, "SUA_DOI_BO_SUNG", 1)]  # dùng ngay
    r = await client.post(REVIEW, headers=h, json=body(OTHER, False))
    assert r.status_code == 200 and r.json()["rejected"] == 1
    assert await history(client, OTHER.dst) == []
    assert await listed("pending") == []
    assert await listed("approved") == [UNSURE.dst] and await listed("rejected") == [OTHER.dst]
    r = await client.post(REVIEW, headers=h, json=body(Edge("x", "y", EdgeType.DAN_CHIEU), True))
    assert r.status_code == 404
    # Mất volume Neo4j: nạp lại kho dựng lại graph kèm quyết định trong Postgres.
    await wipe(neo4j_graph)
    await app.state.rag.reload()
    assert await history(client, UNSURE.dst) == [(UNSURE.src, "SUA_DOI_BO_SUNG", 1)]
    assert await history(client, OTHER.dst) == [] and await listed("pending") == []
    # Đổi ý: bác cạnh đã duyệt.
    assert (await client.post(REVIEW, headers=h, json=body(UNSURE, False))).status_code == 200
    assert await history(client, UNSURE.dst) == []


async def test_review_is_rolled_back_when_neo4j_fails(app, client, neo4j_graph, monkeypatch, clean_reviews):
    from neo4j.exceptions import ServiceUnavailable

    admin = await make_admin(app, client)
    h = admin["h"]

    async def broken(decisions):
        raise ServiceUnavailable("mất kết nối")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    with monkeypatch.context() as m:
        m.setattr(app.state.rag.graph, "apply_reviews", broken)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post(REVIEW, headers=h, json=body(UNSURE, True))
    assert r.status_code == 503 and r.json()["error"] == "service_unavailable"
    assert await reviews(app) == 0
    async with app.state.db.system_tx() as conn:
        assert await conn.fetchval("SELECT count(*) FROM audit_log WHERE action = 'graph_edge_review' "
                                   "AND user_id = $1", admin["user"]["id"]) == 0
    assert len(await neo4j_graph.pending_edges()) == 2 and await history(client, UNSURE.dst) == []
    # Neo4j trở lại: duyệt lại được.
    assert (await client.post(REVIEW, headers=h, json=body(UNSURE, True))).status_code == 200
    assert await reviews(app) == 1


async def test_chat_uses_graph_expansion(app, client, neo4j_graph):
    """Tìm kiếm chỉ trả khoản 2 Điều 2 của Luật; Nghị định hướng dẫn chỉ tới được qua graph."""
    question = ("Tại ngày 01/6/2092, người nộp phí có thu nhập dưới 5 triệu đồng mỗi tháng "
                "có được miễn phí thử nghiệm không?")
    pipeline = app.state.rag.pipeline
    pipeline.cfg.k_each = 1
    u = await register(client)

    async def source_docs() -> set[str]:
        await pipeline.cache.clear()
        r, events = await ask(client, u["h"], await new_conv(client, u["h"]), question)
        assert r.status_code == 200 and events[-1][0] == "final"
        final = events[-1][1]
        assert f"{BASE}:D2:K2" in final["sources"][0]["provision_ids"]
        return {s["doc_id"] for s in final["sources"]}

    assert await source_docs() == {BASE, DECREE}
    guides = [e for e in (await neo4j_graph.all_edges())[0] if e.src.startswith(DECREE)]
    await neo4j_graph.apply_reviews({(e.src, e.dst, str(e.type)): False for e in guides})
    assert await source_docs() == {BASE}  # đúng là nhờ graph trong Neo4j


# ---------------------------------------------------------------------- CORPUS_SOURCE=postgres
def _start(settings):
    from apps.api.main import create_app

    return create_app(settings.model_copy(update={"CORPUS_SOURCE": "postgres"}))


@pytest.fixture
async def public_corpus_cleanup(database_url, demo):
    from core.store.postgres import delete_documents

    yield
    await delete_documents(database_url, sorted(demo.docs))


async def _readyz(app) -> tuple[int, dict]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/readyz")
        return r.status_code, r.json()


async def test_postgres_corpus_without_graph_is_not_ready(settings, database_url, demo, neo4j_graph,
                                                           public_corpus_cleanup):
    """Kho Postgres có dữ liệu nhưng graph trống (vừa nâng cấp): 503 tới khi chạy load_corpus."""
    from core.store.postgres import load_corpus_to_postgres
    from scripts.load_corpus import load

    await load_corpus_to_postgres(demo, database_url)
    app = _start(settings)
    async with app.router.lifespan_context(app):
        code, data = await _readyz(app)
        assert code == 503 and data["graph"] is False and data["corpus"] is True and data["db"] is True
        await load(demo, database_url, neo4j_graph, migrate=False)
        code, data = await _readyz(app)  # không cần khởi động lại
        assert code == 200 and data["graph"] is True
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            assert await history(c, f"{BASE}:D2:K1") == [(f"{AMEND}:D1:K1", "SUA_DOI_BO_SUNG", 1)]


async def test_empty_postgres_and_graph_become_ready_after_load(settings, database_url, demo, neo4j_graph,
                                                                public_corpus_cleanup):
    from scripts.load_corpus import load

    app = _start(settings)
    async with app.router.lifespan_context(app):
        code, data = await _readyz(app)
        assert code == 503 and data["corpus"] is False and data["graph"] is False
        await load(demo, database_url, neo4j_graph, migrate=False)
        await app.state.rag.reload()  # loader phát corpus:reload
        code, data = await _readyz(app)
        assert code == 200 and data["corpus"] is True and data["graph"] is True


async def test_reload_after_review_reports_no_change(settings, database_url, demo, neo4j_graph,
                                                     public_corpus_cleanup):
    """Đã bác một cạnh: nạp lại đúng corpus đó không được báo thay đổi (tránh xóa cache và nạp lại vô ích)."""
    import asyncpg

    from scripts.load_corpus import load

    await load(demo, database_url, neo4j_graph, migrate=False)
    e = next(e for e in demo.edges if e.src.startswith(DECREE))
    con = await asyncpg.connect(database_url)
    try:
        await con.execute("INSERT INTO legal_edge_reviews (src, dst, type, verified) VALUES ($1, $2, $3, false)",
                          e.src, e.dst, str(e.type))
        await load(demo, database_url, neo4j_graph, migrate=False)     # ghi quyết định lên graph
        out = await load(demo, database_url, neo4j_graph, migrate=False)
        assert out["_diff"].empty
        assert (e.src, e.dst) not in {(x.src, x.dst) for x in (await neo4j_graph.all_edges())[0]}
    finally:
        await con.execute("DELETE FROM legal_edge_reviews")
        await con.close()


async def test_readyz_detects_wiped_graph(settings, database_url, demo, neo4j_graph, public_corpus_cleanup):
    from scripts.load_corpus import load

    await load(demo, database_url, neo4j_graph, migrate=False)
    app = _start(settings)
    async with app.router.lifespan_context(app):
        assert (await _readyz(app))[0] == 200
        await neo4j_graph._auto("MATCH (n) DETACH DELETE n")
        code, data = await _readyz(app)
        assert code == 503 and data["graph"] is False


async def test_neo4j_down_returns_503(settings, database_url, demo, neo4j_graph, public_corpus_cleanup, monkeypatch):
    from neo4j.exceptions import ServiceUnavailable

    from scripts.load_corpus import load

    await load(demo, database_url, neo4j_graph, migrate=False)
    app = _start(settings)
    async with app.router.lifespan_context(app):
        async def down(*a, **k):
            raise ServiceUnavailable("down")

        monkeypatch.setattr(app.state.rag.graph, "_read", down)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            # Điều khoản không dùng ở test khác: tránh trúng cache Redis dùng chung.
            r = await c.get("/api/v1/corpus/amendments", params={"provision_id": "45/2019/QH14:D35:K2"})
        assert r.status_code == 503 and r.json()["error"] == "service_unavailable"
        assert (await _readyz(app))[0] == 503
