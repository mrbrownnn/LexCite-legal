import time

import pyotp
import pytest

from tests.api.conftest import PASSWORD, QUESTION, bearer, register, set_business


@pytest.mark.parametrize(("question", "lang"), [(QUESTION, "vi"), ("What is the notice period for resignation?", "en")])
async def test_api_key_auth_and_revocation(app, client, new_client, question, lang):
    u = await register(client)
    r = await client.post("/api/v1/api-keys", headers=u["h"], json={"name": "tích hợp"})
    assert r.status_code == 403 and r.json()["feature"] == "api_keys"
    org_id = (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]
    await set_business(app, org_id)
    r = await client.post("/api/v1/api-keys", headers=u["h"], json={"name": "tích hợp"})
    assert r.status_code == 201
    key = r.json()["key"]
    assert key.startswith("lq_live_") and r.json()["prefix"] == key[:14]
    keys = (await client.get("/api/v1/api-keys", headers=u["h"])).json()
    assert len(keys) == 1 and "key" not in keys[0]

    ext = new_client()
    r = await ext.post("/api/v1/ask", headers=bearer(key), json={"question": question})
    assert r.status_code == 200, r.text
    assert r.json()["lang"] == lang
    assert r.json()["sources"] and r.json()["message_id"] and r.headers["X-RateLimit-Limit"] == "60"
    # API key không dùng được cho endpoint người dùng
    assert (await ext.get("/api/v1/me", headers=bearer(key))).status_code == 403
    assert (await ext.post("/api/v1/ask", headers=bearer("lq_live_" + "x" * 40), json={"question": QUESTION})
            ).status_code == 401
    await app.state.writebehind.drain()  # usage_events ghi trễ theo lô
    async with app.state.db.system_tx() as conn:
        n = await conn.fetchval("SELECT count(*) FROM usage_events WHERE api_key_id = $1", keys[0]["id"])
        actions = [r["action"] for r in await conn.fetch("SELECT action FROM audit_log WHERE org_id = $1", org_id)]
    assert n == 1 and "api_key_create" in actions
    assert (await client.delete(f"/api/v1/api-keys/{keys[0]['id']}", headers=u["h"])).status_code == 204
    r = await ext.post("/api/v1/ask", headers=bearer(key), json={"question": QUESTION})
    assert r.status_code == 401


async def test_admin_requires_2fa(app, client):
    u = await register(client)
    assert (await client.get("/api/v1/admin/stats", headers=u["h"])).status_code == 403
    async with app.state.db.tx() as conn:
        await conn.execute("UPDATE users SET is_admin = true WHERE id = $1", u["user"]["id"])
    r = await client.get("/api/v1/admin/stats", headers=u["h"])
    assert r.status_code == 403 and r.json().get("reason") == "2fa_required"
    secret = (await client.post("/api/v1/auth/2fa/setup", headers=u["h"])).json()["secret"]
    totp = pyotp.TOTP(secret)
    assert (await client.post("/api/v1/auth/2fa/enable", headers=u["h"], json={"code": totp.now()})).status_code == 204
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD,
                                                       "totp_code": totp.at(time.time() + 30)})
    h = bearer(r.json()["access_token"])
    r = await client.get("/api/v1/admin/stats", headers=h)
    assert r.status_code == 200 and r.json()["users"] >= 1 and "cost_by_day" in r.json()
    assert isinstance(r.json()["demo_data"], bool)
    r = await client.get("/api/v1/admin/users", headers=h, params={"q": u["email"]})
    assert r.status_code == 200 and r.json()[0]["email"] == u["email"]
    assert (await client.get("/api/v1/admin/costs?days=30", headers=h)).status_code == 200

    # phản hồi xấu -> eval
    conv = (await client.post("/api/v1/conversations", headers=h, json={})).json()["id"]
    sse = await client.post(f"/api/v1/conversations/{conv}/messages", headers=h, json={"content": QUESTION})
    mid = [line for line in sse.text.splitlines() if line.startswith("data:")][-1]
    import json

    mid = json.loads(mid[5:])["message_id"]
    await client.post(f"/api/v1/messages/{mid}/feedback", headers=h, json={"value": -1, "note": "sai"})
    fb = (await client.get("/api/v1/admin/feedback", headers=h)).json()
    assert any(f["message_id"] == mid and f["question"] == QUESTION for f in fb)
    assert (await client.post(f"/api/v1/admin/feedback/{mid}/to-eval", headers=h)).status_code == 204
    ec = (await client.get("/api/v1/admin/eval-candidates", headers=h)).json()
    assert any(e["question"] == QUESTION and e["note"] == "sai" for e in ec)
