"""Đơn thanh toán trong nước theo kỳ trả trước (1/3/12 tháng): tạo đơn, ghi nhận đã thanh toán, đối soát.

Quy tắc:
- Số tiền là VND nguyên; giá lấy từ bảng plan_periods (không tin số tiền client gửi).
- `order_code` lấy từ sequence (duy nhất, không tái sử dụng). Bấm thanh toán lặp lại với cùng gói/kỳ/phương thức khi
  đơn cũ còn hạn -> trả lại đơn cũ (không tạo link thanh toán mới).
- `apply_paid` chỉ chuyển đơn sang 'paid' đúng một lần (khóa dòng FOR UPDATE); số tiền phải khớp tuyệt đối.
  Gọi lại (webhook phát lại, IPN gọi lại, job đối soát) trả 'duplicate' và không cộng thêm kỳ.
- Gia hạn khi còn hạn: kỳ mới nối tiếp ngày hết hạn hiện tại; đã hết hạn: tính từ lúc thanh toán.
- Sau kỳ có thời gian ân hạn (grace_until = hết hạn + BILLING_PREPAID_GRACE_DAYS), quá ân hạn -> job hạ về Free.
"""
from __future__ import annotations

import calendar
import logging
from datetime import UTC, datetime, timedelta

from apps.api.audit import audit
from apps.api.billing.gateways import GatewayError, OrderInfo, make_gateway
from apps.api.billing.plans import PREPAID as PREPAID_PROVIDERS
from apps.api.billing.subscriptions import set_subscription

log = logging.getLogger(__name__)

PERIODS = (1, 3, 12)


def add_months(dt: datetime, n: int) -> datetime:
    """Cộng tháng theo lịch, giữ giờ; ngày vượt cuối tháng -> ngày cuối tháng (31/1 + 1 tháng = 28|29/2)."""
    m = dt.month - 1 + n
    y, m = dt.year + m // 12, m % 12 + 1
    return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))


async def period_prices(conn) -> list[dict]:
    rows = await conn.fetch("SELECT pp.plan_id, pp.months, pp.price_vnd FROM plan_periods pp "
                            "JOIN plans p ON p.id = pp.plan_id ORDER BY p.sort_order, pp.months")
    return [dict(r) for r in rows]


async def price_for(conn, plan_id: str, months: int) -> int | None:
    return await conn.fetchval("SELECT price_vnd FROM plan_periods WHERE plan_id = $1 AND months = $2", plan_id, months)


def order_info(row, settings) -> OrderInfo:
    code = int(row["order_code"])
    web = settings.WEB_URL
    if row["method"] == "vnpay":
        ret = cancel = f"{web}/billing/result?provider=vnpay"
    else:
        ret, cancel = f"{web}/billing/result?order={code}", f"{web}/billing/result?order={code}&canceled=1"
    return OrderInfo(order_code=code, amount_vnd=int(row["amount_vnd"]),
                     # PayOS: tài khoản không liên kết qua payOS giới hạn nội dung chuyển khoản 9 ký tự.
                     description=f"HL{code}"[:9], return_url=ret, cancel_url=cancel,
                     expires_at_unix=int(row["expires_at"].timestamp()), client_ip=row["client_ip"] or "127.0.0.1",
                     locale=row["locale"] or "vi", created_at_unix=int(row["created_at"].timestamp()),
                     buyer=row["buyer"])


async def find_reusable(conn, org_id, *, method: str, plan_id: str, months: int, amount: int):
    return await conn.fetchrow(
        "SELECT * FROM payment_orders WHERE org_id = $1 AND method = $2 AND plan_id = $3 AND months = $4 "
        "AND amount_vnd = $5 AND status = 'pending' AND checkout_url IS NOT NULL "
        "AND expires_at > now() + interval '2 minutes' ORDER BY created_at DESC LIMIT 1",
        org_id, method, plan_id, months, amount)


async def insert_order(conn, *, org_id, user_id, method: str, provider: str, plan_id: str, months: int, amount: int,
                       buyer: dict | None, locale: str, client_ip: str | None, ttl_minutes: int):
    return await conn.fetchrow(
        "INSERT INTO payment_orders (org_id, user_id, method, provider, plan_id, months, amount_vnd, buyer, locale, "
        "client_ip, expires_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, now() + make_interval(mins => $11)) "
        "RETURNING *", org_id, user_id, method, provider, plan_id, months, amount, buyer, locale, client_ip, ttl_minutes)


def split_vat(total: int, vat_rate: str) -> tuple[int, int]:
    """Giá niêm yết đã gồm thuế -> (tiền trước thuế, tiền thuế). KCT / KKKNT / 0: không có thuế."""
    try:
        r = int(vat_rate)
    except ValueError:
        r = 0
    if r <= 0:
        return total, 0
    subtotal = round(total * 100 / (100 + r))
    return subtotal, total - subtotal


async def _buyer_for_invoice(conn, order) -> dict:
    if order["buyer"]:
        return dict(order["buyer"])
    u = await conn.fetchrow("SELECT name, email FROM users WHERE id = $1", order["user_id"]) if order["user_id"] else None
    return {"type": "personal", "name": (u["name"] if u else "") or "", "email": u["email"] if u else ""}


async def enqueue_invoice(conn, order, *, provider: str, vat_rate: str) -> None:
    """Một hóa đơn cho mỗi đơn đã thanh toán (ON CONFLICT: gọi lại không tạo thêm)."""
    if provider == "none":
        return
    subtotal, vat = split_vat(int(order["amount_vnd"]), vat_rate)
    await conn.execute(
        "INSERT INTO invoices (order_id, org_id, provider, reference_code, buyer, subtotal_vnd, vat_rate, vat_vnd, "
        "total_vnd) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) ON CONFLICT (order_id) DO NOTHING",
        order["id"], order["org_id"], provider, f"HL{order['order_code']}", await _buyer_for_invoice(conn, order),
        subtotal, vat_rate, vat, int(order["amount_vnd"]))


async def apply_paid(conn, order_id, *, amount: int | None, settings, provider_ref: str | None = None,
                     provider_txn: str | None = None, source: str) -> str:
    """Ghi nhận đơn đã thanh toán (trong transaction đang mở, bypass RLS hoặc đúng tenant).

    -> 'processed' | 'duplicate' | 'amount_mismatch' | 'not_found'.
    """
    order = await conn.fetchrow("SELECT * FROM payment_orders WHERE id = $1 FOR UPDATE", order_id)
    if order is None:
        return "not_found"
    if order["status"] in ("paid", "refunded"):
        return "duplicate"
    if amount is None or int(amount) != int(order["amount_vnd"]):
        await conn.execute("UPDATE payment_orders SET failure_reason = $2, updated_at = now() WHERE id = $1",
                           order_id, f"amount_mismatch:{amount}")
        await audit(conn, "payment_amount_mismatch", org_id=order["org_id"], order_code=order["order_code"],
                    expected=int(order["amount_vnd"]), got=amount, source=source)
        log.warning("đơn %s: sai số tiền (cần %s, nhận %s) từ %s", order["order_code"], order["amount_vnd"], amount, source)
        return "amount_mismatch"
    now = datetime.now(UTC)
    sub = await conn.fetchrow("SELECT plan_id, status, provider, current_period_end FROM subscriptions "
                              "WHERE org_id = $1 FOR UPDATE", order["org_id"])
    start = now
    if (sub is not None and sub["plan_id"] == order["plan_id"] and sub["provider"] in PREPAID_PROVIDERS
            and sub["status"] != "canceled" and sub["current_period_end"] and sub["current_period_end"] > now):
        start = sub["current_period_end"]
    end = add_months(start, int(order["months"]))
    # Đơn đã hết hạn / bị hủy nhưng tiền vẫn về (khách chuyển khoản muộn): vẫn ghi nhận, tiền đã thu.
    await conn.execute(
        "UPDATE payment_orders SET status = 'paid', paid_at = $2, period_start = $3, period_end = $4, "
        "provider_ref = COALESCE($5, provider_ref), provider_txn = COALESCE($6, provider_txn), failure_reason = NULL, "
        "updated_at = now() WHERE id = $1", order_id, now, start, end, provider_ref, provider_txn)
    await set_subscription(conn, order["org_id"], plan_id=order["plan_id"], status="active", provider=order["method"],
                           provider_sub_id=f"order:{order['order_code']}", current_period_end=end,
                           grace_until=end + timedelta(days=settings.BILLING_PREPAID_GRACE_DAYS),
                           actor=order["user_id"], reason=f"prepaid_{order['months']}m:{source}")
    await audit(conn, "payment_paid", org_id=order["org_id"], user_id=order["user_id"], order_code=order["order_code"],
                provider=order["provider"], method=order["method"], amount_vnd=int(order["amount_vnd"]),
                months=int(order["months"]), period_end=end.isoformat(), source=source)
    await enqueue_invoice(conn, order, provider=settings.EINVOICE_PROVIDER, vat_rate=settings.EINVOICE_VAT_RATE)
    return "processed"


async def mark_unpaid(conn, order_id, status: str, reason: str = "") -> bool:
    """pending -> failed | canceled | expired. Không đụng tới đơn đã thanh toán."""
    done = await conn.fetchval("UPDATE payment_orders SET status = $2, failure_reason = NULLIF($3, ''), "
                               "updated_at = now() WHERE id = $1 AND status = 'pending' RETURNING id",
                               order_id, status, reason)
    return done is not None


async def refresh_order(db, settings, order_id, *, transport=None) -> str | None:
    """Hỏi cổng trạng thái một đơn còn chờ (trang chờ thanh toán, job đối soát). Trả kết quả hoặc None."""
    async with db.system_tx() as conn:
        row = await conn.fetchrow("UPDATE payment_orders SET last_checked_at = now() WHERE id = $1 AND status = 'pending' "
                                  "AND provider <> 'mock' RETURNING *", order_id)
    if row is None:
        return None
    try:
        q = await make_gateway(settings, row["provider"], transport=transport).query(order_info(row, settings))
    except GatewayError as exc:
        log.warning("đối soát đơn %s: %s", row["order_code"], exc)
        return "error"
    async with db.system_tx() as conn:
        if q.status == "paid":
            return await apply_paid(conn, row["id"], amount=q.amount_vnd, settings=settings, provider_ref=q.provider_ref,
                                    provider_txn=q.provider_txn, source="reconcile")
        if q.status in ("failed", "canceled", "expired"):
            await mark_unpaid(conn, row["id"], q.status, "gateway")
            return q.status
        # Cổng vẫn báo chờ quá lâu sau hạn (khách chưa từng mở trang thanh toán): đóng đơn.
        if row["expires_at"] < datetime.now(UTC) - timedelta(minutes=settings.PAYMENT_EXPIRE_AFTER_MINUTES):
            await mark_unpaid(conn, row["id"], "expired", "timeout")
            return "expired"
    return "pending"


async def reconcile(db, settings, *, transport=None, limit: int = 100) -> dict:
    """Job đối soát: truy vấn cổng cho các đơn còn chờ (lỡ webhook/IPN). Chạy mỗi 5-10 phút."""
    async with db.system_tx() as conn:
        ids = [r["id"] for r in await conn.fetch(
            "SELECT id FROM payment_orders WHERE status = 'pending' AND provider <> 'mock' "
            "AND created_at < now() - interval '1 minute' "
            "AND (last_checked_at IS NULL OR last_checked_at < now() - interval '2 minutes') "
            "ORDER BY created_at LIMIT $1", limit)]
        # Đơn giả lập (dev) không có cổng để hỏi: hết hạn thì đóng.
        mock_expired = await conn.fetchval(
            "WITH x AS (UPDATE payment_orders SET status = 'expired', updated_at = now() WHERE status = 'pending' "
            "AND provider = 'mock' AND expires_at < now() RETURNING 1) SELECT count(*) FROM x")
    out: dict[str, int] = {"checked": len(ids), "mock_expired": int(mock_expired or 0)}
    for oid in ids:
        res = await refresh_order(db, settings, oid, transport=transport)
        if res:
            out[res] = out.get(res, 0) + 1
    return out
