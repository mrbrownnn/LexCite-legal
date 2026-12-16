import json
import time

from apps.api.billing.webhooks import sign_payload
from apps.api.middleware.quota import day_key
from tests.api.conftest import QUESTION, ask, new_conv, register, upgrade


async def test_me_entitlements_per_plan(client):
    u = await register(client)
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    assert me["entitlements"] == {"questions_per_day": 10, "rate_per_minute": 3, "history_days": 7,
                                  "fallback_model": False, "private_docs": 0, "export": False, "members": 1,
                                  "api_keys": False, "watch_provisions": False}
    plans = (await client.get("/api/v1/plans")).json()
    assert [p["id"] for p in plans] == ["free", "pro", "business"]
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro"})
    assert r.json()["url"].endswith("/billing/mock?plan=pro")
    h = await upgrade(client, u["h"])
    me = (await client.get("/api/v1/me", headers=h)).json()
    assert me["org"]["plan"] == "pro"
    assert me["entitlements"]["questions_per_day"] == 200 and me["entitlements"]["export"] is True
    sub = (await client.get("/api/v1/billing/subscription", headers=h)).json()
    assert sub["plan_id"] == "pro" and sub["status"] == "active" and sub["provider"] == "mock"


async def test_rate_limit_free_plan(client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    for i in range(3):
        r, _ = await ask(client, u["h"], cid, QUESTION)
        assert r.status_code == 200
        assert r.headers["X-RateLimit-Remaining"] == str(2 - i)
    r, _ = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 429
    assert r.json()["error"] == "rate_limited" and int(r.headers["Retry-After"]) >= 1
    assert r.headers["X-RateLimit-Limit"] == "3" and r.headers["X-RateLimit-Remaining"] == "0"


async def test_daily_quota(app, client):
    u = await register(client)
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    await app.state.redis.set(f"quota:{me['org']['id']}:{day_key()}", 10)
    cid = await new_conv(client, u["h"])
    r, _ = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 429
    body = r.json()
    assert body["error"] == "quota_exceeded" and body["limit"] == 10 and body["reset_at"]


async def test_export_plan_required_then_pro(client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    _, events = await ask(client, u["h"], cid, QUESTION)
    mid = events[-1][1]["message_id"]
    r = await client.get(f"/api/v1/messages/{mid}/export?format=pdf", headers=u["h"])
    assert r.status_code == 403 and r.json() == {"error": "plan_required", "feature": "export",
                                                 "message": r.json()["message"]}
    r = await client.post("/api/v1/watches", headers=u["h"], json={"provision_id": "45/2019/QH14:D35:K1"})
    assert r.status_code == 403 and r.json()["feature"] == "watch_provisions"
    h = await upgrade(client, u["h"])
    r = await client.get(f"/api/v1/messages/{mid}/export?format=pdf", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    r = await client.get(f"/api/v1/messages/{mid}/export?format=docx", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    # giới hạn tốc độ của Pro (20/phút)
    r, _ = await ask(client, h, cid, QUESTION)
    assert r.headers["X-RateLimit-Limit"] == "20"


def _signed(event: dict, secret="whsec_test_secret", ts=None):
    payload = json.dumps(event).encode()
    return payload, {"Stripe-Signature": sign_payload(payload, secret, ts), "Content-Type": "application/json"}


async def test_stripe_webhook(app, client):
    u = await register(client)
    org_id = (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]
    event = {"id": f"evt_{time.time_ns()}", "type": "checkout.session.completed",
             "data": {"object": {"object": "checkout.session", "client_reference_id": org_id, "customer": "cus_test1",
                                 "subscription": "sub_test1", "metadata": {"org_id": org_id, "plan_id": "pro"}}}}
    url = "/api/v1/billing/webhook/stripe"
    payload, headers = _signed(event, secret="sai")
    assert (await client.post(url, content=payload, headers=headers)).status_code == 400
    payload, headers = _signed(event, ts=int(time.time()) - 600)
    assert (await client.post(url, content=payload, headers=headers)).status_code == 400
    payload, headers = _signed(event)
    r = await client.post(url, content=payload, headers=headers)
    assert r.status_code == 200 and r.json()["result"] == "processed"
    r = await client.post(url, content=payload, headers=headers)
    assert r.status_code == 200 and r.json()["result"] == "duplicate"
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "pro"

    # thanh toán thất bại -> past_due + ân hạn, vẫn giữ Pro
    failed = {"id": f"evt_{time.time_ns()}", "type": "invoice.payment_failed",
              "data": {"object": {"object": "invoice", "customer": "cus_test1", "subscription": "sub_test1"}}}
    payload, headers = _signed(failed)
    assert (await client.post(url, content=payload, headers=headers)).json()["result"] == "processed"
    sub = (await client.get("/api/v1/billing/subscription", headers=u["h"])).json()
    assert sub["status"] == "past_due" and sub["grace_until"] and sub["plan_id"] == "pro"

    # hết ân hạn -> job hạ về free, không xóa dữ liệu
    from apps.api.jobs import expire_grace

    async with app.state.db.tx() as conn:
        await conn.execute("UPDATE subscriptions SET grace_until = now() - interval '1 day' WHERE org_id = $1", org_id)
    assert await expire_grace(app.state.db) >= 1
    app.state.entitlements.invalidate(org_id)
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    assert me["org"]["plan"] == "free"
    async with app.state.db.tx() as conn:
        actions = [r["action"] for r in await conn.fetch("SELECT action FROM audit_log WHERE org_id = $1", org_id)]
    assert actions.count("plan_change") >= 3


async def test_quota_counter_rebuilt_from_usage_events(app, client):
    u = await register(client)
    org_id = (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]
    async with app.state.db.tenant_tx(org_id) as conn:
        for status in ["ok"] * 9 + ["llm_unavailable"]:
            await conn.execute("INSERT INTO usage_events (org_id, user_id, kind, status) VALUES ($1, $2, 'question', $3)",
                               org_id, u["user"]["id"], status)
        # hôm qua (giờ VN) không tính
        await conn.execute("INSERT INTO usage_events (org_id, user_id, kind, created_at) "
                           "VALUES ($1, $2, 'question', now() - interval '2 days')", org_id, u["user"]["id"])
    await app.state.redis.delete(f"quota:{org_id}:{day_key()}")  # mô phỏng Redis bị xóa
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["usage"]["questions_today"] == 9
    cid = await new_conv(client, u["h"])
    r, _ = await ask(client, u["h"], cid, QUESTION)  # câu thứ 10 của gói Free
    assert r.status_code == 200
    r, _ = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 429 and r.json()["error"] == "quota_exceeded"
