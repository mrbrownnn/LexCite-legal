"""Write-behind (gom lô, idempotent, an toàn khi worker chết, Redis lỗi) và huỷ cache đọc công khai."""
from __future__ import annotations

import asyncio
import json
import uuid

import pytest

from apps.api.cache import HotCache
from apps.api.writebehind import GROUP, WriteBehind, usage_event
from tests.api.conftest import QUESTION, ask, new_conv, register


async def _org(client, h) -> str:
    return (await client.get("/api/v1/me", headers=h)).json()["org"]["id"]


async def _count(app, org_id) -> int:
    async with app.state.db.system_tx() as conn:
        return await conn.fetchval("SELECT count(*) FROM usage_events WHERE org_id = $1", org_id)


@pytest.fixture
async def wb(app):
    w = WriteBehind(app.state.redis, app.state.db, stream=f"wbtest:{uuid.uuid4().hex}", batch=10, reclaim_ms=100)
    yield w
    await app.state.redis.delete(w.stream, w.dead)


async def test_batched_and_idempotent(app, client, wb):
    org = await _org(client, (await register(client))["h"])
    ev = usage_event(org_id=org, status="ok", cost_usd=0.01)
    for _ in range(3):                       # cùng idem: ghi lại vẫn một dòng
        await wb.enqueue("usage", dict(ev))
    for _ in range(25):                      # nhiều hơn một lô (batch=10)
        await wb.usage(org_id=org)
    await wb.drain()
    assert await _count(app, org) == 26
    assert await app.state.redis.xlen(wb.stream) == 0


async def test_crashed_worker_messages_are_reclaimed(app, client, wb):
    org = await _org(client, (await register(client))["h"])
    await wb.ensure_group()
    for _ in range(3):
        await wb.usage(org_id=org)
    # worker "chết": đã nhận thông điệp nhưng chưa ghi DB / chưa XACK
    got = await app.state.redis.xreadgroup(GROUP, "dead-worker", {wb.stream: ">"}, count=10)
    assert len(got[0][1]) == 3
    assert await _count(app, org) == 0
    await asyncio.sleep(0.15)                # quá reclaim_ms
    await wb.drain()
    assert await _count(app, org) == 3
    pending = await app.state.redis.xpending(wb.stream, GROUP)
    assert pending["pending"] == 0


async def test_poison_message_goes_to_dead_letter(app, client, wb):
    org = await _org(client, (await register(client))["h"])
    await wb.ensure_group()
    await app.state.redis.xadd(wb.stream, {"k": "usage", "d": json.dumps({"org_id": "not-a-uuid", "idem": "x"})})
    await wb.usage(org_id=org)
    await wb.drain()
    assert await _count(app, org) == 1
    assert await app.state.redis.xlen(wb.dead) == 1


async def test_redis_down_writes_directly(app, client, wb):
    org = await _org(client, (await register(client))["h"])

    async def broken(*a, **kw):
        raise ConnectionError("redis down")

    wb.redis = type("R", (), {"xadd": staticmethod(broken)})()
    await wb.usage(org_id=org)
    assert await _count(app, org) == 1


async def test_chat_usage_flushed_by_background_worker(app, client):
    u = await register(client)
    org = await _org(client, u["h"])
    cid = await new_conv(client, u["h"])
    r, _ = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 200
    for _ in range(100):                     # worker nền (WRITE_BEHIND_INTERVAL_MS=50) ghi trong vài trăm ms
        if await _count(app, org):
            break
        await asyncio.sleep(0.05)
    assert await _count(app, org) == 1


async def test_share_cache_invalidated_on_unshare_and_new_message(app, client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    await ask(client, u["h"], cid, QUESTION)
    token = (await client.post(f"/api/v1/conversations/{cid}/share", headers=u["h"])).json()["token"]
    first = (await client.get(f"/api/v1/share/{token}")).json()
    assert len(first["messages"]) == 2
    assert await app.state.redis.exists(f"cache:share:{token}")
    await ask(client, u["h"], cid, "Thời gian thử việc tối đa bao lâu?")
    assert len((await client.get(f"/api/v1/share/{token}")).json()["messages"]) == 4
    assert (await client.patch(f"/api/v1/conversations/{cid}", headers=u["h"], json={"title": "Tên mới"})
            ).status_code == 200
    assert (await client.get(f"/api/v1/share/{token}")).json()["title"] == "Tên mới"
    assert (await client.delete(f"/api/v1/conversations/{cid}/share", headers=u["h"])).status_code == 204
    assert (await client.get(f"/api/v1/share/{token}")).status_code == 404


async def test_invalidation_reaches_other_replicas(app):
    other = HotCache(app.state.redis, ttl=60)
    listener = asyncio.create_task(other.listen())
    await asyncio.sleep(0.1)
    ns = f"t{uuid.uuid4().hex[:8]}"
    calls = []

    async def load():
        calls.append(1)
        return {"v": len(calls)}

    assert await other.get_or_load(ns, "k", load) == {"v": 1}
    assert await other.get_or_load(ns, "k", load) == {"v": 1} and len(calls) == 1
    await app.state.cache.invalidate(ns)     # "replica" khác huỷ
    for _ in range(50):
        if other.local.get(f"{ns}:k") is None:
            break
        await asyncio.sleep(0.02)
    assert await other.get_or_load(ns, "k", load) == {"v": 2}
    listener.cancel()


async def test_plans_cache_invalidated_on_entitlement_change(app, client):
    assert (await client.get("/api/v1/plans")).status_code == 200
    assert await app.state.redis.exists("cache:plans:public")
    app.state.entitlements.invalidate()
    for _ in range(50):
        if not await app.state.redis.exists("cache:plans:public"):
            break
        await asyncio.sleep(0.02)
    assert not await app.state.redis.exists("cache:plans:public")


async def test_corpus_meta_cached(client):
    d = (await client.get("/api/v1/corpus/meta")).json()
    assert d["documents"] > 0 and d["provisions"] > 0
    assert 0 < d["articles"] <= d["clauses"] <= d["provisions"] and d["updated_at"]
