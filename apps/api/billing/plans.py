"""Gói dịch vụ: đọc từ bảng plans + plan_entitlements (không viết cứng quyền lợi trong code)."""
from __future__ import annotations

ENTITLEMENT_KEYS = ["questions_per_day", "rate_per_minute", "history_days", "fallback_model", "private_docs",
                    "export", "members", "api_keys", "watch_provisions"]
PURCHASABLE = {"pro"}           # Business: liên hệ bán hàng
PAID_PLANS = {"pro", "business"}
PREPAID = {"payos", "vnpay"}     # nhà cung cấp theo kỳ trả trước (apps/api/billing/orders.py)


async def load_plans(conn) -> list[dict]:
    plans = await conn.fetch("SELECT id, name, price_vnd, price_usd_cents, stripe_price_id, public "
                             "FROM plans ORDER BY sort_order")
    ents = await conn.fetch("SELECT plan_id, key, value FROM plan_entitlements")
    by_plan: dict[str, dict] = {}
    for e in ents:
        by_plan.setdefault(e["plan_id"], {})[e["key"]] = e["value"]
    return [dict(p) | {"entitlements": by_plan.get(p["id"], {})} for p in plans]


def effective_plan(sub, now) -> str:
    """Gói đang áp dụng từ dòng subscriptions (None -> free).

    past_due vẫn giữ gói trong thời gian ân hạn; quá hạn -> free (job hằng ngày sẽ hạ gói hẳn, không xóa dữ liệu).
    Gói đặt thủ công (provider "manual") có ngày hết hạn: quá hạn -> free.
    """
    if sub is None:
        return "free"
    if sub["status"] == "canceled":
        return "free"
    if sub["provider"] == "manual" and sub["current_period_end"] is not None and sub["current_period_end"] < now:
        return "free"
    if sub["status"] == "past_due" and sub["grace_until"] is not None and sub["grace_until"] < now:
        return "free"
    # Trả trước (PayOS/VNPay): grace_until = hết kỳ + ân hạn, đặt ngay khi thanh toán; quá mốc -> free kể cả khi job
    # hằng ngày chưa kịp chạy.
    if sub["provider"] in PREPAID and sub["grace_until"] is not None and sub["grace_until"] < now:
        return "free"
    return sub["plan_id"]
