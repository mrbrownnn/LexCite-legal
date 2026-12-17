import time
from datetime import UTC, datetime, timedelta

import pyotp

from tests.api.conftest import PASSWORD, bearer, register

LEAD = {"name": "Nguyễn Văn A", "email": "a@congty.vn", "company": "Công ty Luật ABC", "team_size": 12,
        "message": "Cần báo giá cho 12 luật sư."}


async def make_admin(app, client) -> dict:
    """Người dùng is_admin đã bật 2FA, đăng nhập lại để có phiên hợp lệ."""
    u = await register(client)
    async with app.state.db.tx() as conn:
        await conn.execute("UPDATE users SET is_admin = true WHERE id = $1", u["user"]["id"])
    secret = (await client.post("/api/v1/auth/2fa/setup", headers=u["h"])).json()["secret"]
    totp = pyotp.TOTP(secret)
    assert (await client.post("/api/v1/auth/2fa/enable", headers=u["h"], json={"code": totp.now()})).status_code == 204
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD,
                                                       "totp_code": totp.at(time.time() + 30)})
    assert r.status_code == 200, r.text
    return u | {"h": bearer(r.json()["access_token"])}


async def _audit(app, org_id, action):
    async with app.state.db.system_tx() as conn:
        return await conn.fetch("SELECT user_id, detail FROM audit_log WHERE org_id = $1 AND action = $2", org_id, action)


async def test_lead_validation_and_rate_limit(app, client):
    r = await client.post("/api/v1/sales/leads", json=LEAD | {"email": "khong-phai-email"})
    assert r.status_code == 422 and r.json()["error"] == "validation_error"
    for bad in ({"name": "   "}, {"company": ""}, {"team_size": 0}, {"message": "x" * 2001}):
        assert (await client.post("/api/v1/sales/leads", json=LEAD | bad)).status_code == 422, bad
    outbox = app.state.email.outbox
    before = len(outbox)
    for _ in range(3):   # SALES_LEADS_PER_HOUR=3 trong test
        r = await client.post("/api/v1/sales/leads", json=LEAD)
        assert r.status_code == 201, r.text
    mails = [m for m in outbox[before:] if m.to == "sales@web.test"]
    assert len(mails) == 3 and "Công ty Luật ABC" in mails[0].text and "12" in mails[0].text
    r = await client.post("/api/v1/sales/leads", json=LEAD)
    assert r.status_code == 429 and r.json()["error"] == "rate_limited" and int(r.headers["Retry-After"]) >= 1


async def test_admin_lists_leads_and_sets_business(app, client, new_client):
    cu = new_client()
    u = await register(cu)
    org_id = (await cu.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]
    r = await cu.post("/api/v1/sales/leads", headers=u["h"], json=LEAD | {"email": u["email"]})
    assert r.status_code == 201
    lead_id = r.json()["id"]

    # Không phải quản trị viên -> 403; chưa đăng nhập -> 401
    assert (await cu.get("/api/v1/admin/leads", headers=u["h"])).status_code == 403
    assert (await cu.post(f"/api/v1/admin/orgs/{org_id}/plan", headers=u["h"],
                          json={"plan_id": "business"})).status_code == 403
    assert (await client.post(f"/api/v1/admin/orgs/{org_id}/plan", json={"plan_id": "business"})).status_code == 401

    admin = await make_admin(app, client)
    leads = (await client.get("/api/v1/admin/leads", headers=admin["h"])).json()
    lead = next(x for x in leads if x["id"] == lead_id)
    assert lead["org_id"] == org_id and lead["org_plan"] == "free" and lead["company"] == "Công ty Luật ABC"
    assert lead["team_size"] == 12 and lead["email"] == u["email"]

    # Kiểm tra dữ liệu vào
    h = admin["h"]
    assert (await client.post(f"/api/v1/admin/orgs/{org_id}/plan", headers=h, json={"plan_id": "vip"})).status_code == 422
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert (await client.post(f"/api/v1/admin/orgs/{org_id}/plan", headers=h,
                              json={"plan_id": "business", "expires_at": past})).status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await client.post(f"/api/v1/admin/orgs/{missing}/plan", headers=h,
                              json={"plan_id": "business"})).status_code == 404

    # Quyền lợi trước khi đặt gói
    assert (await cu.post("/api/v1/api-keys", headers=u["h"], json={"name": "x"})).status_code == 403
    expires = (datetime.now(UTC) + timedelta(days=365)).replace(microsecond=0)
    r = await client.post(f"/api/v1/admin/orgs/{org_id}/plan", headers=h,
                          json={"plan_id": "business", "expires_at": expires.isoformat()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["plan_id"] == "business" and body["provider"] == "manual" and body["status"] == "active"
    assert datetime.fromisoformat(body["current_period_end"]) == expires

    # Áp dụng ngay, không cần đăng nhập lại
    me = (await cu.get("/api/v1/me", headers=u["h"])).json()
    assert me["org"]["plan"] == "business" and me["entitlements"]["api_keys"] is True
    assert (await cu.post("/api/v1/api-keys", headers=u["h"], json={"name": "x"})).status_code == 201
    sub = (await cu.get("/api/v1/billing/subscription", headers=u["h"])).json()
    assert sub["provider"] == "manual"

    # Nhật ký kiểm toán: ai đặt, gói gì, đổi từ gói nào
    rows = await _audit(app, org_id, "admin_set_plan")
    assert len(rows) == 1 and str(rows[0]["user_id"]) == admin["user"]["id"]
    assert rows[0]["detail"]["plan_id"] == "business" and rows[0]["detail"]["expires_at"]
    change = await _audit(app, org_id, "plan_change")
    assert change[-1]["detail"]["new_plan"] == "business" and change[-1]["detail"]["provider"] == "manual"

    # Hết hạn -> về Free (ngay khi đọc gói, và job hằng ngày hạ hẳn)
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE subscriptions SET current_period_end = now() - interval '1 minute' "
                           "WHERE org_id = $1", org_id)
    app.state.entitlements.invalidate(org_id)
    assert (await cu.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "free"
    from apps.api.jobs import expire_manual

    assert await expire_manual(app.state.db) >= 1
    async with app.state.db.system_tx() as conn:
        assert await conn.fetchval("SELECT plan_id FROM subscriptions WHERE org_id = $1", org_id) == "free"
