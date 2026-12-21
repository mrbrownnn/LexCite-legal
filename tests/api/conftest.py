"""Hạ tầng test API: Postgres + Redis thật (container legal-test-pg / legal-test-redis).

Bỏ qua toàn bộ test API (kèm lý do) nếu không kết nối được Postgres/Redis, để `pytest -q` vẫn chạy được
khi không có Docker. Đổi địa chỉ bằng TEST_DATABASE_URL / TEST_REDIS_URL.
"""
from __future__ import annotations

import asyncio
import os
import re
import secrets
import uuid
from pathlib import Path

import pytest

ADMIN_URL = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:test@localhost:55432/legal_test")
REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://localhost:56379/0")
ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "mat-khau-thu-nghiem-123"


def _reachable() -> str | None:
    async def check():
        import asyncpg
        import redis.asyncio as aioredis

        conn = await asyncpg.connect(ADMIN_URL, timeout=3)
        await conn.close()
        r = aioredis.from_url(REDIS_URL, socket_connect_timeout=2)
        await r.ping()
        await r.aclose()

    try:
        asyncio.run(check())
        return None
    except Exception as exc:  # noqa: BLE001
        return f"Postgres/Redis test không truy cập được ({ADMIN_URL}, {REDIS_URL}): {exc.__class__.__name__}"


_SKIP = _reachable()


def pytest_collection_modifyitems(config, items):
    if _SKIP:
        marker = pytest.mark.skip(reason=_SKIP)
        for item in items:
            if "tests/api" in str(item.fspath):
                item.add_marker(marker)


@pytest.fixture(scope="session")
def database_url():
    import asyncpg

    from apps.api.migrate import migrate

    name = f"legal_api_test_{secrets.token_hex(4)}"
    base, _, _ = ADMIN_URL.rpartition("/")
    url = f"{base}/{name}"

    async def setup():
        conn = await asyncpg.connect(ADMIN_URL)
        await conn.execute(f'CREATE DATABASE "{name}"')
        await conn.close()
        await migrate(url)

    async def teardown():
        conn = await asyncpg.connect(ADMIN_URL)
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await conn.close()

    asyncio.run(setup())
    yield url
    asyncio.run(teardown())


@pytest.fixture(scope="session")
def keys_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("jwt-keys")


@pytest.fixture
def settings(database_url, keys_dir):
    from apps.api.settings import Settings

    return Settings(_env_file=None, ENV="test", DATABASE_URL=database_url, REDIS_URL=REDIS_URL,
                    JWT_KEYS_DIR=str(keys_dir), LLM_PROVIDER="offline", BILLING_PROVIDER="mock",
                    STRIPE_WEBHOOK_SECRET="whsec_test_secret", EMAIL_PROVIDER="console",
                    CORPUS_PATH=str(ROOT / "data" / "corpus.json"), CORS_ORIGINS="http://localhost:3000",
                    WEB_URL="http://web.test", API_URL="http://test", ADMIN_REQUIRE_2FA=True,
                    SALES_EMAIL="sales@web.test", SALES_LEADS_PER_HOUR=3,
                    # Mọi test chạy từ 127.0.0.1: giới hạn theo IP nới rộng (test riêng ở test_rate_limits.py).
                    IP_RATE_LIMIT_SCALE=1000, REGISTER_CHALLENGE_REQUIRED=False,
                    # Test cũ dùng tài khoản chưa xác minh như tài khoản thường (test riêng ở test_guest.py).
                    UNVERIFIED_EPHEMERAL=False,
                    WRITE_BEHIND_STREAM=f"wb:{database_url.rpartition('/')[2]}", WRITE_BEHIND_INTERVAL_MS=50)


@pytest.fixture
async def app(settings):
    import redis.asyncio as aioredis

    from apps.api.main import create_app

    # Không flushdb: Redis test có thể dùng chung với một lượt pytest khác chạy song song. Mọi test dùng người
    # dùng/tổ chức riêng (khóa riêng); chỉ xóa bộ đếm theo IP (chung cho 127.0.0.1): đăng nhập sai, form liên hệ.
    r = aioredis.from_url(REDIS_URL)
    for pattern in ("loginfail:ip:*", "leadrl:*", "rl:ip:*", "gq:ip:*", "conc:sse:*"):
        async for key in r.scan_iter(pattern):
            await r.delete(key)
    await r.aclose()
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        # Semantic cache dùng chung nằm trong DB của cả lượt test: mỗi test bắt đầu với cache rỗng như một app mới.
        async with application.state.db.system_tx() as conn:
            await conn.execute("DELETE FROM semantic_cache")
        yield application


@pytest.fixture
async def client(app):
    import httpx

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def new_client(app):
    """Tạo client riêng (cookie riêng) — mô phỏng thiết bị khác."""
    import httpx

    clients = []

    def make():
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        clients.append(c)
        return c

    yield make
    for c in clients:
        await c.aclose()


# ---------------------------------------------------------------------- helpers
def unique_email(prefix: str = "u") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def register(client, email: str | None = None, name: str = "Người dùng thử") -> dict:
    email = email or unique_email()
    r = await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "name": name})
    assert r.status_code == 201, r.text
    data = r.json()
    return {"email": email, "token": data["access_token"], "user": data["user"],
            "h": {"Authorization": f"Bearer {data['access_token']}"}}


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def parse_sse(text: str) -> list[tuple[str, dict]]:
    import json

    events = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        ev = re.search(r"^event: (.+)$", block, re.MULTILINE)
        data = re.search(r"^data: (.*)$", block, re.MULTILINE)
        events.append((ev.group(1) if ev else "message", json.loads(data.group(1)) if data else {}))
    return events


async def ask(client, h, conv_id: str, content: str = "", **extra):
    r = await client.post(f"/api/v1/conversations/{conv_id}/messages", headers=h, json={"content": content, **extra})
    return r, (parse_sse(r.text) if r.status_code == 200 else [])


async def new_conv(client, h) -> str:
    r = await client.post("/api/v1/conversations", headers=h, json={})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def upgrade(client, h, plan: str = "pro"):
    r = await client.post("/api/v1/billing/mock/complete", headers=h, json={"plan_id": plan})
    assert r.status_code == 204, r.text
    # token mới để claim plan cập nhật (quyền lợi vẫn đọc từ DB nên không bắt buộc)
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200, r.text
    return bearer(r.json()["access_token"])


async def set_business(app, org_id: str):
    from apps.api.billing.subscriptions import set_subscription

    async with app.state.db.tx() as conn:
        await set_subscription(conn, org_id, plan_id="business", status="active", provider="manual")
    app.state.entitlements.invalidate(org_id)


QUESTION = "Người lao động đơn phương chấm dứt hợp đồng lao động phải báo trước bao nhiêu ngày?"
