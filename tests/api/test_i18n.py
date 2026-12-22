"""Giao diện song ngữ: bundle bản dịch, lỗi theo ngôn ngữ, locale người dùng, email, chat lang, trang quản trị."""
import uuid

from apps.api.i18n import load_seed, sync_seed
from tests.api.conftest import PASSWORD, ask, bearer, new_conv, register, unique_email
from tests.api.test_sales import make_admin

EN = {"Accept-Language": "en-US,en;q=0.9"}


async def test_bundle_etag_and_cache(client):
    r = await client.get("/api/v1/i18n/en")
    assert r.status_code == 200
    data = r.json()
    seed = load_seed()
    assert data["locale"] == "en" and set(data["messages"]) == set(seed)
    assert data["messages"]["err.notFound"] == seed["err.notFound"]["en"]
    etag = r.headers["ETag"]
    assert etag == f'"{data["version"]}"' and "max-age" in r.headers["Cache-Control"]
    assert (await client.get("/api/v1/i18n/en", headers={"If-None-Match": etag})).status_code == 304
    vi = (await client.get("/api/v1/i18n/vi")).json()
    assert vi["version"] != data["version"] and vi["messages"]["err.notFound"] == seed["err.notFound"]["vi"]
    r = await client.get("/api/v1/i18n/fr")
    assert r.status_code == 404 and r.json()["error"] == "not_found"


async def test_error_message_follows_accept_language_and_user_locale(client):
    u = await register(client)
    missing = f"/api/v1/conversations/{uuid.uuid4()}"
    r = await client.get(missing, headers=u["h"])
    assert r.json() == {"error": "not_found", "message": load_seed()["err.conversationNotFound"]["vi"]}
    r = await client.get(missing, headers=u["h"] | EN)
    assert r.json() == {"error": "not_found", "message": "Conversation not found."}
    # Mã lỗi ổn định, chỉ message đổi; lỗi validation của FastAPI cũng dịch
    r = await client.post("/api/v1/auth/login", json={"email": "x"}, headers=EN)
    assert r.status_code == 422 and r.json()["error"] == "validation_error"
    assert r.json()["message"] == load_seed()["err.validation"]["en"]

    # Đổi ngôn ngữ trong hồ sơ -> token mới mang locale -> không có Accept-Language vẫn ra tiếng Anh
    r = await client.patch("/api/v1/me", headers=u["h"], json={"locale": "en"})
    assert r.status_code == 200 and r.json()["locale"] == "en" and r.json()["name"]
    assert (await client.patch("/api/v1/me", headers=u["h"], json={"locale": "fr"})).status_code == 422
    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    assert me["user"]["locale"] == "en"
    r = await client.post("/api/v1/auth/refresh")
    h = bearer(r.json()["access_token"])
    assert r.json()["user"]["locale"] == "en"
    assert (await client.get(missing, headers=h)).json()["message"] == "Conversation not found."
    # Đổi tên không làm mất locale
    r = await client.patch("/api/v1/me", headers=h, json={"name": "Alice"})
    assert r.json()["name"] == "Alice" and r.json()["locale"] == "en"


async def test_emails_use_user_locale(app, client, new_client):
    outbox = app.state.email.outbox
    email = unique_email("en")
    r = await client.post("/api/v1/auth/register", headers=EN,
                          json={"email": email, "password": PASSWORD, "name": "Bob"})
    assert r.status_code == 201 and r.json()["user"]["locale"] == "en"
    mail = [m for m in outbox if m.to == email][-1]
    assert mail.subject == "Verify your email" and mail.text.startswith("Hi Bob,") and "/verify-email?token=" in mail.text

    vi_email = unique_email("vi")
    await register(new_client(), vi_email)
    mail = [m for m in outbox if m.to == vi_email][-1]
    assert mail.subject == load_seed()["email.verify.subject"]["vi"]

    assert (await client.post("/api/v1/auth/forgot-password", json={"email": email})).status_code == 202
    mail = [m for m in outbox if m.to == email][-1]
    assert mail.subject == "Reset your password" and "/reset-password?token=" in mail.text


async def test_chat_lang_is_stored_and_answers_render(client):
    u = await register(client)
    conv = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], conv, "How many days' notice must an employee give to resign?")
    assert r.status_code == 200
    final = next(d for e, d in events if e == "final")
    detail = (await client.get(f"/api/v1/conversations/{conv}", headers=u["h"])).json()
    assert [m["lang"] for m in detail["messages"]] == ["en", "en"]
    assert detail["messages"][1]["id"] == final["message_id"]
    assert final["lang"] == "en"
    # Không gửi lang -> theo ngôn ngữ câu hỏi, kể cả khi locale khác
    await client.patch("/api/v1/me", headers=u["h"], json={"locale": "en"})
    conv2 = await new_conv(client, u["h"] | EN)
    assert (await client.get(f"/api/v1/conversations/{conv2}", headers=u["h"])).json()["title"] == "New conversation"
    await ask(client, u["h"], conv2, "Thời gian thử việc tối đa là bao lâu?")
    detail = (await client.get(f"/api/v1/conversations/{conv2}", headers=u["h"])).json()
    assert detail["messages"][0]["lang"] == "vi" and detail["title"].startswith("Thời gian thử việc")
    conv3 = await new_conv(client, u["h"])
    _, events = await ask(client, u["h"], conv3, "What is the notice period?", lang="vi")
    assert next(d for e, d in events if e == "final")["lang"] == "vi"
    assert (await ask(client, u["h"], conv2, "x", lang="de"))[0].status_code == 422


async def test_admin_i18n_list_edit_validate_and_reset(app, client):
    admin = await make_admin(app, client)
    h = admin["h"]
    u = await register(client)
    assert (await client.get("/api/v1/admin/i18n", headers=u["h"])).status_code == 403

    data = (await client.get("/api/v1/admin/i18n", headers=h, params={"q": "err.questionTooLong"})).json()
    item = next(i for i in data["items"] if i["key"] == "err.questionTooLong")
    assert data["locales"] == ["vi", "en"] and item["placeholders"] == {"vi": ["max"], "en": ["max"]}
    assert not item["missing"] and not item["changed"]

    key = "err.questionTooLong"
    # Placeholder phải khớp ngôn ngữ còn lại
    r = await client.put("/api/v1/admin/i18n", headers=h, json={"locale": "en", "key": key, "value": "Too long."})
    assert r.status_code == 422 and r.json()["expected"] == ["max"]
    r = await client.put("/api/v1/admin/i18n", headers=h, json={"locale": "en", "key": key, "value": "{n} max"})
    assert r.status_code == 422
    assert (await client.put("/api/v1/admin/i18n", headers=h,
                             json={"locale": "en", "key": "nope.key", "value": "x"})).status_code == 404
    assert (await client.put("/api/v1/admin/i18n", headers=h,
                             json={"locale": "en", "key": key, "value": "  "})).status_code == 422

    before = (await client.get("/api/v1/i18n/en")).json()
    r = await client.put("/api/v1/admin/i18n", headers=h,
                         json={"locale": "en", "key": key, "value": "Question too long: {max} characters max."})
    assert r.status_code == 200 and r.json()["changed"] == ["en"] and r.json()["source"]["en"] == "admin"
    after = (await client.get("/api/v1/i18n/en")).json()
    assert after["version"] != before["version"]
    assert after["messages"][key] == "Question too long: {max} characters max."
    # Lỗi API dùng ngay bản đã sửa
    conv = await new_conv(client, u["h"])
    r, _ = await ask(client, u["h"] | EN, conv, "x" * 2001)
    assert r.json()["message"] == "Question too long: 2000 characters max."
    changed = (await client.get("/api/v1/admin/i18n", headers=h, params={"filter": "changed"})).json()["items"]
    assert [i["key"] for i in changed] == [key]
    async with app.state.db.system_tx() as conn:
        logs = await conn.fetch("SELECT detail FROM audit_log WHERE action = 'i18n_edit' AND user_id = $1",
                                admin["user"]["id"])
        # Chạy lại seed (migrate) không ghi đè bản quản trị viên đã sửa
        await sync_seed(conn)
        assert await conn.fetchval("SELECT value FROM ui_messages WHERE locale = 'en' AND key = $1", key) \
            == "Question too long: {max} characters max."
    assert logs and logs[-1]["detail"]["key"] == key and logs[-1]["detail"]["locale"] == "en"

    r = await client.put("/api/v1/admin/i18n", headers=h, json={"locale": "en", "key": key, "reset": True})
    assert r.status_code == 200 and r.json()["values"]["en"] == load_seed()[key]["en"] and not r.json()["changed"]
