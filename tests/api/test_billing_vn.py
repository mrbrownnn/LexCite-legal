"""Thanh toán trong nước theo kỳ trả trước: PayOS webhook, VNPay IPN/Return, đối soát, ân hạn/hạ gói, nhắc gia hạn,
hóa đơn điện tử (thử lại, idempotent), hoàn tiền thủ công."""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from apps.api.billing import gateways as gateways_mod
from apps.api.billing.einvoice import MockEInvoiceProvider, SePayEInvoiceProvider, process_invoices
from apps.api.billing.payos import data_signature
from apps.api.billing.vnpay import sign
from tests.api.conftest import register

PAYOS_KEY = "checksum-test-key"
VNP_SECRET = "VNPAYTESTSECRET"
VNP_TMN = "TESTTMN1"


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={
        "PAYOS_CLIENT_ID": "cid", "PAYOS_API_KEY": "akey", "PAYOS_CHECKSUM_KEY": PAYOS_KEY,
        "VNPAY_TMN_CODE": VNP_TMN, "VNPAY_HASH_SECRET": VNP_SECRET, "ADMIN_REQUIRE_2FA": False,
        "EINVOICE_PROVIDER": "mock", "EINVOICE_VAT_RATE": "KCT"})


class FakePayOS:
    """httpx.MockTransport đóng vai API PayOS (ký phản hồi như PayOS)."""

    def __init__(self):
        self.created: list[dict] = []
        self.status: dict[int, str] = {}

    def __call__(self, req: httpx.Request) -> httpx.Response:
        assert req.headers["x-client-id"] == "cid" and req.headers["x-api-key"] == "akey"
        if req.method == "POST" and req.url.path == "/v2/payment-requests":
            body = json.loads(req.content)
            self.created.append(body)
            data = {"bin": "970422", "accountNumber": "1234", "accountName": "HOI LUAT", "amount": body["amount"],
                    "description": body["description"], "orderCode": body["orderCode"], "currency": "VND",
                    "paymentLinkId": f"plink{body['orderCode']}", "status": "PENDING",
                    "checkoutUrl": f"https://pay.payos.vn/web/plink{body['orderCode']}", "qrCode": "000201010212VIETQR"}
        elif req.method == "GET" and req.url.path.startswith("/v2/payment-requests/"):
            code = int(req.url.path.rsplit("/", 1)[1])
            st = self.status.get(code, "PENDING")
            amount = next(c["amount"] for c in self.created if c["orderCode"] == code)
            data = {"id": f"plink{code}", "orderCode": code, "amount": amount,
                    "amountPaid": amount if st == "PAID" else 0, "amountRemaining": 0, "status": st,
                    "createdAt": "2026-01-01T00:00:00+07:00", "transactions": [{"reference": "FT123"}] if st == "PAID" else []}
        elif req.method == "POST" and req.url.path.endswith("/cancel"):
            data = {"status": "CANCELLED"}
        else:
            return httpx.Response(404, json={"code": "404", "desc": "not found"})
        return httpx.Response(200, json={"code": "00", "desc": "success", "data": data,
                                         "signature": data_signature(data, PAYOS_KEY)})


@pytest.fixture
def fake_payos(monkeypatch):
    fake = FakePayOS()
    real = gateways_mod.make_gateway

    def patched(settings, provider, *, transport=None):
        return real(settings, provider, transport=transport or httpx.MockTransport(fake))

    monkeypatch.setattr(gateways_mod, "make_gateway", patched)
    import apps.api.billing.orders as orders_mod
    import apps.api.routes.billing_vn as routes_mod

    monkeypatch.setattr(orders_mod, "make_gateway", patched)
    monkeypatch.setattr(routes_mod, "make_gateway", patched)
    return fake


async def _org(client, u) -> str:
    return (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["id"]


def payos_webhook(order_code: int, amount: int, *, ref="FT123", link=None, key=PAYOS_KEY) -> dict:
    data = {"orderCode": order_code, "amount": amount, "description": f"HL{order_code}", "accountNumber": "1234",
            "reference": ref, "transactionDateTime": "2026-01-01 10:00:00", "currency": "VND",
            "paymentLinkId": link or f"plink{order_code}", "code": "00", "desc": "success",
            "counterAccountBankId": "", "counterAccountBankName": "", "counterAccountName": "",
            "counterAccountNumber": "", "virtualAccountName": "", "virtualAccountNumber": ""}
    return {"code": "00", "desc": "success", "success": True, "data": data, "signature": data_signature(data, key)}


async def _wait_invoice(app, order_code: int, status="issued", timeout=5.0) -> dict:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        async with app.state.db.system_tx() as conn:
            row = await conn.fetchrow("SELECT i.* FROM invoices i JOIN payment_orders o ON o.id = i.order_id "
                                      "WHERE o.order_code = $1", order_code)
        if row is not None and row["status"] == status:
            return dict(row)
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"hóa đơn {order_code}: {dict(row) if row else None}")
        await asyncio.sleep(0.05)


async def test_options_and_buyer_validation(client):
    u = await register(client)
    opts = (await client.get("/api/v1/billing/options", headers=u["h"])).json()
    assert {m["id"]: m["available"] for m in opts["methods"]} == {"payos": True, "vnpay": True, "card": True}
    assert [(p["months"], p["price_vnd"]) for p in opts["periods"]] == [(1, 149000), (3, 399000), (12, 1490000)]
    bad = {"plan_id": "pro", "method": "payos", "months": 3,
           "buyer": {"type": "company", "company_name": "Cty A", "tax_code": "0100109107", "address": "HN",
                     "email": "ketoan@a.vn"}}
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json=bad)
    assert r.status_code == 422 and r.json()["field"] == "tax_code"
    bad["buyer"]["tax_code"] = "0100109106"
    bad["buyer"]["address"] = ""
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json=bad)
    assert r.status_code == 422 and r.json()["field"] == "address"
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "payos",
                                                                           "months": 2})
    assert r.status_code == 422
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "business", "method": "vnpay"})
    assert r.status_code == 422


async def test_payos_checkout_webhook_replay_tamper_amount(app, client, fake_payos):
    u = await register(client)
    org_id = await _org(client, u)
    buyer = {"type": "company", "company_name": "Công ty TNHH Sao Mai", "tax_code": "0101243150",
             "address": "1 Tràng Tiền, Hà Nội", "email": "ketoan@saomai.vn"}
    r = await client.post("/api/v1/billing/checkout", headers=u["h"],
                          json={"plan_id": "pro", "method": "payos", "months": 3, "buyer": buyer})
    assert r.status_code == 200, r.text
    co = r.json()
    code = co["order_code"]
    assert co["url"] == f"http://web.test/billing/pay/{code}" and co["amount_vnd"] == 399000 and co["provider"] == "payos"
    sent = fake_payos.created[-1]
    assert sent["amount"] == 399000 and sent["buyerTaxCode"] == "0101243150" and len(sent["description"]) <= 9
    # bấm lại khi đơn còn hạn: cùng đơn, không tạo link mới
    r2 = await client.post("/api/v1/billing/checkout", headers=u["h"],
                           json={"plan_id": "pro", "method": "payos", "months": 3, "buyer": buyer})
    assert r2.json()["order_code"] == code and len(fake_payos.created) == 1
    order = (await client.get(f"/api/v1/billing/orders/{code}", headers=u["h"])).json()
    assert order["status"] == "pending" and order["qr_code"] == "000201010212VIETQR"
    profile = (await client.get("/api/v1/billing/profile", headers=u["h"])).json()
    assert profile["tax_code"] == "0101243150"

    url = "/api/v1/billing/webhook/payos"
    # chữ ký sai / dữ liệu bị sửa sau khi ký
    tampered = payos_webhook(code, 399000)
    tampered["data"]["amount"] = 1000
    assert (await client.post(url, json=tampered)).status_code == 400
    assert (await client.post(url, json=payos_webhook(code, 399000, key="wrong"))).status_code == 400
    # ký đúng nhưng sai số tiền: không kích hoạt
    r = await client.post(url, json=payos_webhook(code, 3990, ref="FTLOW"))
    assert r.status_code == 200 and r.json()["result"] == "amount_mismatch"
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "free"
    # payload mẫu "confirm-webhook" của PayOS (đơn không tồn tại): vẫn 2xx
    r = await client.post(url, json=payos_webhook(123, 3000))
    assert r.status_code == 200 and r.json()["result"] == "ignored"
    # đúng
    ok = payos_webhook(code, 399000)
    r = await client.post(url, json=ok)
    assert r.status_code == 200 and r.json()["result"] == "processed"
    # phát lại y hệt / cùng giao dịch: không cộng thêm kỳ
    assert (await client.post(url, json=ok)).json()["result"] == "duplicate"
    r = await client.post(url, json=payos_webhook(code, 399000, ref="FT999"))
    assert r.json()["result"] == "duplicate"

    me = (await client.get("/api/v1/me", headers=u["h"])).json()
    assert me["org"]["plan"] == "pro"
    sub = (await client.get("/api/v1/billing/subscription", headers=u["h"])).json()
    end = datetime.fromisoformat(sub["current_period_end"])
    assert sub["provider"] == "payos" and sub["status"] == "active"
    assert timedelta(days=88) < end - datetime.now(UTC) < timedelta(days=93)
    inv = await _wait_invoice(app, code)
    assert inv["reference_code"] == f"HL{code}" and inv["vat_rate"] == "KCT" and inv["total_vnd"] == 399000
    assert inv["buyer"]["tax_code"] == "0101243150" and inv["emailed_at"] is not None
    assert any(e.to == "ketoan@saomai.vn" for e in app.state.email.outbox)
    hist = (await client.get("/api/v1/billing/history", headers=u["h"])).json()
    assert hist[0]["order_code"] == code and hist[0]["status"] == "paid"
    assert hist[0]["invoice"]["status"] == "issued" and hist[0]["invoice"]["pdf_url"]
    pdf = await client.get(urlsplit(hist[0]["invoice"]["pdf_url"]).path + "?" + urlsplit(hist[0]["invoice"]["pdf_url"]).query)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert (await client.get("/api/v1/billing/invoices/pdf?token=x.y")).status_code == 404

    # gia hạn khi còn hạn: kỳ mới nối tiếp
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "payos", "months": 1})
    code2 = r.json()["order_code"]
    assert (await client.post(url, json=payos_webhook(code2, 149000, ref="FT2"))).json()["result"] == "processed"
    sub2 = (await client.get("/api/v1/billing/subscription", headers=u["h"])).json()
    end2 = datetime.fromisoformat(sub2["current_period_end"])
    assert end2.month == (end.month % 12) + 1 or end2 > end + timedelta(days=27)
    async with app.state.db.system_tx() as conn:
        assert await conn.fetchval("SELECT count(*) FROM invoices WHERE org_id = $1", org_id) == 2


async def test_vnpay_checkout_ipn_and_return(app, client):
    u = await register(client)
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "vnpay",
                                                                           "months": 1})
    assert r.status_code == 200, r.text
    co = r.json()
    code = co["order_code"]
    assert co["provider"] == "vnpay" and co["url"].startswith("https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?")
    q = dict(parse_qsl(urlsplit(co["url"]).query))
    assert q["vnp_Amount"] == "14900000" and q["vnp_TxnRef"] == str(code) and q["vnp_TmnCode"] == VNP_TMN
    from apps.api.billing.vnpay import verify_params

    verify_params(q, VNP_SECRET)  # URL được ký đúng

    def ipn(**over):
        p = {"vnp_Amount": "14900000", "vnp_BankCode": "NCB", "vnp_BankTranNo": "VNP1", "vnp_CardType": "ATM",
             "vnp_OrderInfo": f"Thanh toan don hang {code}", "vnp_PayDate": "20260101100000", "vnp_ResponseCode": "00",
             "vnp_TmnCode": VNP_TMN, "vnp_TransactionNo": "1422", "vnp_TransactionStatus": "00",
             "vnp_TxnRef": str(code)} | over
        p["vnp_SecureHash"] = sign(p, VNP_SECRET)
        return p

    url = "/api/v1/billing/ipn/vnpay"
    tampered = ipn()
    tampered["vnp_Amount"] = "100"
    assert (await client.get(url, params=tampered)).json() == {"RspCode": "97", "Message": "Invalid signature"}
    assert (await client.get(url, params=ipn(vnp_TxnRef="999999999"))).json()["RspCode"] == "01"
    assert (await client.get(url, params=ipn(vnp_Amount="100000"))).json()["RspCode"] == "04"
    assert (await client.get(url, params=ipn())).json() == {"RspCode": "00", "Message": "Confirm Success"}
    assert (await client.get(url, params=ipn())).json()["RspCode"] == "02"          # VNPay gọi lại
    assert (await client.get(url, params=ipn(vnp_TransactionNo="1423"))).json()["RspCode"] == "02"
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "pro"

    ret = await client.get("/api/v1/billing/return/vnpay", headers=u["h"], params=ipn())
    assert ret.status_code == 200 and ret.json()["status"] == "paid" and ret.json()["gateway_success"] is True
    assert (await client.get("/api/v1/billing/return/vnpay", headers=u["h"], params=tampered)).status_code == 400

    # đơn khác: khách hủy (vnp_ResponseCode=24) -> đơn failed, gói không đổi
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "vnpay",
                                                                           "months": 12})
    code3 = r.json()["order_code"]
    fail = ipn(vnp_TxnRef=str(code3), vnp_Amount="149000000", vnp_ResponseCode="24", vnp_TransactionStatus="02",
               vnp_TransactionNo="0")
    assert (await client.get(url, params=fail)).json()["RspCode"] == "00"
    assert (await client.get(f"/api/v1/billing/orders/{code3}", headers=u["h"])).json()["status"] == "failed"
    assert (await client.get(url, params=fail)).json()["RspCode"] == "02"


async def test_reconcile_catches_missed_webhook(app, client, fake_payos):
    from apps.api.billing.orders import reconcile

    u = await register(client)
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "payos",
                                                                           "months": 1})
    code = r.json()["order_code"]
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE payment_orders SET created_at = now() - interval '5 minutes' WHERE order_code = $1",
                           code)
    assert (await reconcile(app.state.db, app.state.settings)).get("pending", 0) >= 1
    fake_payos.status[code] = "PAID"
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE payment_orders SET last_checked_at = NULL WHERE order_code = $1", code)
    out = await reconcile(app.state.db, app.state.settings)
    assert out.get("processed", 0) >= 1
    app.state.entitlements.invalidate()
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "pro"
    # Trang chờ thanh toán tự hỏi cổng: đơn hết hạn bên PayOS
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "payos",
                                                                           "months": 12})
    code2 = r.json()["order_code"]
    fake_payos.status[code2] = "EXPIRED"
    async with app.state.db.system_tx() as conn:
        await conn.execute("UPDATE payment_orders SET created_at = now() - interval '1 minute' WHERE order_code = $1",
                           code2)
    assert (await client.get(f"/api/v1/billing/orders/{code2}", headers=u["h"])).json()["status"] == "expired"


async def test_prepaid_expiry_grace_downgrade_and_reminders(app, client):
    from apps.api.billing.prepaid import expire_prepaid, renewal_reminders

    u = await register(client)
    org_id = await _org(client, u)
    # cổng giả lập (không có khóa cho phương thức) vẫn đi đúng luồng đơn trả trước
    s = app.state.settings
    app.state.settings = s.model_copy(update={"PAYOS_CLIENT_ID": ""})
    try:
        r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "payos",
                                                                               "months": 1})
        assert r.json()["provider"] == "mock"
        code = r.json()["order_code"]
        assert (await client.post(f"/api/v1/billing/mock/orders/{code}/pay", headers=u["h"])).json()["result"] == "processed"
    finally:
        app.state.settings = s
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "pro"

    db, email = app.state.db, app.state.email
    # Hóa đơn (kèm email) phát hành ở tác vụ nền sau khi trả tiền: chờ xong rồi mới đếm email nhắc gia hạn.
    if app.state.background:
        await asyncio.wait(app.state.background, timeout=30)
    before = len(email.outbox)
    async with db.system_tx() as conn:
        await conn.execute("UPDATE subscriptions SET current_period_end = now() + interval '6 days 12 hours', "
                           "grace_until = now() + interval '9 days 12 hours' WHERE org_id = $1", org_id)
    assert await renewal_reminders(db, email, "http://web.test") >= 1
    mine = [e for e in email.outbox[before:] if e.to == u["email"]]
    assert len(mine) == 1 and "7" in mine[0].subject
    async with db.system_tx() as conn:
        await conn.execute("UPDATE subscriptions SET current_period_end = now() + interval '12 hours' WHERE org_id = $1",
                           org_id)
    await renewal_reminders(db, email, "http://web.test")
    await renewal_reminders(db, email, "http://web.test")
    mine = [e for e in email.outbox[before:] if e.to == u["email"]]
    assert len(mine) == 2

    # hết kỳ, còn ân hạn: vẫn Pro, trạng thái past_due + email "đã hết hạn"
    async with db.system_tx() as conn:
        await conn.execute("UPDATE subscriptions SET current_period_end = now() - interval '1 hour', "
                           "grace_until = now() + interval '2 days' WHERE org_id = $1", org_id)
    assert (await expire_prepaid(db))["period_ended"] >= 1
    await renewal_reminders(db, email, "http://web.test")
    assert len([e for e in email.outbox[before:] if e.to == u["email"]]) == 3
    app.state.entitlements.invalidate(org_id)
    sub = (await client.get("/api/v1/billing/subscription", headers=u["h"])).json()
    assert sub["status"] == "past_due" and sub["plan_id"] == "pro"
    # quá ân hạn: Free ngay (trước cả khi job chạy), job hạ hẳn
    async with db.system_tx() as conn:
        await conn.execute("UPDATE subscriptions SET grace_until = now() - interval '1 minute' WHERE org_id = $1", org_id)
    app.state.entitlements.invalidate(org_id)
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "free"
    assert (await expire_prepaid(db))["downgraded"] >= 1
    async with db.system_tx() as conn:
        row = await conn.fetchrow("SELECT plan_id, status FROM subscriptions WHERE org_id = $1", org_id)
        assert dict(row) == {"plan_id": "free", "status": "active"}
        reasons = [r["detail"]["reason"] for r in await conn.fetch(
            "SELECT detail FROM audit_log WHERE org_id = $1 AND action = 'plan_change' ORDER BY id", org_id)]
    assert reasons[-2:] == ["prepaid_period_ended", "prepaid_expired"]


async def test_invoice_job_retries_and_is_idempotent(app, client):
    u = await register(client)
    s = app.state.settings
    app.state.settings = s.model_copy(update={"EINVOICE_PROVIDER": "none"})  # không phát hành nền trong lúc thanh toán
    try:
        r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "vnpay",
                                                                               "months": 1})
    finally:
        app.state.settings = s
    code = r.json()["order_code"]
    db = app.state.db
    from apps.api.billing.orders import apply_paid

    async with db.system_tx() as conn:
        oid = await conn.fetchval("SELECT id FROM payment_orders WHERE order_code = $1", code)
        assert await apply_paid(conn, oid, amount=149000, settings=s, source="test") == "processed"
        iid = await conn.fetchval("SELECT id FROM invoices WHERE order_id = $1", oid)
        # gọi lại apply_paid: không tạo hóa đơn thứ hai
        assert await apply_paid(conn, oid, amount=149000, settings=s, source="test") == "duplicate"
        assert await conn.fetchval("SELECT count(*) FROM invoices WHERE order_id = $1", oid) == 1

    provider = MockEInvoiceProvider(fail_times=2)
    sent = []

    class Mail:
        async def send(self, to, subject, text):
            sent.append(to)

    async def run():
        async with db.system_tx() as conn:
            await conn.execute("UPDATE invoices SET next_attempt_at = now() WHERE id = $1 AND status <> 'issued'", iid)
        return await process_invoices(db, s, provider=provider, email_sender=Mail(), invoice_id=iid)

    assert await run() == {"retry": 1}
    async with db.system_tx() as conn:
        row = await conn.fetchrow("SELECT status, attempts, last_error, next_attempt_at FROM invoices WHERE id = $1", iid)
    assert row["status"] == "pending" and row["attempts"] == 1 and row["next_attempt_at"] > datetime.now(UTC)
    assert await process_invoices(db, s, provider=provider, invoice_id=iid) == {}   # chưa tới hạn thử lại
    assert await run() == {"retry": 1}
    assert await run() == {"issued": 1}
    assert await run() == {}
    assert provider.created == [f"HL{code}"] and sent == [u["email"]]
    async with db.system_tx() as conn:
        row = await conn.fetchrow("SELECT status, invoice_number, lookup_code FROM invoices WHERE id = $1", iid)
    assert row["status"] == "issued" and row["invoice_number"] and row["lookup_code"] == f"MOCK-HL{code}"

    # hết số lần thử -> failed; quản trị đưa lại hàng đợi
    async with db.system_tx() as conn:
        await conn.execute("UPDATE invoices SET status = 'pending', attempts = $2 WHERE id = $1", iid,
                           s.EINVOICE_MAX_ATTEMPTS - 1)
    provider.fail_times = 1
    assert await run() == {"failed": 1}


async def test_sepay_provider_flow_and_existing_reference():
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.url.path == "/v1/token":
            assert req.headers["authorization"].startswith("Basic ")
            return httpx.Response(200, json={"success": True, "data": {"access_token": "tok", "token_type": "Bearer",
                                                                       "expires_in": 86400}})
        assert req.headers["authorization"] == "Bearer tok"
        yy = datetime.now(UTC).strftime("%y")
        if req.url.path == "/v1/provider-accounts/acc-1":
            return httpx.Response(200, json={"success": True, "data": {"id": "acc-1", "templates": [
                {"template_code": "2", "invoice_series": f"C{yy}TBB"}, {"template_code": "1", "invoice_series": f"C{yy}TAA"}]}})
        if req.url.path == "/v1/invoices/create":
            body = json.loads(req.content)
            assert body["is_draft"] is False and body["template_code"] == "1" and body["invoice_series"] == f"C{yy}TAA"
            assert body["items"][0]["tax_rate"] == -2 and body["buyer"]["tax_code"] == "0101243150"
            if body["reference_code"] == "HL2":
                return httpx.Response(409, json={"success": False, "error": {"code": "EINVOICE_DOCUMENT_EXISTED"}})
            return httpx.Response(200, json={"success": True, "data": {"tracking_code": "trk1"}})
        if req.url.path == "/v1/invoices/create/check/trk1":
            return httpx.Response(200, json={"success": True, "data": {"status": "Success", "invoice": {
                "reference_code": "HL1", "invoice_number": "589", "pdf_url": "https://p/1.pdf", "status": "issued"}}})
        if req.url.path == "/v1/invoices/HL2":
            return httpx.Response(200, json={"success": True, "data": {"reference_code": "HL2", "invoice_number": "590",
                                                                       "pdf_url": "https://p/2.pdf", "status": "issued"}})
        return httpx.Response(500, json={"success": False, "error": {"code": "QUOTA_HAS_BEEN_USERD_UP"}})

    p = SePayEInvoiceProvider(base_url="https://einvoice-api-sandbox.sepay.vn", client_id="c", client_secret="s",
                              provider_account_id="acc-1", transport=httpx.MockTransport(handler))
    inv = {"reference_code": "HL1", "plan_id": "pro", "months": 3, "plan_name": "Pro", "subtotal_vnd": 399000,
           "vat_vnd": 0, "vat_rate": "KCT", "total_vnd": 399000,
           "buyer": {"type": "company", "company_name": "Cty", "tax_code": "0101243150", "email": "a@b.vn"}}
    assert await p.create(inv) == "trk1"
    res = await p.check(inv | {"tracking_code": "trk1"})
    assert res.status == "issued" and res.issued.invoice_number == "589" and res.issued.pdf_url == "https://p/1.pdf"
    inv2 = inv | {"reference_code": "HL2"}
    assert await p.create(inv2) == ""                       # đã tồn tại -> không xuất trùng
    res = await p.check(inv2 | {"tracking_code": None})
    assert res.status == "issued" and res.issued.invoice_number == "590"
    assert [c for c in calls if c[1] == "/v1/token"] == [("POST", "/v1/token")]   # token dùng lại 24h
    from apps.api.billing.einvoice import PermanentError

    with pytest.raises(PermanentError):
        await p._call("GET", "/v1/usage")


async def test_admin_payments_and_manual_refund(app, client):
    u = await register(client)
    org_id = await _org(client, u)
    async with app.state.db.tx() as conn:
        await conn.execute("UPDATE users SET is_admin = true WHERE id = $1", u["user"]["id"])
    r = await client.post("/api/v1/billing/checkout", headers=u["h"], json={"plan_id": "pro", "method": "vnpay"})
    code = r.json()["order_code"]
    lst = (await client.get("/api/v1/admin/payments", headers=u["h"], params={"q": str(code)})).json()
    item = lst["items"][0]
    assert item["order_code"] == code and item["status"] == "pending"
    url = f"/api/v1/admin/payments/{item['id']}/refunds"
    assert (await client.post(url, headers=u["h"], json={"amount_vnd": 1000})).status_code == 422  # chưa thanh toán
    from apps.api.billing.orders import apply_paid

    async with app.state.db.system_tx() as conn:
        await apply_paid(conn, item["id"], amount=149000, settings=app.state.settings, source="test")
    r = await client.post(url, headers=u["h"], json={"amount_vnd": 49000, "reason": "khách yêu cầu"})
    assert r.status_code == 201 and r.json()["status"] == "paid"
    assert (await client.post(url, headers=u["h"], json={"amount_vnd": 100001})).status_code == 422
    r = await client.post(url, headers=u["h"], json={"amount_vnd": 100000, "provider_ref": "FT-REFUND",
                                                    "revoke_plan": True})
    assert r.json() == {"order_id": item["id"], "refunded_vnd": 149000, "status": "refunded"}
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["org"]["plan"] == "free"
    async with app.state.db.system_tx() as conn:
        assert await conn.fetchval("SELECT count(*) FROM payment_refunds WHERE org_id = $1", org_id) == 2
