"""Dùng thử không cần đăng ký và tài khoản chưa xác minh: chỉ lưu Redis, chuyển sang Postgres khi xác minh."""
from __future__ import annotations

import random
import re

import pytest

from apps.api.ephemeral import migrate_to_db
from tests.api.conftest import PASSWORD, QUESTION, bearer, parse_sse, register, unique_email


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={"UNVERIFIED_EPHEMERAL": True, "GUEST_QUESTIONS_PER_DAY": 2})


@pytest.fixture
def ip():
    return f"198.19.{random.randint(0, 255)}.{random.randint(1, 254)}"


async def guest_session(client, ip) -> dict:
    r = await client.post("/api/v1/guest/session", headers={"X-Forwarded-For": ip})
    assert r.status_code == 201, r.text
    d = r.json()
    return d | {"h": {"X-Guest-Token": d["guest_token"], "X-Forwarded-For": ip}}


async def guest_ask(client, h, cid, content=QUESTION):
    r = await client.post(f"/api/v1/guest/conversations/{cid}/messages", headers=h, json={"content": content})
    return r, (parse_sse(r.text) if r.status_code == 200 else [])


async def db_count(app, sql, *args):
    async with app.state.db.system_tx() as conn:
        return await conn.fetchval(sql, *args)


def verify_token(app, email: str) -> str:
    mail = [m for m in app.state.email.outbox if m.to == email][-1]
    return re.search(r"token=([A-Za-z0-9_\-]+)", mail.text).group(1)


async def test_guest_trial_quota_and_no_db_writes(app, client, ip):
    g = await guest_session(client, ip)
    assert g["remaining"] == 2 and g["questions_per_day"] == 2
    cid = (await client.post("/api/v1/guest/conversations", headers=g["h"], json={})).json()["id"]
    r, events = await guest_ask(client, g["h"], cid, "What is the minimum notice period for resignation?")
    assert r.status_code == 200 and events[-1][0] == "final"
    assert events[-1][1]["lang"] == "en"
    conv = (await client.get(f"/api/v1/guest/conversations/{cid}", headers=g["h"])).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"] and conv["ephemeral"]
    assert [m["lang"] for m in conv["messages"]] == ["en", "en"]
    assert (await client.get("/api/v1/guest/usage", headers=g["h"])).json()["remaining"] == 1
    assert (await guest_ask(client, g["h"], cid, "Thời gian thử việc tối đa bao lâu?"))[0].status_code == 200
    r, _ = await guest_ask(client, g["h"], cid, "Câu thứ ba?")
    assert r.status_code == 429 and r.json()["error"] == "quota_exceeded" and r.json()["signup"] is True
    # token mới cùng IP không làm mới lượt
    g2 = await guest_session(client, ip)
    assert g2["remaining"] == 0
    # không có dòng nào trong Postgres
    assert await db_count(app, "SELECT count(*) FROM conversations WHERE id = $1", cid) == 0
    # khách không có góp ý / chia sẻ / xuất file (các endpoint đó cần đăng nhập)
    msg_id = conv["messages"][1]["id"]
    r = await client.post(f"/api/v1/messages/{msg_id}/feedback", headers=g["h"], json={"value": 1})
    assert r.status_code == 401
    # token khác không đọc được hội thoại
    assert (await client.get(f"/api/v1/guest/conversations/{cid}", headers=g2["h"])).status_code == 404
    assert (await client.get("/api/v1/guest/usage", headers={"X-Guest-Token": "g1:x:1.bad"})).status_code == 401


async def test_guest_signup_keeps_conversation_until_verified(app, client, ip):
    g = await guest_session(client, ip)
    cid = (await client.post("/api/v1/guest/conversations", headers=g["h"], json={})).json()["id"]
    await guest_ask(client, g["h"], cid)

    email = unique_email("guest")
    r = await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "name": "Khách",
                                                         "guest_token": g["guest_token"]})
    assert r.status_code == 201, r.text
    h = bearer(r.json()["access_token"])
    # chưa xác minh: hội thoại nằm trong Redis của tài khoản, cùng id
    lst = (await client.get("/api/v1/conversations", headers=h)).json()
    assert [c["id"] for c in lst] == [cid]
    conv = (await client.get(f"/api/v1/conversations/{cid}", headers=h)).json()
    assert len(conv["messages"]) == 2
    assert await db_count(app, "SELECT count(*) FROM conversations WHERE id = $1", cid) == 0
    # token khách đã được nhận: không dùng lại được
    assert (await client.get("/api/v1/guest/usage", headers=g["h"])).json()["error"] == "guest_claimed"

    # chưa xác minh: không chia sẻ / góp ý
    r = await client.post(f"/api/v1/conversations/{cid}/share", headers=h)
    assert r.status_code == 403 and r.json()["error"] == "email_unverified"
    r = await client.post(f"/api/v1/messages/{conv['messages'][1]['id']}/feedback", headers=h, json={"value": 1})
    assert r.json()["error"] == "email_unverified"

    # xác minh -> chuyển vào Postgres, giữ id
    assert (await client.post("/api/v1/auth/verify-email", json={"token": verify_token(app, email)})).status_code == 204
    assert await db_count(app, "SELECT count(*) FROM conversations WHERE id = $1", cid) == 1
    assert await db_count(app, "SELECT count(*) FROM messages WHERE conversation_id = $1", cid) == 2
    assert await db_count(app, "SELECT count(*) FROM usage_events WHERE conversation_id = $1", cid) == 1
    uid = (await client.get("/api/v1/me", headers=h)).json()["user"]["id"]
    assert not await app.state.redis.exists(f"eph:u:{uid}:convs", f"eph:u:{uid}:c:{cid}")
    conv = (await client.get(f"/api/v1/conversations/{cid}", headers=h)).json()
    assert len(conv["messages"]) == 2 and "ephemeral" not in conv
    assert (await client.post(f"/api/v1/conversations/{cid}/share", headers=h)).status_code == 200


async def test_unverified_user_storage_and_idempotent_migration(app, client):
    u = await register(client)
    h = u["h"]
    uid = u["user"]["id"]
    cid = (await client.post("/api/v1/conversations", headers=h, json={})).json()["id"]
    r = await client.post(f"/api/v1/conversations/{cid}/messages", headers=h, json={"content": QUESTION})
    assert r.status_code == 200 and parse_sse(r.text)[-1][0] == "final"
    assert await db_count(app, "SELECT count(*) FROM conversations WHERE user_id = $1", uid) == 0
    assert (await client.get("/api/v1/me", headers=h)).json()["usage"]["questions_today"] == 1
    me = (await client.get("/api/v1/me", headers=h)).json()
    org_id = me["org"]["id"]

    # "crash" sau khi commit nhưng trước khi xóa khóa Redis: chạy lại không tạo bản trùng
    store = app.state.ephemeral
    real_purge = store.purge

    async def no_purge(owner):
        return None

    store.purge = no_purge
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE users SET email_verified_at = now() WHERE id = $1", uid)
    assert await migrate_to_db(app.state, f"u:{uid}", uid, org_id) == [cid]
    store.purge = real_purge
    assert await store.exists(f"u:{uid}")
    # request kế tiếp (đã xác minh) chuyển lười lần nữa -> không trùng, rồi xóa Redis
    lst = (await client.get("/api/v1/conversations", headers=h)).json()
    assert [c["id"] for c in lst] == [cid]
    assert await db_count(app, "SELECT count(*) FROM messages WHERE conversation_id = $1", cid) == 2
    assert await db_count(app, "SELECT count(*) FROM usage_events WHERE conversation_id = $1", cid) == 1
    assert not await store.exists(f"u:{uid}")
    assert await migrate_to_db(app.state, f"u:{uid}", uid, org_id) == []


async def test_migration_waits_for_concurrent_migration(app, client):
    """Tải lại trang sau khi xác minh: request không giành được khóa phải đợi request kia commit xong rồi mới đọc
    Postgres (trước đây trả về ngay -> GET /conversations/<id> song song bị 404)."""
    import asyncio

    u = await register(client)
    uid = u["user"]["id"]
    org_id = (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]
    lock = f"eph:u:{uid}:migrating"
    await app.state.redis.set(lock, "other-replica", ex=60)
    waiter = asyncio.create_task(migrate_to_db(app.state, f"u:{uid}", uid, org_id))
    await asyncio.sleep(0.3)
    assert not waiter.done()
    await app.state.redis.delete(lock)
    assert await asyncio.wait_for(waiter, 2) == []


async def test_ephemeral_caps(app, client):
    app.state.settings.EPHEMERAL_MAX_CONVERSATIONS = 1
    u = await register(client)
    assert (await client.post("/api/v1/conversations", headers=u["h"], json={})).status_code == 201
    r = await client.post("/api/v1/conversations", headers=u["h"], json={})
    assert r.status_code == 409 and r.json()["error"] == "conversation_limit"
