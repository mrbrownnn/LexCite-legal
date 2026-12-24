"""Quan sát qua API: /metrics (bảo vệ bằng token), X-Trace-Id + trace_id trong SSE final, rag_traces (lấy mẫu,
phản hồi 👎, RLS theo tổ chức) và quyền truy cập trang quản trị AI."""
import time

import pyotp
import pytest

from tests.api.conftest import PASSWORD, QUESTION, ask, bearer, new_conv, register


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={"METRICS_TOKEN": "metrics-secret", "RAG_TRACE_SAMPLE_RATE": 0.0})


async def _admin(app, client):
    u = await register(client)
    async with app.state.db.tx() as conn:
        await conn.execute("UPDATE users SET is_admin = true WHERE id = $1", u["user"]["id"])
    secret = (await client.post("/api/v1/auth/2fa/setup", headers=u["h"])).json()["secret"]
    totp = pyotp.TOTP(secret)
    assert (await client.post("/api/v1/auth/2fa/enable", headers=u["h"], json={"code": totp.now()})).status_code == 204
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD,
                                                       "totp_code": totp.at(time.time() + 30)})
    return u | {"h": bearer(r.json()["access_token"])}


async def _org(client, h) -> str:
    return (await client.get("/api/v1/me", headers=h)).json()["org"]["id"]


async def test_metrics_endpoint_requires_token(client):
    assert (await client.get("/metrics")).status_code == 404
    assert (await client.get("/metrics", headers=bearer("sai"))).status_code == 404
    await client.get("/api/v1/me")  # sinh một dòng http_requests_total (401)
    r = await client.get("/metrics", headers=bearer("metrics-secret"))
    assert r.status_code == 200
    body = r.text
    assert 'http_requests_total{method="GET",route="/api/v1/me",status="401"}' in body
    assert "llm_daily_cost_cap_usd" in body and "rag_stage_duration_seconds" in body


async def test_trace_id_header_and_sse_final(app, client):
    u = await register(client)
    conv = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], conv, QUESTION)
    assert r.status_code == 200
    final = dict(events)["final"]
    assert len(r.headers["x-trace-id"]) == 32
    assert final["trace_id"] == r.headers["x-trace-id"]
    assert "obs" not in final and "usage" not in final  # dữ liệu nội bộ không ra client

    org = await _org(client, u["h"])
    async with app.state.db.tenant_tx(org) as conn:
        rows = await conn.fetch("SELECT status, sample_reason, trace_id, stage_ms, retrieved, question_len "
                                "FROM rag_traces WHERE message_id = $1", final["message_id"])
    from apps.api.rag_traces import ALWAYS_STATUSES

    if final["status"] in ALWAYS_STATUSES:
        assert rows and rows[0]["sample_reason"] == f"always:{final['status']}"
    else:  # tỷ lệ lấy mẫu 0 -> chưa ghi; 👎 -> ghi từ bản tạm trong Redis
        assert not rows
        assert (await client.post(f"/api/v1/messages/{final['message_id']}/feedback", headers=u["h"],
                                  json={"value": -1})).status_code == 204
        async with app.state.db.tenant_tx(org) as conn:
            rows = await conn.fetch("SELECT status, sample_reason, trace_id, stage_ms, retrieved, question_len, "
                                    "feedback FROM rag_traces WHERE message_id = $1", final["message_id"])
        assert rows and rows[0]["sample_reason"] == "feedback" and rows[0]["feedback"] == -1
    row = rows[0]
    assert row["trace_id"] == final["trace_id"] and row["question_len"] == len(QUESTION)
    assert "generate" in row["stage_ms"] and row["retrieved"]

    # RLS: tổ chức khác không thấy dòng này
    other = await register(client)
    async with app.state.db.tenant_tx(await _org(client, other["h"])) as conn:
        n = await conn.fetchval("SELECT count(*) FROM rag_traces WHERE message_id = $1", final["message_id"])
    assert n == 0


async def test_admin_ai_endpoints_authz(app, client):
    u = await register(client)
    assert (await client.get("/api/v1/admin/ai/overview", headers=u["h"])).status_code == 403
    assert (await client.get("/api/v1/admin/ai/overview")).status_code == 401

    admin = await _admin(app, client)
    org = await _org(client, admin["h"])
    from apps.api.rag_traces import build_row, insert_row

    row = build_row({"status": "no_basis", "lang": "vi", "cost_usd": 0.002, "latency_ms": 1200,
                     "obs": {"trace_id": "b" * 32, "stage_ms": {"understand": 100.0, "rerank": 40.0},
                             "retrieved": [{"chunk_id": "x", "score": 0.1, "source": "bm25"}], "top_score": 0.1}},
                    status="no_basis", org_id=org, question="câu hỏi")
    tid = await insert_row(app.state.db, row | {"sample_reason": "always:no_basis", "sample_weight": 1.0})

    r = await client.get("/api/v1/admin/ai/overview", headers=admin["h"], params={"days": 7})
    assert r.status_code == 200, r.text
    data = r.json()
    for key in ("cost_by_day", "status_mix", "stage_latency_ms", "verification_failure_rate", "lowest_scoring",
                "latency_ms", "fallback_rate", "demo_data"):
        assert key in data
    assert isinstance(data["demo_data"], bool)
    assert any(s["stage"] == "understand" for s in data["stage_latency_ms"])
    assert any(t["id"] == tid for t in data["lowest_scoring"])

    r = await client.get(f"/api/v1/admin/ai/traces/{tid}", headers=admin["h"])
    assert r.status_code == 200 and r.json()["trace_id"] == "b" * 32 and r.json()["retrieved"][0]["chunk_id"] == "x"
    assert (await client.get(f"/api/v1/admin/ai/traces/{tid}", headers=u["h"])).status_code == 403
    assert (await client.get("/api/v1/admin/ai/traces", headers=admin["h"])).status_code == 200
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/api/v1/admin/ai/traces/{missing}", headers=admin["h"])).status_code == 404


async def test_daily_job_purges_old_traces(app, settings):
    from apps.api.rag_traces import purge

    async with app.state.db.system_tx() as conn:
        org = await conn.fetchval("SELECT id FROM orgs LIMIT 1")
        if org is None:
            pytest.skip("chưa có tổ chức")
        await conn.execute("INSERT INTO rag_traces (org_id, status, sample_reason, created_at) "
                           "VALUES ($1, 'ok', 'random', now() - interval '40 days')", org)
    assert await purge(app.state.db, 30) >= 1
