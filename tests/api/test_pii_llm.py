"""Câu hỏi đi vào pipeline/LLM đã được che PII; lịch sử hội thoại của người dùng giữ bản gốc."""
from __future__ import annotations

from tests.api.conftest import ask, new_conv, register

Q = "Tôi mất CCCD 079095001234, liên hệ 0912345678, thì làm lại ở đâu theo Luật Căn cước 26/2023/QH15?"


async def test_question_masked_before_llm(app, client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], cid, Q)
    assert r.status_code == 200, r.text
    understanding = next(d for e, d in events if e == "understanding")
    assert "079095001234" not in understanding["standalone_question"]
    assert "0912345678" not in understanding["standalone_question"]
    assert "[ID_NUMBER]" in understanding["standalone_question"]
    conv = (await client.get(f"/api/v1/conversations/{cid}", headers=u["h"])).json()
    assert conv["messages"][0]["content"] == Q
    await app.state.writebehind.drain()
