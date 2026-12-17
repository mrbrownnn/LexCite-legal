from tests.api.conftest import QUESTION, ask, new_conv, register, upgrade


async def test_chat_sse_end_to_end_and_persistence(app, client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["X-RateLimit-Limit"] == "3"
    types = [t for t, _ in events]
    assert types[0] == "user_message" and types[1] == "understanding"
    assert types.index("sources") < types.index("token") < types.index("final") == len(types) - 1
    final = events[-1][1]
    assert final["message_id"] and final["sources"] and final["status"] in ("ok", "partially_verified")
    assert "45 ngày" in final["answer"] and "trace" not in final and "usage" not in final
    streamed = "".join(d["text"] for t, d in events if t == "token")
    assert streamed.strip()

    conv = (await client.get(f"/api/v1/conversations/{cid}", headers=u["h"])).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["id"] == final["message_id"]
    assert conv["messages"][1]["payload"]["sources"][0]["dieu_id"] == final["sources"][0]["dieu_id"]
    assert conv["title"].startswith("Người lao động")
    lst = (await client.get("/api/v1/conversations", headers=u["h"])).json()
    assert lst[0]["id"] == cid
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    assert me["usage"]["questions_today"] == 1
    await app.state.writebehind.drain()  # usage_events ghi trễ theo lô
    async with app.state.db.system_tx() as conn:
        ue = await conn.fetchrow("SELECT * FROM usage_events WHERE conversation_id = $1", cid)
    assert ue["kind"] == "question" and ue["model"] == "offline" and ue["latency_ms"] is not None

    # câu hỏi quá dài, câu hỏi rỗng
    r, _ = await ask(client, u["h"], cid, "a" * 2001)
    assert r.status_code == 422
    # feedback
    r = await client.post(f"/api/v1/messages/{final['message_id']}/feedback", headers=u["h"],
                          json={"value": -1, "note": "thiếu căn cứ"})
    assert r.status_code == 204


async def test_edit_message_and_regenerate(client):
    u = await register(client)
    h = await upgrade(client, u["h"])
    cid = await new_conv(client, h)
    await ask(client, h, cid, QUESTION)
    _, ev2 = await ask(client, h, cid, "Thời giờ làm việc bình thường là bao nhiêu giờ?")
    q2_id = ev2[0][1]["id"]
    # sửa câu hỏi thứ hai
    r, ev3 = await ask(client, h, cid, "Làm thêm giờ tối đa bao nhiêu giờ?", edit_message_id=q2_id)
    assert r.status_code == 200 and ev3[-1][0] == "final"
    msgs = (await client.get(f"/api/v1/conversations/{cid}", headers=h)).json()["messages"]
    assert [m["content"] for m in msgs if m["role"] == "user"] == [QUESTION, "Làm thêm giờ tối đa bao nhiêu giờ?"]
    assert len(msgs) == 4
    # tạo lại câu trả lời cuối
    r, ev4 = await ask(client, h, cid, "", regenerate=True)
    assert r.status_code == 200 and ev4[-1][0] == "final"
    msgs = (await client.get(f"/api/v1/conversations/{cid}", headers=h)).json()["messages"]
    assert len(msgs) == 4 and msgs[-1]["id"] == ev4[-1][1]["message_id"]
    assert msgs[-2]["content"] == "Làm thêm giờ tối đa bao nhiêu giờ?"


async def test_share_link_public_read(client, new_client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    await ask(client, u["h"], cid, QUESTION)
    r = await client.post(f"/api/v1/conversations/{cid}/share", headers=u["h"])
    assert r.status_code == 200
    token = r.json()["token"]
    assert r.json()["url"].endswith(f"/share/{token}")
    anon = new_client()
    r = await anon.get(f"/api/v1/share/{token}")
    assert r.status_code == 200 and len(r.json()["messages"]) == 2
    assert (await anon.get("/api/v1/share/khong-ton-tai")).status_code == 404
    assert (await anon.get(f"/api/v1/conversations/{cid}")).status_code == 401


async def test_conversation_crud(client):
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r = await client.patch(f"/api/v1/conversations/{cid}", headers=u["h"], json={"title": "Hợp đồng"})
    assert r.json()["title"] == "Hợp đồng"
    assert (await client.delete(f"/api/v1/conversations/{cid}", headers=u["h"])).status_code == 204
    assert (await client.get(f"/api/v1/conversations/{cid}", headers=u["h"])).status_code == 404
