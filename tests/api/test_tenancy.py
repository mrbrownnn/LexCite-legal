"""Cách ly tổ chức: RLS là lớp chặn thứ hai, tài liệu riêng không bao giờ lẫn sang tổ chức khác."""
from tests.api.conftest import ask, new_conv, register, upgrade

PRIVATE_DOC_B = """QUY CHẾ NỘI BỘ VỀ PHỤ CẤP

Điều 1. Phụ cấp xăng xe zentrolux
1. Nhân viên được hưởng phụ cấp xăng xe zentrolux mức 700.000 đồng mỗi tháng.
2. Phụ cấp xăng xe zentrolux được trả cùng kỳ lương.

Điều 2. Phụ cấp ăn trưa
1. Nhân viên được hưởng phụ cấp ăn trưa 900.000 đồng mỗi tháng.
"""

PRIVATE_DOC_A = """Ghi chú nội bộ của công ty A.

Chế độ thưởng quarvenil cuối năm bằng một tháng lương cho nhân viên làm đủ 12 tháng.
"""


async def _org(client, h):
    return (await client.get("/api/v1/me", headers=h)).json()["org"]["id"]


async def test_rls_blocks_cross_tenant_reads_even_without_filter(app, client, new_client):
    a = await register(client)
    cb = new_client()
    b = await register(cb)
    org_a, org_b = await _org(client, a["h"]), await _org(cb, b["h"])
    conv_b = await new_conv(cb, b["h"])
    db = app.state.db
    # Truy vấn "quên" lọc org_id: RLS vẫn chặn.
    async with db.tenant_tx(org_a) as conn:
        assert await conn.fetchrow("SELECT * FROM conversations WHERE id = $1", conv_b) is None
        assert await conn.fetchval("SELECT count(*) FROM conversations WHERE org_id = $1", org_b) == 0
        assert await conn.fetchval("UPDATE conversations SET title = 'hack' WHERE id = $1 RETURNING id", conv_b) is None
    async with db.tenant_tx(org_b) as conn:
        assert await conn.fetchval("SELECT title FROM conversations WHERE id = $1", conv_b) != "hack"
    # Không chèn được dữ liệu mang org_id khác.
    import asyncpg
    import pytest

    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with db.tenant_tx(org_a) as conn:
            await conn.execute("INSERT INTO conversations (org_id, user_id) VALUES ($1, $2)", org_b, b["user"]["id"])
    # API cũng trả 404
    assert (await client.get(f"/api/v1/conversations/{conv_b}", headers=a["h"])).status_code == 404
    _, _ = await ask(cb, b["h"], conv_b, "Người lao động phải báo trước bao nhiêu ngày khi nghỉ việc?")
    r, _ = await ask(client, a["h"], conv_b, "câu hỏi")
    assert r.status_code == 404


async def test_private_documents_never_leak_across_orgs(app, client, new_client):
    a = await register(client)
    ha = await upgrade(client, a["h"])
    cb = new_client()
    b = await register(cb)
    hb = await upgrade(cb, b["h"])

    r = await cb.post("/api/v1/documents", headers=hb,
                      files={"file": ("quy-che-phu-cap.txt", PRIVATE_DOC_B.encode(), "text/plain")})
    assert r.status_code == 201, r.text
    doc_b = r.json()["doc_id"]
    assert r.json()["chunks"] >= 2
    r = await client.post("/api/v1/documents", headers=ha,
                          files={"file": ("ghi-chu.md", PRIVATE_DOC_A.encode(), "text/markdown")})
    assert r.status_code == 201, r.text

    # B thấy tài liệu của mình trong nguồn
    conv_b = await new_conv(cb, hb)
    _, ev = await ask(cb, hb, conv_b, "Phụ cấp xăng xe zentrolux mỗi tháng là bao nhiêu?")
    final_b = ev[-1][1]
    assert any(s["doc_id"] == doc_b for s in final_b["sources"]), final_b

    # A hỏi đúng câu đó: không bao giờ thấy tài liệu của B
    conv_a = await new_conv(client, ha)
    _, ev = await ask(client, ha, conv_a, "Phụ cấp xăng xe zentrolux mỗi tháng là bao nhiêu?")
    final_a = ev[-1][1]
    assert all(s["doc_id"] != doc_b for s in final_a["sources"])
    assert "zentrolux" not in final_a["answer"]
    docs_a = (await client.get("/api/v1/documents", headers=ha)).json()
    assert [d["doc_id"] for d in docs_a] != [doc_b] and all(d["doc_id"] != doc_b for d in docs_a)
    # RLS trên legal_documents
    async with app.state.db.tenant_tx(await _org(client, ha)) as conn:
        assert await conn.fetchval("SELECT count(*) FROM legal_documents WHERE doc_id = $1", doc_b) == 0
    # A không xóa được tài liệu của B
    assert (await client.delete(f"/api/v1/documents/{doc_b}", headers=ha)).status_code == 404
    assert (await cb.delete(f"/api/v1/documents/{doc_b}", headers=hb)).status_code == 204


async def test_documents_plan_required_on_free(client):
    u = await register(client)
    r = await client.post("/api/v1/documents", headers=u["h"], files={"file": ("a.txt", b"x" * 100, "text/plain")})
    assert r.status_code == 403 and r.json()["error"] == "plan_required" and r.json()["feature"] == "private_docs"
