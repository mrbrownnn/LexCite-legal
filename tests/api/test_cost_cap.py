"""Trần chi phí LLM ngày áp dụng cho mọi đường: chat đăng nhập, khách, API công khai."""
from __future__ import annotations

import random

import pytest

from core.i18n_messages import msg
from tests.api.conftest import QUESTION, ask, bearer, new_conv, register, set_business


@pytest.fixture
def settings(settings):
    # Trần 0: luôn "đã chạm trần" mà không đụng tới bộ đếm chi phí chung trong Redis (test chạy song song).
    return settings.model_copy(update={"LLM_DAILY_COST_CAP_USD": 0.0})


async def test_chat_degrades_to_retrieval_only(app, client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 200, r.text
    final = events[-1][1]
    assert events[-1][0] == "final" and final["status"] == "retrieval_only"
    assert final["sources"] and final["answer"] == msg("retrieval_only", "vi")
    assert final.get("cost_usd", 0) == 0
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    assert me["usage"]["questions_today"] == 0   # không tính vào hạn mức
    await app.state.writebehind.drain()


async def test_chat_reject_mode_returns_503(app, client):
    app.state.settings = app.state.settings.model_copy(update={"LLM_COST_CAP_MODE": "reject"})
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r, _ = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 503 and r.json()["error"] == "llm_budget_exhausted"
    assert int(r.headers["Retry-After"]) > 0


async def test_public_api_returns_503(app, client, new_client):
    u = await register(client)
    org_id = (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]
    await set_business(app, org_id)
    key = (await client.post("/api/v1/api-keys", headers=u["h"], json={"name": "cap"})).json()["key"]
    r = await new_client().post("/api/v1/ask", headers=bearer(key), json={"question": QUESTION})
    assert r.status_code == 503 and r.json()["error"] == "llm_budget_exhausted"
    await app.state.writebehind.drain()


async def test_guest_degrades_to_retrieval_only(app, client):
    ip = f"198.19.{random.randint(0, 255)}.{random.randint(1, 254)}"
    g = (await client.post("/api/v1/guest/session", headers={"X-Forwarded-For": ip})).json()
    h = {"X-Guest-Token": g["guest_token"], "X-Forwarded-For": ip}
    cid = (await client.post("/api/v1/guest/conversations", headers=h, json={})).json()["id"]
    r = await client.post(f"/api/v1/guest/conversations/{cid}/messages", headers=h,
                          json={"content": QUESTION, "lang": "en"})
    assert r.status_code == 200, r.text
    assert '"status": "retrieval_only"' in r.text
    assert (await client.get("/api/v1/guest/usage", headers=h)).json()["remaining"] == g["remaining"]
