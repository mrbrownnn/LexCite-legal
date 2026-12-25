"""Thanh toán trong nước (PayOS VietQR, VNPay) theo kỳ trả trước + hóa đơn điện tử.

- GET  /billing/options                 phương thức khả dụng + giá theo kỳ (1/3/12 tháng)
- POST /billing/checkout                (apps/api/routes/billing.py) method=payos|vnpay -> tạo đơn ở đây
- GET  /billing/orders/{code}           trạng thái đơn (trang QR hỏi định kỳ; tự truy vấn cổng nếu chờ lâu)
- POST /billing/orders/{code}/cancel    hủy đơn còn chờ
- GET  /billing/history                 lịch sử thanh toán + hóa đơn
- GET/PATCH /billing/profile            thông tin xuất hóa đơn mặc định
- POST /billing/webhook/payos           webhook PayOS (chữ ký HMAC-SHA256, trả 2xx)
- GET  /billing/ipn/vnpay               IPN VNPay (vnp_SecureHash HMAC-SHA512, trả {"RspCode","Message"})
- GET  /billing/return/vnpay            trang kết quả gửi tham số Return URL để xác minh
- POST /billing/mock/orders/{code}/pay  giả lập đã thanh toán (chỉ BILLING_PROVIDER=mock)
- GET  /billing/invoices/pdf?token=     PDF hóa đơn giả lập (chỉ EINVOICE_PROVIDER=mock)
"""
from __future__ import annotations

import asyncio
import io
import logging
from datetime import UTC, datetime, timedelta
from typing import Literal

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from apps.api.billing import entitlements, mst
from apps.api.billing.einvoice import process_invoices
from apps.api.billing.gateways import GatewayError, configured_gateways, gateway_for, make_gateway
from apps.api.billing.orders import (
    PERIODS,
    apply_paid,
    find_reusable,
    insert_order,
    mark_unpaid,
    order_info,
    period_prices,
    price_for,
    refresh_order,
)
from apps.api.billing.payos import PayOSGateway
from apps.api.billing.payos import SignatureError as PayOSSignatureError
from apps.api.billing.payos import verify_webhook as payos_verify
from apps.api.billing.plans import PURCHASABLE
from apps.api.billing.vnpay import SignatureError as VNPaySignatureError
from apps.api.billing.vnpay import ipn_response, is_success, verify_params
from apps.api.deps import AuthContext, client_ip, require_role
from apps.api.errors import ApiError, not_found, validation
from apps.api.i18n import request_locale, tr

log = logging.getLogger(__name__)
router = APIRouter(tags=["billing"])

billing_admin = require_role("owner", "admin")
any_member = require_role("owner", "admin", "member")
REFRESH_EVERY = timedelta(seconds=10)


class BuyerIn(BaseModel):
    type: Literal["company", "personal"] = "personal"
    name: str = Field("", max_length=200)
    company_name: str = Field("", max_length=300)
    tax_code: str = Field("", max_length=20)
    address: str = Field("", max_length=400)
    email: str = Field("", max_length=254)


def clean_buyer(b: BuyerIn) -> dict:
    """Doanh nghiệp: bắt buộc tên công ty, MST hợp lệ, địa chỉ, email. Cá nhân: tùy chọn, có thì phải hợp lệ."""
    out = {k: (getattr(b, k) or "").strip() for k in ("name", "company_name", "tax_code", "address", "email")}
    out["type"] = b.type
    out["tax_code"] = mst.normalize(out["tax_code"])
    if b.type == "company":
        for field in ("company_name", "tax_code", "address", "email"):
            if not out[field]:
                raise validation("err.buyerFieldRequired", field=field)
    if out["tax_code"] and not mst.is_valid(out["tax_code"]):
        raise validation("err.taxCodeInvalid", field="tax_code")
    if out["email"]:
        try:
            out["email"] = validate_email(out["email"], check_deliverability=False).normalized
        except EmailNotValidError as exc:
            raise validation("err.emailInvalid", field="email") from exc
    return out


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def _public_order(row, invoice=None) -> dict:
    pending = row["status"] == "pending"
    return {"order_code": int(row["order_code"]), "status": row["status"], "method": row["method"],
            "provider": row["provider"], "plan_id": row["plan_id"], "months": int(row["months"]),
            "amount_vnd": int(row["amount_vnd"]), "refunded_vnd": int(row["refunded_vnd"]),
            "created_at": _iso(row["created_at"]), "expires_at": _iso(row["expires_at"]),
            "paid_at": _iso(row["paid_at"]), "period_end": _iso(row["period_end"]),
            "qr_code": row["qr_code"] if pending else None, "checkout_url": row["checkout_url"] if pending else None,
            "invoice": invoice}


def _public_invoice(r) -> dict | None:
    if r is None or r["inv_status"] is None:
        return None
    return {"status": r["inv_status"], "invoice_number": r["invoice_number"], "lookup_code": r["lookup_code"],
            "pdf_url": r["pdf_url"], "issued_at": _iso(r["issued_at"]), "vat_rate": r["vat_rate"],
            "vat_vnd": r["vat_vnd"], "subtotal_vnd": r["subtotal_vnd"]}


ORDER_SQL = ("SELECT o.*, i.status AS inv_status, i.invoice_number, i.lookup_code, i.pdf_url, i.issued_at, i.vat_rate, "
             "i.vat_vnd, i.subtotal_vnd FROM payment_orders o LEFT JOIN invoices i ON i.order_id = o.id")


def kick_invoice(request: Request, order_id) -> None:
    """Phát hành hóa đơn ngay sau khi thanh toán (nền); job `billing` là đường thử lại."""
    st = request.app.state

    async def run():
        try:
            async with st.db.system_tx() as conn:
                inv = await conn.fetchval("SELECT id FROM invoices WHERE order_id = $1", order_id)
            if inv:
                await process_invoices(st.db, st.settings, email_sender=st.email, invoice_id=inv, signer=st.signer)
        except Exception as exc:  # noqa: BLE001 - job định kỳ sẽ thử lại
            log.warning("phát hành hóa đơn nền lỗi: %s", exc)

    task = asyncio.get_running_loop().create_task(run())
    st.background.add(task)
    task.add_done_callback(st.background.discard)


def _after_paid(request: Request, org_id, order_id, result: str) -> None:
    if result == "processed":
        entitlements.service().invalidate(org_id)
        kick_invoice(request, order_id)


# ---------------------------------------------------------------------- tùy chọn & tạo đơn
@router.get("/billing/options")
async def options(request: Request, auth: AuthContext = Depends(any_member)):
    s = request.app.state.settings
    async with request.app.state.db.tx() as conn:
        prices = await period_prices(conn)
    card = s.BILLING_PROVIDER == "mock" or bool(s.STRIPE_SECRET_KEY and s.STRIPE_PRICE_PRO)
    return {"methods": [{"id": "payos", "available": gateway_for(s, "payos") is not None},
                        {"id": "vnpay", "available": gateway_for(s, "vnpay") is not None},
                        {"id": "card", "available": card}],
            "periods": [p for p in prices if p["plan_id"] in PURCHASABLE], "currency": "VND",
            "vat_rate": s.EINVOICE_VAT_RATE, "sandbox": not all(configured_gateways(s).values()) and
            s.BILLING_PROVIDER == "mock"}


async def create_vn_order(request: Request, auth: AuthContext, *, plan_id: str, method: str, months: int,
                          buyer: BuyerIn | None, save_buyer: bool) -> dict:
    st = request.app.state
    s = st.settings
    if plan_id not in PURCHASABLE:
        raise validation("err.planNotPurchasable")
    if months not in PERIODS:
        raise validation("err.periodInvalid")
    provider = gateway_for(s, method)
    if provider is None:
        raise ApiError(503, "billing_unavailable", "err.paymentMethodUnavailable")
    clean = clean_buyer(buyer) if buyer is not None else None
    async with st.db.tenant_tx(auth.org_id) as conn:
        amount = await price_for(conn, plan_id, months)
        if not amount:
            raise validation("err.planNotPurchasable")
        sub = await conn.fetchrow("SELECT plan_id, status, provider FROM subscriptions WHERE org_id = $1", auth.org_id)
        if sub and sub["provider"] == "stripe" and sub["plan_id"] != "free" and sub["status"] != "canceled":
            raise ApiError(409, "conflict", "err.billingStripeActive")
        if clean is not None and save_buyer:
            await conn.execute(
                "INSERT INTO billing_profiles (org_id, buyer_type, name, company_name, tax_code, address, email) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT (org_id) DO UPDATE SET buyer_type = EXCLUDED.buyer_type, "
                "name = EXCLUDED.name, company_name = EXCLUDED.company_name, tax_code = EXCLUDED.tax_code, "
                "address = EXCLUDED.address, email = EXCLUDED.email, updated_at = now()",
                auth.org_id, clean["type"], clean["name"], clean["company_name"], clean["tax_code"], clean["address"],
                clean["email"])
        row = await find_reusable(conn, auth.org_id, method=method, plan_id=plan_id, months=months, amount=amount)
        if row is not None and row["provider"] == provider:
            if clean is not None:
                row = await conn.fetchrow("UPDATE payment_orders SET buyer = $2, updated_at = now() WHERE id = $1 "
                                          "RETURNING *", row["id"], clean)
            return _checkout_response(s, row)
        row = await insert_order(conn, org_id=auth.org_id, user_id=auth.user_id, method=method, provider=provider,
                                 plan_id=plan_id, months=months, amount=amount, buyer=clean,
                                 locale=auth.locale or request_locale(request), client_ip=client_ip(request),
                                 ttl_minutes=s.PAYMENT_ORDER_TTL_MINUTES)
    try:
        res = await make_gateway(s, provider).create(order_info(row, s))
    except GatewayError as exc:
        log.error("tạo thanh toán %s cho đơn %s lỗi: %s", provider, row["order_code"], exc)
        async with st.db.tenant_tx(auth.org_id) as conn:
            await mark_unpaid(conn, row["id"], "failed", "gateway_create")
        raise ApiError(502, "payment_gateway_error", "err.paymentGatewayError") from exc
    async with st.db.tenant_tx(auth.org_id) as conn:
        row = await conn.fetchrow("UPDATE payment_orders SET checkout_url = $2, qr_code = $3, provider_ref = $4, "
                                  "updated_at = now() WHERE id = $1 RETURNING *",
                                  row["id"], res.checkout_url, res.qr_code, res.provider_ref)
    return _checkout_response(s, row)


def _checkout_response(s, row) -> dict:
    # PayOS (và cổng giả lập): trang QR của ta (hỏi trạng thái định kỳ); VNPay: chuyển hướng sang cổng.
    url = row["checkout_url"] if row["provider"] == "vnpay" else f"{s.WEB_URL}/billing/pay/{row['order_code']}"
    return {"url": url, "order_code": int(row["order_code"]), "method": row["method"], "provider": row["provider"],
            "amount_vnd": int(row["amount_vnd"]), "months": int(row["months"]), "expires_at": _iso(row["expires_at"])}


# ---------------------------------------------------------------------- đơn của tổ chức
async def _load_order(request: Request, auth: AuthContext, code: int):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        return await conn.fetchrow(ORDER_SQL + " WHERE o.order_code = $1 AND o.org_id = $2", code, auth.org_id)


@router.get("/billing/orders/{code}")
async def get_order(code: int, request: Request, auth: AuthContext = Depends(any_member)):
    st = request.app.state
    row = await _load_order(request, auth, code)
    if row is None:
        raise not_found("err.orderNotFound")
    now = datetime.now(UTC)
    # Lỡ webhook/IPN: hỏi thẳng cổng, tối đa mỗi 10 giây một lần cho mỗi đơn.
    if (row["status"] == "pending" and row["provider"] != "mock" and now - row["created_at"] > timedelta(seconds=5)
            and (row["last_checked_at"] is None or now - row["last_checked_at"] > REFRESH_EVERY)):
        res = await refresh_order(st.db, st.settings, row["id"])
        if res in ("processed", "duplicate", "failed", "canceled", "expired"):
            _after_paid(request, auth.org_id, row["id"], res)
            row = await _load_order(request, auth, code)
    return _public_order(row, _public_invoice(row))


@router.post("/billing/orders/{code}/cancel")
async def cancel_order(code: int, request: Request, auth: AuthContext = Depends(billing_admin)):
    st = request.app.state
    async with st.db.tenant_tx(auth.org_id) as conn:
        row = await conn.fetchrow("SELECT * FROM payment_orders WHERE order_code = $1 AND org_id = $2", code, auth.org_id)
        if row is None:
            raise not_found("err.orderNotFound")
        changed = await mark_unpaid(conn, row["id"], "canceled", "user")
    if changed and row["provider"] == "payos":
        try:
            gw = make_gateway(st.settings, "payos")
            assert isinstance(gw, PayOSGateway)
            await gw.cancel(code, "user_canceled")
        except GatewayError as exc:  # link tự hết hạn; job đối soát vẫn bắt được tiền về muộn
            log.warning("hủy link PayOS %s lỗi: %s", code, exc)
    row = await _load_order(request, auth, code)
    return _public_order(row, _public_invoice(row))


@router.get("/billing/history")
async def history(request: Request, auth: AuthContext = Depends(any_member), limit: int = Query(50, ge=1, le=200)):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        rows = await conn.fetch(ORDER_SQL + " WHERE o.org_id = $1 AND (o.status <> 'pending' OR o.expires_at > now()) "
                                "ORDER BY o.created_at DESC LIMIT $2", auth.org_id, limit)
    return [_public_order(r, _public_invoice(r)) for r in rows]


@router.get("/billing/profile")
async def get_profile(request: Request, auth: AuthContext = Depends(any_member)):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        row = await conn.fetchrow("SELECT buyer_type AS type, name, company_name, tax_code, address, email "
                                  "FROM billing_profiles WHERE org_id = $1", auth.org_id)
    return dict(row) if row else None


@router.patch("/billing/profile")
async def put_profile(body: BuyerIn, request: Request, auth: AuthContext = Depends(billing_admin)):
    clean = clean_buyer(body)
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        await conn.execute(
            "INSERT INTO billing_profiles (org_id, buyer_type, name, company_name, tax_code, address, email) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT (org_id) DO UPDATE SET buyer_type = EXCLUDED.buyer_type, "
            "name = EXCLUDED.name, company_name = EXCLUDED.company_name, tax_code = EXCLUDED.tax_code, "
            "address = EXCLUDED.address, email = EXCLUDED.email, updated_at = now()",
            auth.org_id, clean["type"], clean["name"], clean["company_name"], clean["tax_code"], clean["address"],
            clean["email"])
    return clean


# ---------------------------------------------------------------------- PayOS webhook
@router.post("/billing/webhook/payos")
async def payos_webhook(request: Request):
    st = request.app.state
    try:
        body = await request.json()
        data = payos_verify(body, st.settings.PAYOS_CHECKSUM_KEY)
        code = int(data.get("orderCode"))
        amount = int(data.get("amount"))
    except (PayOSSignatureError, ValueError, TypeError) as exc:
        return JSONResponse({"error": "invalid_signature", "message": f"Webhook PayOS không hợp lệ: {exc}"},
                            status_code=400)
    event_id = f"payos:{code}:{data.get('reference') or data.get('paymentLinkId') or ''}"
    async with st.db.system_tx() as conn:
        inserted = await conn.fetchval(
            "INSERT INTO payment_events (event_id, provider, type, payload) VALUES ($1, 'payos', 'payment', $2) "
            "ON CONFLICT (event_id) DO NOTHING RETURNING event_id", event_id, body)
        if inserted is None:
            return {"success": True, "result": "duplicate"}
        order = await conn.fetchrow("SELECT id, org_id, provider_ref FROM payment_orders WHERE order_code = $1 "
                                    "AND provider = 'payos'", code)
        # Payload mẫu của "confirm-webhook" (orderCode 123...) hoặc đơn không phải của ta: vẫn trả 2xx.
        if order is None:
            return {"success": True, "result": "ignored"}
        if str(data.get("code")) != "00" or str(body.get("code")) != "00":
            return {"success": True, "result": "ignored"}
        if order["provider_ref"] and data.get("paymentLinkId") and data["paymentLinkId"] != order["provider_ref"]:
            log.warning("webhook PayOS đơn %s: paymentLinkId không khớp", code)
            return {"success": True, "result": "ignored"}
        result = await apply_paid(conn, order["id"], amount=amount, settings=st.settings,
                                  provider_ref=data.get("paymentLinkId"), provider_txn=data.get("reference"),
                                  source="payos_webhook")
    _after_paid(request, order["org_id"], order["id"], result)
    return {"success": True, "result": result}


# ---------------------------------------------------------------------- VNPay IPN + Return URL
@router.get("/billing/ipn/vnpay")
async def vnpay_ipn(request: Request):
    st = request.app.state
    s = st.settings
    try:
        p = verify_params(dict(request.query_params), s.VNPAY_HASH_SECRET)
    except VNPaySignatureError:
        return ipn_response("97", "Invalid signature")
    try:
        ref = p.get("vnp_TxnRef", "")
        if p.get("vnp_TmnCode") != s.VNPAY_TMN_CODE or not ref.isdigit():
            return ipn_response("01", "Order not found")
        raw_amount = p.get("vnp_Amount", "")
        async with st.db.system_tx() as conn:
            order = await conn.fetchrow("SELECT id, org_id, amount_vnd, status FROM payment_orders WHERE order_code = $1 "
                                        "AND provider = 'vnpay' FOR UPDATE", int(ref))
            if order is None:
                return ipn_response("01", "Order not found")
            if not raw_amount.isdigit() or int(raw_amount) != int(order["amount_vnd"]) * 100:
                await conn.execute("UPDATE payment_orders SET failure_reason = $2, updated_at = now() WHERE id = $1",
                                   order["id"], f"amount_mismatch:{raw_amount}")
                return ipn_response("04", "Invalid amount")
            success = is_success(p)
            if order["status"] in ("paid", "refunded", "failed") or (order["status"] != "pending" and not success):
                return ipn_response("02", "Order already confirmed")
            event_id = f"vnpay:{ref}:{p.get('vnp_TransactionNo', '')}:{p.get('vnp_ResponseCode', '')}"
            inserted = await conn.fetchval(
                "INSERT INTO payment_events (event_id, provider, type, payload) VALUES ($1, 'vnpay', 'ipn', $2) "
                "ON CONFLICT (event_id) DO NOTHING RETURNING event_id", event_id, p)
            if inserted is None:
                return ipn_response("02", "Order already confirmed")
            if success:
                result = await apply_paid(conn, order["id"], amount=int(raw_amount) // 100, settings=s,
                                          provider_ref=p.get("vnp_TransactionNo"), provider_txn=p.get("vnp_BankTranNo"),
                                          source="vnpay_ipn")
                if result == "duplicate":
                    return ipn_response("02", "Order already confirmed")
            else:
                result = "failed"
                await mark_unpaid(conn, order["id"], "failed", f"vnp_{p.get('vnp_ResponseCode', '')}")
        _after_paid(request, order["org_id"], order["id"], result)
        return ipn_response("00", "Confirm Success")
    except Exception:  # VNPay sẽ gọi lại
        log.exception("IPN VNPay lỗi")
        return ipn_response("99", "Unknow error")


@router.get("/billing/return/vnpay")
async def vnpay_return(request: Request, auth: AuthContext = Depends(any_member)):
    """Trang kết quả gửi lại tham số vnp_* của Return URL. Chỉ để hiển thị: trạng thái đơn do IPN / đối soát cập nhật
    (theo tài liệu VNPay, không cập nhật DB ở Return URL)."""
    s = request.app.state.settings
    try:
        p = verify_params(dict(request.query_params), s.VNPAY_HASH_SECRET)
    except VNPaySignatureError as exc:
        raise ApiError(400, "invalid_signature", "err.paymentSignatureInvalid") from exc
    ref = p.get("vnp_TxnRef", "")
    row = await _load_order(request, auth, int(ref)) if ref.isdigit() else None
    if row is None:
        raise not_found("err.orderNotFound")
    return {"order_code": int(row["order_code"]), "status": row["status"], "gateway_success": is_success(p),
            "response_code": p.get("vnp_ResponseCode")}


# ---------------------------------------------------------------------- giả lập (dev/CI)
@router.post("/billing/mock/orders/{code}/pay")
async def mock_pay(code: int, request: Request, auth: AuthContext = Depends(billing_admin)):
    st = request.app.state
    if st.settings.BILLING_PROVIDER != "mock":
        raise not_found()
    async with st.db.tenant_tx(auth.org_id) as conn:
        row = await conn.fetchrow("SELECT id, amount_vnd FROM payment_orders WHERE order_code = $1 AND org_id = $2 "
                                  "AND provider = 'mock'", code, auth.org_id)
        if row is None:
            raise not_found("err.orderNotFound")
        result = await apply_paid(conn, row["id"], amount=int(row["amount_vnd"]), settings=st.settings, source="mock")
    _after_paid(request, auth.org_id, row["id"], result)
    return {"result": result}


@router.get("/billing/invoices/pdf")
async def mock_invoice_pdf(request: Request, token: str = Query(..., max_length=300)):
    st = request.app.state
    if st.settings.EINVOICE_PROVIDER != "mock":
        raise not_found()
    inv_id = st.signer.verify("invoice-pdf", token)
    if not inv_id:
        raise not_found()
    async with st.db.system_tx() as conn:
        inv = await conn.fetchrow("SELECT i.*, o.locale, o.months, p.name AS plan_name FROM invoices i "
                                  "JOIN payment_orders o ON o.id = i.order_id JOIN plans p ON p.id = o.plan_id "
                                  "WHERE i.id = $1::uuid AND i.status = 'issued'", inv_id)
    if inv is None:
        raise not_found()
    return Response(render_mock_invoice(dict(inv)), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="hoa-don-{inv["reference_code"]}.pdf"'})


def render_mock_invoice(inv: dict) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    from apps.api.exports import _pdf_font

    loc = inv.get("locale") or "vi"
    style = ParagraphStyle("b", fontName=_pdf_font(), fontSize=11, leading=16)
    b = inv["buyer"] or {}
    lines = [tr("einvoice.mockTitle", loc), f"{tr('einvoice.number', loc)}: {inv['invoice_number']}",
             f"{tr('einvoice.lookupCode', loc)}: {inv['lookup_code']}",
             tr("einvoice.itemName", loc, plan=inv["plan_name"], months=inv["months"]),
             f"{tr('einvoice.buyer', loc)}: {b.get('company_name') or b.get('name') or '—'} {b.get('tax_code') or ''}",
             f"{tr('einvoice.total', loc)}: {inv['total_vnd']:,} VND".replace(",", ".")]
    buf = io.BytesIO()
    # Thoát <, >, & trong từng dòng: trường của người mua (tên, công ty, MST) do người dùng nhập; reportlab coi
    # "<...>" là thẻ định dạng nên dữ liệu chưa thoát vừa chèn được markup vào PDF vừa làm vỡ parser (ValueError).
    SimpleDocTemplate(buf, pagesize=A4, title=tr("einvoice.mockTitle", loc)).build(
        [Paragraph(escape(x), style) for x in lines])
    return buf.getvalue()
