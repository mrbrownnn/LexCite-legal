"""Webhook Stripe: xác minh chữ ký thủ công (HMAC-SHA256 trên "t.payload", lệch tối đa 5 phút), idempotent
theo event id (bảng payment_events), và gọi Stripe REST (checkout, portal) bằng httpx."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from datetime import UTC, datetime

import httpx

from apps.api.billing.subscriptions import downgrade_to_free, mark_past_due, set_subscription

log = logging.getLogger(__name__)

TOLERANCE_SECONDS = 300
STRIPE_API = "https://api.stripe.com/v1"


class SignatureError(Exception):
    pass


def sign_payload(payload: bytes, secret: str, timestamp: int | None = None) -> str:
    """Tạo header Stripe-Signature (dùng cho test và công cụ dev)."""
    t = int(time.time()) if timestamp is None else timestamp
    sig = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={t},v1={sig}"


def verify_signature(payload: bytes, header: str | None, secret: str, *, tolerance: int = TOLERANCE_SECONDS,
                     now: float | None = None) -> dict:
    if not secret:
        raise SignatureError("chưa cấu hình STRIPE_WEBHOOK_SECRET")
    if not header:
        raise SignatureError("thiếu Stripe-Signature")
    ts, sigs = None, []
    for part in header.split(","):
        k, _, v = part.strip().partition("=")
        if k == "t":
            ts = v
        elif k == "v1":
            sigs.append(v)
    if not ts or not ts.isdigit() or not sigs:
        raise SignatureError("Stripe-Signature sai định dạng")
    if abs((now or time.time()) - int(ts)) > tolerance:
        raise SignatureError("chữ ký quá hạn")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in sigs):
        raise SignatureError("chữ ký không khớp")
    try:
        return json.loads(payload)
    except ValueError as exc:
        raise SignatureError("payload không phải JSON") from exc


def _ts(v) -> datetime | None:
    return datetime.fromtimestamp(int(v), UTC) if v else None


async def _org_for(conn, obj: dict) -> str | None:
    meta = obj.get("metadata") or {}
    if meta.get("org_id"):
        return meta["org_id"]
    if obj.get("client_reference_id"):
        return obj["client_reference_id"]
    sub_id = obj.get("subscription") if isinstance(obj.get("subscription"), str) else None
    if obj.get("object") == "subscription":
        sub_id = obj.get("id")
    if sub_id:
        org = await conn.fetchval("SELECT org_id FROM subscriptions WHERE provider_sub_id = $1", sub_id)
        if org:
            return str(org)
    if obj.get("customer"):
        org = await conn.fetchval("SELECT id FROM orgs WHERE stripe_customer_id = $1", obj["customer"])
        if org:
            return str(org)
    return None


async def handle_event(conn, event: dict, *, grace_days: int, price_to_plan: dict[str, str]) -> str:
    """Xử lý một sự kiện trong transaction đã mở. Trả về 'duplicate' nếu đã xử lý trước đó."""
    inserted = await conn.fetchval(
        "INSERT INTO payment_events (event_id, provider, type, payload) VALUES ($1, 'stripe', $2, $3) "
        "ON CONFLICT (event_id) DO NOTHING RETURNING event_id", event["id"], event.get("type", ""), event)
    if inserted is None:
        return "duplicate"
    typ = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    org_id = await _org_for(conn, obj)
    if org_id is None:
        log.warning("webhook %s: không xác định được tổ chức", typ)
        return "ignored"
    if typ == "checkout.session.completed":
        plan = (obj.get("metadata") or {}).get("plan_id") or "pro"
        if obj.get("customer"):
            await conn.execute("UPDATE orgs SET stripe_customer_id = $2 WHERE id = $1", org_id, obj["customer"])
        await set_subscription(conn, org_id, plan_id=plan, status="active", provider="stripe",
                               provider_sub_id=obj.get("subscription"), reason=typ)
    elif typ in ("customer.subscription.created", "customer.subscription.updated"):
        status = obj.get("status")
        price = (((obj.get("items") or {}).get("data") or [{}])[0].get("price") or {}).get("id")
        plan = price_to_plan.get(price or "") or (obj.get("metadata") or {}).get("plan_id") or "pro"
        period_end = _ts(obj.get("current_period_end"))
        if status in ("active", "trialing"):
            await set_subscription(conn, org_id, plan_id=plan, status=status, provider="stripe",
                                   provider_sub_id=obj.get("id"), current_period_end=period_end, reason=typ)
        elif status in ("past_due", "unpaid"):
            await mark_past_due(conn, org_id, grace_days)
        elif status in ("canceled", "incomplete_expired"):
            await downgrade_to_free(conn, org_id, reason=typ)
    elif typ == "customer.subscription.deleted":
        await downgrade_to_free(conn, org_id, reason=typ)
    elif typ == "invoice.payment_failed":
        await mark_past_due(conn, org_id, grace_days)
    elif typ in ("invoice.paid", "invoice.payment_succeeded"):
        row = await conn.fetchrow("SELECT plan_id, provider, current_period_end FROM subscriptions WHERE org_id = $1",
                                  org_id)
        if row is not None and row["plan_id"] != "free":
            await set_subscription(conn, org_id, plan_id=row["plan_id"], status="active", provider=row["provider"],
                                   current_period_end=row["current_period_end"], grace_until=None, reason=typ)
    else:
        return "ignored"
    return "processed"


class StripeClient:
    def __init__(self, secret_key: str):
        self.secret_key = secret_key

    async def _post(self, path: str, data: dict) -> dict:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"{STRIPE_API}{path}", data=data, auth=(self.secret_key, ""))
        if r.status_code >= 400:
            log.error("stripe %s lỗi %s", path, r.status_code)
            r.raise_for_status()
        return r.json()

    async def checkout(self, *, price_id: str, org_id: str, plan_id: str, customer: str | None, email: str,
                       success_url: str, cancel_url: str) -> str:
        data = {
            "mode": "subscription", "line_items[0][price]": price_id, "line_items[0][quantity]": "1",
            "success_url": success_url, "cancel_url": cancel_url, "client_reference_id": org_id,
            "metadata[org_id]": org_id, "metadata[plan_id]": plan_id,
            "subscription_data[metadata][org_id]": org_id, "subscription_data[metadata][plan_id]": plan_id,
        }
        if customer:
            data["customer"] = customer
        else:
            data["customer_email"] = email
        return (await self._post("/checkout/sessions", data))["url"]

    async def portal(self, *, customer: str, return_url: str) -> str:
        return (await self._post("/billing_portal/sessions", {"customer": customer, "return_url": return_url}))["url"]
