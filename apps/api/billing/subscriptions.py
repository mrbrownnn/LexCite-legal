"""Thay đổi gói của tổ chức (dùng chung cho mock, webhook Stripe và job hằng ngày)."""
from __future__ import annotations

from datetime import datetime, timedelta

from apps.api.audit import audit


async def set_subscription(conn, org_id, *, plan_id: str, status: str, provider: str,
                           provider_sub_id: str | None = None, current_period_end: datetime | None = None,
                           grace_until: datetime | None = None, actor=None, reason: str = "") -> None:
    old = await conn.fetchrow("SELECT plan_id, status FROM subscriptions WHERE org_id = $1", org_id)
    await conn.execute(
        "INSERT INTO subscriptions (org_id, plan_id, status, provider, provider_sub_id, current_period_end, "
        "grace_until, updated_at) VALUES ($1, $2, $3, $4, $5, $6, $7, now()) "
        "ON CONFLICT (org_id) DO UPDATE SET plan_id = EXCLUDED.plan_id, status = EXCLUDED.status, "
        "provider = EXCLUDED.provider, provider_sub_id = COALESCE(EXCLUDED.provider_sub_id, subscriptions.provider_sub_id), "
        "current_period_end = EXCLUDED.current_period_end, grace_until = EXCLUDED.grace_until, updated_at = now()",
        org_id, plan_id, status, provider, provider_sub_id, current_period_end, grace_until)
    if old is None or old["plan_id"] != plan_id or old["status"] != status:
        await audit(conn, "plan_change", org_id=org_id, user_id=actor,
                    old_plan=old["plan_id"] if old else None, old_status=old["status"] if old else None,
                    new_plan=plan_id, new_status=status, provider=provider, reason=reason)


async def mark_past_due(conn, org_id, grace_days: int) -> None:
    """Thanh toán thất bại: giữ gói trong thời gian ân hạn, không xóa dữ liệu."""
    row = await conn.fetchrow("SELECT plan_id, status, grace_until, provider, current_period_end "
                              "FROM subscriptions WHERE org_id = $1", org_id)
    if row is None or row["plan_id"] == "free":
        return
    grace = row["grace_until"] or (datetime.now().astimezone() + timedelta(days=grace_days))
    await set_subscription(conn, org_id, plan_id=row["plan_id"], status="past_due", provider=row["provider"],
                           current_period_end=row["current_period_end"], grace_until=grace,
                           reason="payment_failed")


async def downgrade_to_free(conn, org_id, *, reason: str) -> None:
    row = await conn.fetchrow("SELECT provider FROM subscriptions WHERE org_id = $1", org_id)
    await set_subscription(conn, org_id, plan_id="free", status="active",
                           provider=row["provider"] if row else "none", reason=reason)
