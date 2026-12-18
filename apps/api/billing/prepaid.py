"""Vòng đời gói trả trước (PayOS / VNPay): nhắc gia hạn D-7, D-1, hết kỳ -> ân hạn -> hạ về Free.

Chạy trong job hằng ngày (apps/api/jobs.py). Mỗi email nhắc gửi một lần cho mỗi ngày hết hạn
(bảng subscription_reminders), nên chạy lại job không gửi trùng.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta, timezone

from apps.api.billing.orders import PREPAID_PROVIDERS
from apps.api.billing.subscriptions import downgrade_to_free, set_subscription
from apps.api.i18n import tr

log = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))


async def expire_prepaid(db) -> dict:
    out = {"period_ended": 0, "downgraded": 0}
    async with db.system_tx() as conn:
        ended = await conn.fetch(
            "SELECT org_id, plan_id, provider, current_period_end, grace_until FROM subscriptions "
            "WHERE provider = ANY($1::text[]) AND plan_id <> 'free' AND status = 'active' "
            "AND current_period_end < now() AND (grace_until IS NULL OR grace_until >= now())", list(PREPAID_PROVIDERS))
        for r in ended:
            # Hết kỳ: giữ gói trong thời gian ân hạn (trạng thái past_due để giao diện nhắc gia hạn).
            await set_subscription(conn, r["org_id"], plan_id=r["plan_id"], status="past_due", provider=r["provider"],
                                   current_period_end=r["current_period_end"],
                                   grace_until=r["grace_until"] or datetime.now(UTC), reason="prepaid_period_ended")
        out["period_ended"] = len(ended)
        gone = await conn.fetch(
            "SELECT org_id FROM subscriptions WHERE provider = ANY($1::text[]) AND plan_id <> 'free' "
            "AND grace_until < now()", list(PREPAID_PROVIDERS))
        for r in gone:
            await downgrade_to_free(conn, r["org_id"], reason="prepaid_expired")
        out["downgraded"] = len(gone)
    return out


def _kind(period_end: datetime, grace_until: datetime | None, now: datetime) -> str | None:
    left = period_end - now
    if timedelta(days=1) < left <= timedelta(days=7):
        return "d7"
    if timedelta(0) < left <= timedelta(days=1):
        return "d1"
    if left <= timedelta(0) and grace_until is not None and grace_until > now:
        return "expired"
    return None


async def renewal_reminders(db, email, web_url: str, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    sent = 0
    async with db.system_tx() as conn:
        subs = await conn.fetch(
            "SELECT s.org_id, s.plan_id, s.current_period_end, s.grace_until, p.name AS plan_name FROM subscriptions s "
            "JOIN plans p ON p.id = s.plan_id WHERE s.provider = ANY($1::text[]) AND s.plan_id <> 'free' "
            "AND s.current_period_end IS NOT NULL AND s.status IN ('active', 'past_due')", list(PREPAID_PROVIDERS))
        for s in subs:
            kind = _kind(s["current_period_end"], s["grace_until"], now)
            if kind is None:
                continue
            fresh = await conn.fetchval(
                "INSERT INTO subscription_reminders (org_id, period_end, kind) VALUES ($1, $2, $3) "
                "ON CONFLICT DO NOTHING RETURNING 1", s["org_id"], s["current_period_end"], kind)
            if not fresh:
                continue
            people = await conn.fetch(
                "SELECT u.email, u.locale FROM memberships m JOIN users u ON u.id = m.user_id WHERE m.org_id = $1 "
                "AND m.role IN ('owner', 'admin') AND u.disabled_at IS NULL", s["org_id"])
            date = s["current_period_end"].astimezone(VN_TZ).strftime("%d/%m/%Y")
            grace = (s["grace_until"] or s["current_period_end"]).astimezone(VN_TZ).strftime("%d/%m/%Y")
            link = f"{web_url}/checkout?plan={s['plan_id']}"
            for p in people:
                loc = p["locale"]
                if kind == "expired":
                    subject = tr("email.renewal.expiredSubject", loc, plan=s["plan_name"])
                    body = tr("email.renewal.expiredBody", loc, plan=s["plan_name"], date=date, grace=grace, link=link)
                else:
                    days = 7 if kind == "d7" else 1
                    subject = tr("email.renewal.subject", loc, plan=s["plan_name"], days=days)
                    body = tr("email.renewal.body", loc, plan=s["plan_name"], date=date, link=link)
                try:
                    await email.send(p["email"], subject, body)
                    sent += 1
                except Exception as exc:  # noqa: BLE001 - một hộp thư lỗi không chặn các tổ chức khác
                    log.warning("không gửi được email nhắc gia hạn: %s", exc)
    return sent
