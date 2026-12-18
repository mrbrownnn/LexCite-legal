"""POST /events: sự kiện ẩn danh của trang công khai, ghi qua write-behind, không lưu IP/định danh."""
from __future__ import annotations

import pytest


async def _rows(app, name: str) -> list:
    async with app.state.db.system_tx() as conn:
        return await conn.fetch("SELECT name, path, locale, props FROM web_events WHERE name = $1 ORDER BY id", name)


async def _clear(app) -> None:
    async with app.state.db.system_tx() as conn:
        await conn.execute("DELETE FROM web_events")


async def test_event_written_behind(app, client):
    await _clear(app)
    r = await client.post("/api/v1/events", json={"name": "cta_click", "path": "/?email=a@b.vn#x", "locale": "en",
                                                  "props": {"cta": "hero_ask", "persona": "hr"}})
    assert r.status_code == 204
    await app.state.writebehind.drain()
    rows = await _rows(app, "cta_click")
    assert len(rows) == 1
    row = rows[0]
    assert row["path"] == "/"            # query string / fragment bị bỏ
    assert row["locale"] == "en" and row["props"] == {"cta": "hero_ask", "persona": "hr"}
    async with app.state.db.system_tx() as conn:
        cols = {c["column_name"] for c in await conn.fetch(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'web_events'")}
    assert not cols & {"ip", "user_id", "org_id", "user_agent"}


@pytest.mark.parametrize("bad", [
    {"name": "page_scroll"},
    {"name": "cta_click", "props": {"Bad-Key": "x"}},
    {"name": "cta_click", "props": {f"k{i}": "v" for i in range(9)}},
    {"name": "cta_click", "props": {"nested": {"a": 1}}},
    {"name": "cta_click", "locale": "fr"},
])
async def test_event_validation(client, bad):
    assert (await client.post("/api/v1/events", json=bad)).status_code == 422


async def test_event_rate_limited(app, client):
    from apps.api.routes.events import EVENTS_PER_MIN

    async for k in app.state.redis.scan_iter(match="rl:events:*"):
        await app.state.redis.delete(k)
    codes = [(await client.post("/api/v1/events", json={"name": "landing_view"})).status_code
             for _ in range(EVENTS_PER_MIN + 1)]
    assert codes[:EVENTS_PER_MIN] == [204] * EVENTS_PER_MIN
    assert codes[-1] == 429


async def test_purge_web_events(app):
    from apps.api.jobs import purge_web_events

    await _clear(app)
    async with app.state.db.system_tx() as conn:
        await conn.execute("INSERT INTO web_events (name, created_at) VALUES ('landing_view', now() - interval '200 days'),"
                           " ('landing_view', now())")
    assert await purge_web_events(app.state.db, 180) == 1
    assert len(await _rows(app, "landing_view")) == 1
