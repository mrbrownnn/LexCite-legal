"""Cổng năng lực theo gói phải fail-closed: một quyền bool KHÔNG khai báo trong gói thì bị TỪ CHỐI, không được mở.

Nếu `can()` trả True cho quyền thiếu (None) thì một gói cấu hình sai (ví dụ gói mới quên khai báo `api_keys`) sẽ
mở API công khai / xuất file / theo dõi văn bản cho mọi tổ chức dùng gói đó.
"""
from tests.api.conftest import register


async def _org_id(client, h) -> str:
    return (await client.get("/api/v1/me", headers=h)).json()["org"]["id"]


async def _assign_plan(app, org_id: str, plan_id: str, entitlements: dict[str, object]) -> None:
    """Tạo một gói chỉ gồm `entitlements` đã cho rồi gán tổ chức vào gói đó (bỏ cache quyền lợi)."""
    import json

    from apps.api.billing.subscriptions import set_subscription

    async with app.state.db.tx() as conn:
        await conn.execute(
            "INSERT INTO plans (id, name, public) VALUES ($1, $2, false) ON CONFLICT (id) DO NOTHING", plan_id, plan_id)
        for key, value in entitlements.items():
            await conn.execute(
                "INSERT INTO plan_entitlements (plan_id, key, value) VALUES ($1, $2, $3::jsonb) "
                "ON CONFLICT (plan_id, key) DO UPDATE SET value = EXCLUDED.value",
                plan_id, key, json.dumps(value))
        await set_subscription(conn, org_id, plan_id=plan_id, status="active", provider="manual")
    app.state.entitlements.invalidate()


async def test_missing_bool_entitlement_is_denied(app, client):
    u = await register(client)
    org_id = await _org_id(client, u["h"])
    svc = app.state.entitlements

    # Gói "paid-ish": có private_docs/members nhưng CỐ TÌNH thiếu các quyền bool api_keys / export / watch_provisions.
    await _assign_plan(app, org_id, "misconfigured_test", {"private_docs": 50, "members": 5})

    # Trước khi sửa: can() trả True cho quyền None -> mở quyền. Sau khi sửa: fail-closed -> False.
    assert await svc.can(org_id, "api_keys") is False
    assert await svc.can(org_id, "export") is False
    assert await svc.can(org_id, "watch_provisions") is False
    # Hạn mức dạng số không bị ảnh hưởng.
    assert await svc.limit(org_id, "private_docs") == 50
    assert await svc.limit(org_id, "members") == 5


async def test_missing_api_keys_entitlement_blocks_endpoint(app, client):
    """End-to-end: gói thiếu quyền `api_keys` thì POST /api-keys phải 403 plan_required (không được tạo key)."""
    u = await register(client)
    org_id = await _org_id(client, u["h"])
    await _assign_plan(app, org_id, "no_apikeys_test", {"private_docs": 10})

    # token mới để chắc chắn quyền (plan) được đọc lại; quyền lợi vẫn đọc từ DB theo org nên không bắt buộc.
    r = await client.post("/api/v1/api-keys", headers=u["h"], json={"name": "k"})
    assert r.status_code == 403, r.text
    assert r.json()["error"] == "plan_required" and r.json()["feature"] == "api_keys"
