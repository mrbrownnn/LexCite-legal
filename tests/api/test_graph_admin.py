"""C2 + C3: lịch sử sửa đổi điều khoản (công khai) và duyệt cạnh graph chưa chắc chắn (quản trị)."""
from core.models import Edge, EdgeType
from tests.api.conftest import register
from tests.api.test_sales import make_admin

BASE, AMEND = "01/2090/QH99", "02/2094/QH99"


async def test_amendment_history(client):
    r = await client.get("/api/v1/corpus/amendments", params={"provision_id": f"{BASE}:D2:K1"})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [(i["src"], i["type"], i["depth"]) for i in items] == [(f"{AMEND}:D1:K1", "SUA_DOI_BO_SUNG", 1)]
    assert items[0]["src_doc_title"]
    r = await client.get("/api/v1/corpus/amendments", params={"provision_id": "45/2019/QH14:D35:K1"})
    assert r.json()["items"] == []
    r = await client.get("/api/v1/corpus/amendments", params={"provision_id": "99/9999/XX:D1"})
    assert r.status_code == 404


async def test_review_uncertain_edges(app, client):
    corpus = app.state.rag.pipeline.corpus
    edge = Edge(f"{AMEND}:D1:K1", f"{BASE}:D4", EdgeType.SUA_DOI_BO_SUNG, evidence="Sửa đổi Điều 4", confidence=0.4)
    other = Edge(f"{AMEND}:D1:K2", f"{BASE}:D5", EdgeType.SUA_DOI_BO_SUNG, confidence=0.4)
    corpus.uncertain_edges = [edge, other]

    u = await register(client)
    assert (await client.get("/api/v1/admin/graph-edges", headers=u["h"])).status_code == 403
    h = (await make_admin(app, client))["h"]
    data = (await client.get("/api/v1/admin/graph-edges", headers=h)).json()
    assert {(i["src"], i["dst"]) for i in data["items"]} == {(edge.src, edge.dst), (other.src, other.dst)}

    body = {"src": edge.src, "dst": edge.dst, "type": "SUA_DOI_BO_SUNG"}
    r = await client.post("/api/v1/admin/graph-edges/review", headers=h, json=body | {"verified": True})
    assert r.status_code == 200, r.text
    assert any(e.src == edge.src and e.dst == edge.dst for e in corpus.edges)  # dùng ngay
    hist = (await client.get("/api/v1/corpus/amendments", params={"provision_id": f"{BASE}:D4"})).json()
    assert [i["src"] for i in hist["items"]] == [edge.src]
    r = await client.post("/api/v1/admin/graph-edges/review", headers=h,
                          json={"src": other.src, "dst": other.dst, "type": "SUA_DOI_BO_SUNG", "verified": False})
    assert r.status_code == 200
    assert not corpus.uncertain_edges
    assert (await client.get("/api/v1/admin/graph-edges", headers=h)).json()["items"] == []
    approved = (await client.get("/api/v1/admin/graph-edges", headers=h, params={"status": "approved"})).json()
    assert [(i["src"], i["verified"]) for i in approved["items"]] == [(edge.src, True)]
    rejected = (await client.get("/api/v1/admin/graph-edges", headers=h, params={"status": "rejected"})).json()
    assert [i["src"] for i in rejected["items"]] == [other.src]
    r = await client.post("/api/v1/admin/graph-edges/review", headers=h,
                          json={"src": "x", "dst": "y", "type": "DAN_CHIEU", "verified": True})
    assert r.status_code == 404
    # Tiến trình khác / lần nạp lại kho: quyết định đọc lại từ bảng legal_edge_reviews.
    corpus.edges = [e for e in corpus.edges if (e.src, e.dst) != (edge.src, edge.dst)]
    corpus.uncertain_edges = [edge, other]
    await app.state.rag.refresh_edge_reviews()
    assert any((e.src, e.dst) == (edge.src, edge.dst) for e in corpus.edges)
    assert not corpus.uncertain_edges
    async with app.state.db.system_tx() as conn:
        await conn.execute("DELETE FROM legal_edge_reviews")
