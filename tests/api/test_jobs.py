from apps.api.email import ConsoleEmailSender
from apps.api.jobs import daily
from tests.api.conftest import new_conv, register, upgrade


async def test_daily_purges_history_and_notifies_watches(app, client, new_client, settings):
    free = await register(client)
    cp = new_client()
    pro = await register(cp)
    hp = await upgrade(cp, pro["h"])
    old_free, fresh_free = await new_conv(client, free["h"]), await new_conv(client, free["h"])
    old_pro = await new_conv(cp, hp)
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE conversations SET updated_at = now() - interval '30 days' WHERE id = ANY($1::uuid[])",
                           [old_free, old_pro])
    # Theo dõi một điều khoản đã bị sửa đổi từ trước và một điều khoản chưa đổi: sửa đổi có sẵn không phải "thay đổi".
    assert (await cp.post("/api/v1/watches", headers=hp, json={"provision_id": "01/2090/QH99:D2:K1"})).status_code == 201
    assert (await cp.post("/api/v1/watches", headers=hp, json={"provision_id": "45/2019/QH14:D35:K1"})).status_code == 201
    watches = {w["provision_id"]: w for w in (await cp.get("/api/v1/watches", headers=hp)).json()}
    assert not watches["01/2090/QH99:D2:K1"]["changed"] and not watches["45/2019/QH14:D35:K1"]["changed"]
    outbox0 = ConsoleEmailSender()
    out = await daily(app.state.db, settings, email=outbox0, corpus=app.state.rag.pipeline.corpus)
    assert out["conversations_purged"] >= 1
    assert not [m for m in outbox0.outbox if m.to == pro["email"]]
    # Kho văn bản đổi sau khi theo dõi (dấu vân tay lúc tạo khác trạng thái hiện tại) -> báo.
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE provision_watches SET baseline = 'before-amendment' WHERE user_id = $1 "
                           "AND provision_id = '01/2090/QH99:D2:K1'", pro["user"]["id"])
    watches = {w["provision_id"]: w for w in (await cp.get("/api/v1/watches", headers=hp)).json()}
    assert watches["01/2090/QH99:D2:K1"]["changed"] and not watches["45/2019/QH14:D35:K1"]["changed"]

    outbox = ConsoleEmailSender()
    await daily(app.state.db, settings, email=outbox, corpus=app.state.rag.pipeline.corpus)
    assert (await client.get(f"/api/v1/conversations/{old_free}", headers=free["h"])).status_code == 404
    assert (await client.get(f"/api/v1/conversations/{fresh_free}", headers=free["h"])).status_code == 200
    assert (await cp.get(f"/api/v1/conversations/{old_pro}", headers=hp)).status_code == 200  # Pro giữ 365 ngày
    mails = [m for m in outbox.outbox if m.to == pro["email"]]
    assert len(mails) == 1 and "Điều 2" in mails[0].text
    # chạy lại không gửi trùng
    outbox2 = ConsoleEmailSender()
    await daily(app.state.db, settings, email=outbox2, corpus=app.state.rag.pipeline.corpus)
    assert not [m for m in outbox2.outbox if m.to == pro["email"]]


async def test_health(client):
    assert (await client.get("/healthz")).json() == {"status": "ok"}
    r = await client.get("/readyz")
    assert r.status_code == 200 and r.json()["db"] and r.json()["redis"] and r.json()["corpus"]
