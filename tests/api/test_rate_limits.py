"""Giới hạn tốc độ theo IP (sau proxy, IPv6 /64), Redis lỗi -> bucket cục bộ, chống bot khi đăng ký, bucket theo chi phí."""
from __future__ import annotations

import random

import pytest

from apps.api.metrics import LOCAL_COUNTERS
from tests.api.conftest import PASSWORD, register


def rand_ip() -> str:
    return f"198.18.{random.randint(0, 255)}.{random.randint(1, 254)}"


def rand_v6() -> str:
    return f"2001:db8:{random.randint(0, 0xffff):x}:{random.randint(0, 0xffff):x}"


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={"IP_RATE_LIMIT_SCALE": 1.0, "RL_PUBLIC_PER_MIN": 2, "RL_AUTH_PER_MIN": 3,
                                       "RL_REGISTER_PER_HOUR": 50, "RL_REGISTER_DOMAIN_PER_HOUR": 2,
                                       "RL_ANON_PER_MIN": 1000, "RL_AUTHED_IP_PER_MIN": 1000,
                                       "RL_GUEST_PER_MIN": 1000})


def xff(ip: str) -> dict:
    return {"X-Forwarded-For": ip}


async def test_public_reads_limited_per_ip(client):
    ip = rand_ip()
    for _ in range(2):
        r = await client.get("/api/v1/plans", headers=xff(ip))
        assert r.status_code == 200
        assert r.headers["X-RateLimit-Limit"] == "2"
    r = await client.get("/api/v1/plans", headers=xff(ip))
    assert r.status_code == 429
    assert r.json()["error"] == "rate_limited" and int(r.headers["Retry-After"]) >= 1
    assert r.headers["X-RateLimit-Remaining"] == "0"
    # IP khác không bị ảnh hưởng; client tự ghi IP giả bên trái chuỗi không thoát được giới hạn
    assert (await client.get("/api/v1/plans", headers=xff(rand_ip()))).status_code == 200
    assert (await client.get("/api/v1/plans", headers=xff(f"{rand_ip()}, {ip}"))).status_code == 429


async def test_ipv6_shares_bucket_per_64(client):
    prefix = rand_v6()
    assert (await client.get("/api/v1/plans", headers=xff(f"{prefix}::1"))).status_code == 200
    assert (await client.get("/api/v1/plans", headers=xff(f"{prefix}:abcd::9"))).status_code == 200
    assert (await client.get("/api/v1/plans", headers=xff(f"{prefix}:ffff::2"))).status_code == 429
    assert (await client.get("/api/v1/plans", headers=xff(f"{rand_v6()}::1"))).status_code == 200


async def test_forwarded_for_ignored_from_untrusted_peer(app, client):
    app.state.settings.TRUSTED_PROXIES = ["10.0.0.0/8"]  # 127.0.0.1 (peer của test) không còn tin cậy
    await app.state.redis.delete("rl:ip:auth:127.0.0.1")
    codes = [(await client.post("/api/v1/auth/refresh", headers=xff(rand_ip()))).status_code for _ in range(4)]
    assert codes[:3] == [401, 401, 401] and codes[3] == 429


async def test_redis_down_falls_back_to_local_bucket(app, client):
    async def broken(*a, **kw):
        raise ConnectionError("redis down")

    app.state.ratelimiter._script = broken
    before = LOCAL_COUNTERS.get("ratelimit_redis_fallback", 0)
    ip = rand_ip()
    codes = [(await client.get("/api/v1/plans", headers=xff(ip))).status_code for _ in range(3)]
    assert codes == [200, 200, 429]  # không đóng cả trang, vẫn giới hạn trong tiến trình
    assert LOCAL_COUNTERS["ratelimit_redis_fallback"] >= before + 3


async def test_sse_concurrency_slots(app):
    rl = app.state.ratelimiter
    key = f"sse:{rand_ip()}"
    assert await rl.acquire(key, 2) and await rl.acquire(key, 2)
    assert not await rl.acquire(key, 2)
    await rl.release(key)
    assert await rl.acquire(key, 2)


async def test_register_challenge_honeypot_and_domain_cap(app, client):
    app.state.settings.REGISTER_CHALLENGE_REQUIRED = True
    app.state.settings.REGISTER_CHALLENGE_MIN_SECONDS = 0
    domain = f"corp{random.randint(0, 10**9)}.vn"

    async def reg(i: int, **extra):
        body = {"email": f"u{i}@{domain}", "password": PASSWORD, "name": "x", **extra}
        return await client.post("/api/v1/auth/register", json=body, headers=xff(rand_ip()))

    r = await reg(0)
    assert r.status_code == 400 and r.json()["error"] == "challenge_failed"
    ch = (await client.get("/api/v1/auth/challenge", headers=xff(rand_ip()))).json()["challenge"]
    assert (await reg(1, challenge=ch, website="http://spam")).json()["error"] == "challenge_failed"
    ch = (await client.get("/api/v1/auth/challenge", headers=xff(rand_ip()))).json()["challenge"]
    assert (await reg(2, challenge=ch)).status_code == 201
    assert (await reg(3, challenge=ch)).json()["error"] == "challenge_failed"  # dùng một lần
    assert (await reg(4, challenge=ch[:-3] + "abc")).json()["error"] == "challenge_failed"
    ch = (await client.get("/api/v1/auth/challenge", headers=xff(rand_ip()))).json()["challenge"]
    r = await reg(5, challenge=ch)
    assert r.status_code == 201
    ch = (await client.get("/api/v1/auth/challenge", headers=xff(rand_ip()))).json()["challenge"]
    r = await reg(6, challenge=ch)
    assert r.status_code == 429 and r.json()["error"] == "rate_limited"  # 2 lần/giờ cho tên miền này


async def test_fallback_answers_cost_more(app, client):
    from apps.api.deps import AuthContext
    from apps.api.routes.chat import charge_fallback

    u = await register(client)
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    auth = AuthContext(user_id=u["user"]["id"], org_id=me["org"]["id"])
    rl = app.state.ratelimiter
    ents = await app.state.entitlements.all_for(auth.org_id)
    rate = int(ents["rate_per_minute"])
    before = (await rl.hit(f"user:{auth.user_id}", rate)).remaining
    await charge_fallback(app.state, auth)
    after = (await rl.hit(f"user:{auth.user_id}", rate)).remaining
    # trừ thêm WEIGHT - 1 lượt (cộng 1 lượt của lần hit kiểm tra, trừ phần nạp lại trong lúc chạy)
    assert before - after >= app.state.settings.FALLBACK_COST_WEIGHT - 1
