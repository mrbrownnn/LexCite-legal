"""Gói và thanh toán: danh sách gói, subscription, checkout, portal, webhook Stripe.

Checkout: method "card" (mặc định, tương thích cũ) -> Stripe (thẻ quốc tế, tự gia hạn) hoặc trang mock;
method "payos" | "vnpay" -> đơn trả trước 1/3/12 tháng (apps/api/routes/billing_vn.py).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apps.api.billing import entitlements
from apps.api.billing.plans import ENTITLEMENT_KEYS, PURCHASABLE
from apps.api.billing.subscriptions import set_subscription
from apps.api.billing.webhooks import SignatureError, StripeClient, handle_event, verify_signature
from apps.api.deps import AuthContext, require_role
from apps.api.errors import ApiError, not_found, validation
from apps.api.routes.billing_vn import BuyerIn, create_vn_order

router = APIRouter(tags=["billing"])

billing_admin = require_role("owner", "admin")
any_member = require_role("owner", "admin", "member")


class PlanIn(BaseModel):
    plan_id: str


class CheckoutIn(BaseModel):
    plan_id: str
    method: Literal["card", "payos", "vnpay"] = "card"
    months: int = 1
    buyer: BuyerIn | None = None
    save_buyer: bool = True


@router.get("/plans")
async def list_plans(request: Request):
    async def load() -> list[dict]:
        plans = await entitlements.service().plans()
        return [{"id": p["id"], "name": p["name"], "price_vnd": p["price_vnd"],
                 "price_usd_cents": p["price_usd_cents"],
                 "entitlements": {k: p["entitlements"].get(k) for k in ENTITLEMENT_KEYS}}
                for p in plans.values() if p["public"]]

    # Đổi bảng gói/quyền lợi: gọi EntitlementService.invalidate() -> huỷ cache "plans" trên mọi replica.
    return await request.app.state.cache.get_or_load("plans", "public", load)


@router.get("/billing/subscription")
async def subscription(request: Request, auth: AuthContext = Depends(any_member)):
    async with request.app.state.db.tx() as conn:
        row = await conn.fetchrow("SELECT plan_id, status, current_period_end, grace_until, provider "
                                  "FROM subscriptions WHERE org_id = $1", auth.org_id)
    if row is None:
        return {"plan_id": "free", "status": "active", "current_period_end": None, "grace_until": None,
                "provider": "none"}
    return dict(row) | {"plan_id": await entitlements.service().plan_of(auth.org_id)}


@router.post("/billing/checkout")
async def checkout(body: CheckoutIn, request: Request, auth: AuthContext = Depends(billing_admin)):
    s = request.app.state.settings
    if body.plan_id not in PURCHASABLE:
        raise validation("err.planNotPurchasable")
    if body.method != "card":
        return await create_vn_order(request, auth, plan_id=body.plan_id, method=body.method, months=body.months,
                                     buyer=body.buyer, save_buyer=body.save_buyer)
    if s.BILLING_PROVIDER == "mock":
        return {"url": f"{s.WEB_URL}/billing/mock?plan={body.plan_id}"}
    if not (s.STRIPE_SECRET_KEY and s.STRIPE_PRICE_PRO):
        raise ApiError(503, "billing_unavailable", "err.billingUnavailable")
    async with request.app.state.db.tx() as conn:
        customer = await conn.fetchval("SELECT stripe_customer_id FROM orgs WHERE id = $1", auth.org_id)
        email = await conn.fetchval("SELECT email FROM users WHERE id = $1", auth.user_id)
    url = await StripeClient(s.STRIPE_SECRET_KEY).checkout(
        price_id=s.STRIPE_PRICE_PRO, org_id=auth.org_id, plan_id=body.plan_id, customer=customer, email=email,
        success_url=f"{s.WEB_URL}/billing?status=success", cancel_url=f"{s.WEB_URL}/billing?status=cancel")
    return {"url": url}


@router.post("/billing/mock/complete", status_code=204)
async def mock_complete(body: PlanIn, request: Request, auth: AuthContext = Depends(billing_admin)):
    st = request.app.state
    if st.settings.BILLING_PROVIDER != "mock":
        raise not_found()
    if body.plan_id not in PURCHASABLE | {"free"}:
        raise validation("err.planInvalid")
    async with st.db.tx() as conn:
        await set_subscription(conn, auth.org_id, plan_id=body.plan_id, status="active", provider="mock",
                               current_period_end=datetime.now(UTC) + timedelta(days=30), actor=auth.user_id,
                               reason="mock_checkout")
    entitlements.service().invalidate(auth.org_id)
    return Response(status_code=204)


@router.post("/billing/portal")
async def portal(request: Request, auth: AuthContext = Depends(billing_admin)):
    s = request.app.state.settings
    if s.BILLING_PROVIDER == "mock":
        return {"url": f"{s.WEB_URL}/billing"}
    async with request.app.state.db.tx() as conn:
        customer = await conn.fetchval("SELECT stripe_customer_id FROM orgs WHERE id = $1", auth.org_id)
    if not customer:
        raise validation("err.noBillingInfo")
    return {"url": await StripeClient(s.STRIPE_SECRET_KEY).portal(customer=customer, return_url=f"{s.WEB_URL}/billing")}


@router.post("/billing/webhook/stripe")
async def stripe_webhook(request: Request):
    st = request.app.state
    payload = await request.body()
    try:
        event = verify_signature(payload, request.headers.get("stripe-signature"), st.settings.STRIPE_WEBHOOK_SECRET)
    except SignatureError as exc:
        return JSONResponse({"error": "invalid_signature", "message": f"Chữ ký webhook không hợp lệ: {exc}"},
                            status_code=400)
    if not isinstance(event, dict) or not event.get("id"):
        return JSONResponse({"error": "validation_error", "message": "Invalid event."}, status_code=400)
    price_to_plan = {st.settings.STRIPE_PRICE_PRO: "pro"} if st.settings.STRIPE_PRICE_PRO else {}
    async with st.db.tx() as conn:
        result = await handle_event(conn, event, grace_days=st.settings.BILLING_GRACE_DAYS, price_to_plan=price_to_plan)
    entitlements.service().invalidate()
    return {"received": True, "result": result}
