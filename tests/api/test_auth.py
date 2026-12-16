import re
import time

import jwt
import pyotp

from tests.api.conftest import PASSWORD, bearer, register, unique_email


async def test_register_login_me(client):
    u = await register(client)
    assert client.cookies.get("lq_refresh")
    r = await client.get("/api/v1/me", headers=u["h"])
    assert r.status_code == 200
    assert r.json()["user"]["email"] == u["email"] and r.json()["org"]["plan"] == "free"
    # trùng email
    r = await client.post("/api/v1/auth/register", json={"email": u["email"], "password": PASSWORD, "name": "x"})
    assert r.status_code == 409 and r.json()["error"] == "email_taken"
    # mật khẩu yếu
    r = await client.post("/api/v1/auth/register", json={"email": unique_email(), "password": "ngan", "name": "x"})
    assert r.status_code == 422 and r.json()["error"] == "weak_password"
    # đăng nhập
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD})
    assert r.status_code == 200 and r.json()["access_token"]
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": "sai-mat-khau-1"})
    assert r.status_code == 401 and r.json()["error"] == "invalid_credentials"
    # không có token
    r = await client.get("/api/v1/me")
    assert r.status_code == 401 and r.json()["error"] == "unauthorized"


async def test_refresh_rotation_and_reuse_after_grace_revokes_session(app, client):
    u = await register(client)
    old = client.cookies.get("lq_refresh")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    new = client.cookies.get("lq_refresh")
    assert new and new != old
    access2 = r.json()["access_token"]
    # token cũ được xoay quá cửa sổ ân hạn rồi bị dùng lại -> thu hồi cả phiên
    from apps.api.auth.sessions import hash_token

    async with app.state.db.tx() as conn:
        await conn.execute("UPDATE refresh_tokens SET used_at = now() - interval '5 minutes' WHERE token_hash = $1",
                           hash_token(old))
    client.cookies.set("lq_refresh", old, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    # token mới cũng không còn dùng được, access token bị chặn ngay
    client.cookies.set("lq_refresh", new, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    assert (await client.get("/api/v1/me", headers=bearer(access2))).status_code == 401
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 401


async def test_concurrent_refresh_from_two_tabs_keeps_session(client):
    import asyncio

    await register(client)
    cookie = client.cookies.get("lq_refresh")
    headers = {"Cookie": f"lq_refresh={cookie}"}
    client.cookies.clear()
    r1, r2 = await asyncio.gather(client.post("/api/v1/auth/refresh", headers=headers),
                                  client.post("/api/v1/auth/refresh", headers=headers))
    assert r1.status_code == 200 and r2.status_code == 200
    t1, t2 = r1.cookies.get("lq_refresh"), r2.cookies.get("lq_refresh")
    assert t1 and t2 and t1 != t2 and cookie not in (t1, t2)
    # cả hai tab tiếp tục dùng được, phiên không bị thu hồi
    for tok in (t1, t2):
        r = await client.post("/api/v1/auth/refresh", headers={"Cookie": f"lq_refresh={tok}"})
        assert r.status_code == 200
        assert (await client.get("/api/v1/me", headers=bearer(r.json()["access_token"]))).status_code == 200
    # tab thứ hai dùng lại token cũ ngay lập tức (trong cửa sổ) cũng không làm rơi phiên
    r = await client.post("/api/v1/auth/refresh", headers=headers)
    assert r.status_code == 200


async def test_logout_rejects_access_token_immediately(client):
    u = await register(client)
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 200
    r = await client.post("/api/v1/auth/logout", headers=u["h"])
    assert r.status_code == 204
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 401
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_alg_none_and_wrong_audience_rejected(app, client):
    u = await register(client)
    claims = jwt.decode(u["token"], options={"verify_signature": False})
    header = jwt.get_unverified_header(u["token"])
    # alg=none
    none_token = jwt.encode(claims, None, algorithm="none", headers={"kid": header["kid"]})
    assert (await client.get("/api/v1/me", headers=bearer(none_token))).status_code == 401
    # HS256 với khóa công khai làm secret (tấn công nhầm thuật toán)
    hs = jwt.encode(claims, "bi-mat-" * 8, algorithm="HS256", headers={"kid": header["kid"]})
    assert (await client.get("/api/v1/me", headers=bearer(hs))).status_code == 401
    # sai aud nhưng chữ ký đúng
    key = app.state.keys.current
    bad_aud = jwt.encode({**claims, "aud": "other"}, key.private, algorithm="EdDSA", headers={"kid": key.kid})
    assert (await client.get("/api/v1/me", headers=bearer(bad_aud))).status_code == 401
    bad_iss = jwt.encode({**claims, "iss": "evil"}, key.private, algorithm="EdDSA", headers={"kid": key.kid})
    assert (await client.get("/api/v1/me", headers=bearer(bad_iss))).status_code == 401
    expired = jwt.encode({**claims, "exp": int(time.time()) - 100}, key.private, algorithm="EdDSA",
                         headers={"kid": key.kid})
    assert (await client.get("/api/v1/me", headers=bearer(expired))).status_code == 401
    # token hợp lệ vẫn dùng được; JWKS công bố khóa
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 200
    jwks = (await client.get("/.well-known/jwks.json")).json()
    assert jwks["keys"][0]["kid"] == header["kid"] and jwks["keys"][0]["crv"] == "Ed25519"
    assert "d" not in jwks["keys"][0]


async def test_login_rate_limit(client):
    u = await register(client)
    for _ in range(5):
        r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": "sai-mat-khau-1"})
        assert r.status_code == 401
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD})
    assert r.status_code == 429 and r.json()["error"] == "rate_limited" and int(r.headers["Retry-After"]) > 0


async def test_totp_login(client):
    u = await register(client)
    r = await client.post("/api/v1/auth/2fa/setup", headers=u["h"])
    secret = r.json()["secret"]
    assert r.json()["otpauth_url"].startswith("otpauth://")
    totp = pyotp.TOTP(secret)
    r = await client.post("/api/v1/auth/2fa/enable", headers=u["h"], json={"code": "000000"})
    assert r.status_code == 400
    r = await client.post("/api/v1/auth/2fa/enable", headers=u["h"], json={"code": totp.now()})
    assert r.status_code == 204
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD})
    assert r.status_code == 401 and r.json()["error"] == "totp_required"
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD, "totp_code": "123456"})
    assert r.status_code == 401 and r.json()["error"] == "invalid_totp"
    code = totp.at(time.time() + 30)
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD, "totp_code": code})
    assert r.status_code == 200 and r.json()["user"]["totp_enabled"]
    # cùng mã không dùng lại được
    r = await client.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD, "totp_code": code})
    assert r.status_code == 401 and r.json()["error"] == "invalid_totp"


def _token_from(app, email: str, path: str) -> str:
    mail = [m for m in app.state.email.outbox if m.to == email and path in m.text][-1]
    return re.search(rf"{path}\?token=([\w-]+)", mail.text).group(1)


async def test_email_verify_and_password_reset(app, client, new_client):
    u = await register(client)
    token = _token_from(app, u["email"], "verify-email")
    assert (await client.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 204
    assert (await client.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 400  # một lần
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["user"]["email_verified"] is True

    # quên mật khẩu: luôn 202, kể cả email không tồn tại
    assert (await client.post("/api/v1/auth/forgot-password", json={"email": unique_email()})).status_code == 202
    assert (await client.post("/api/v1/auth/forgot-password", json={"email": u["email"]})).status_code == 202
    reset = _token_from(app, u["email"], "reset-password")
    new_pw = "mat-khau-moi-456"
    r = await client.post("/api/v1/auth/reset-password", json={"token": reset, "new_password": new_pw})
    assert r.status_code == 204
    assert (await client.post("/api/v1/auth/reset-password", json={"token": reset, "new_password": new_pw})).status_code == 400
    # mọi phiên cũ bị thu hồi
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 401
    c2 = new_client()
    assert (await c2.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD})).status_code == 401
    assert (await c2.post("/api/v1/auth/login", json={"email": u["email"], "password": new_pw})).status_code == 200


async def test_sessions_list_and_revoke_one_device(client, new_client):
    u = await register(client)
    laptop = new_client()
    r = await laptop.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD},
                          headers={"User-Agent": "Laptop"})
    laptop_h = bearer(r.json()["access_token"])
    sessions = (await client.get("/api/v1/sessions", headers=u["h"])).json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    other = next(s for s in sessions if not s["current"])
    assert other["user_agent"] == "Laptop"
    assert (await client.delete(f"/api/v1/sessions/{other['id']}", headers=u["h"])).status_code == 204
    assert (await laptop.get("/api/v1/me", headers=laptop_h)).status_code == 401
    assert (await laptop.post("/api/v1/auth/refresh")).status_code == 401
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 200
    # đăng xuất mọi thiết bị
    assert (await client.delete("/api/v1/sessions", headers=u["h"])).status_code == 204
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 401


async def test_change_password_revokes_other_sessions(client, new_client):
    u = await register(client)
    other = new_client()
    r = await other.post("/api/v1/auth/login", json={"email": u["email"], "password": PASSWORD})
    other_h = bearer(r.json()["access_token"])
    r = await client.post("/api/v1/me/change-password", headers=u["h"],
                          json={"current_password": PASSWORD, "new_password": "mat-khau-moi-789"})
    assert r.status_code == 204
    assert (await other.get("/api/v1/me", headers=other_h)).status_code == 401
    assert (await client.get("/api/v1/me", headers=u["h"])).status_code == 200


async def test_google_not_configured(client):
    r = await client.get("/api/v1/auth/google/start", follow_redirects=False)
    assert r.status_code == 404 and r.json()["error"] == "not_found"
