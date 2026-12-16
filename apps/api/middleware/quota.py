"""Hạn mức câu hỏi mỗi ngày: bộ đếm nhanh trong Redis + usage_events trong Postgres làm sổ cái.

Đếm theo tổ chức (gói gắn với tổ chức), reset lúc 00:00 giờ Việt Nam.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from apps.api.errors import ApiError

VN_TZ = timezone(timedelta(hours=7))
# Không tính vào hạn mức ngày: lỗi phía nhà cung cấp LLM / model từ chối.
NO_CHARGE_STATUSES = frozenset({"llm_unavailable", "refused"})


def day_key(now: datetime | None = None) -> str:
    return (now or datetime.now(VN_TZ)).astimezone(VN_TZ).strftime("%Y%m%d")


def next_reset(now: datetime | None = None) -> datetime:
    n = (now or datetime.now(VN_TZ)).astimezone(VN_TZ)
    return (n + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class Quota:
    def __init__(self, redis, db=None):
        self.redis, self.db = redis, db

    async def _ensure(self, org_id, key: str) -> None:
        """Khóa bộ đếm mất (Redis khởi động lại / bị xóa) -> dựng lại từ sổ cái usage_events của hôm nay (giờ VN)."""
        if self.db is None or await self.redis.exists(key):
            return
        start = datetime.now(VN_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
        async with self.db.tenant_tx(org_id) as conn:
            n = await conn.fetchval(
                "SELECT count(*) FROM usage_events WHERE org_id = $1 AND kind = 'question' AND created_at >= $2 "
                "AND status <> ALL($3::text[])", org_id, start, list(NO_CHARGE_STATUSES))
        await self.redis.set(key, int(n), nx=True, ex=60 * 60 * 48)

    def _key(self, org_id) -> str:
        return f"quota:{org_id}:{day_key()}"

    async def used_today(self, org_id) -> int:
        await self._ensure(org_id, self._key(org_id))
        return int(await self.redis.get(self._key(org_id)) or 0)

    async def consume(self, org_id, limit: int | None) -> int:
        """Tăng bộ đếm; vượt hạn mức -> hoàn lại và trả 429 quota_exceeded."""
        key = self._key(org_id)
        await self._ensure(org_id, key)
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, 60 * 60 * 48)
        n, _ = await pipe.execute()
        if limit is not None and n > limit:
            await self.redis.decr(key)
            reset = next_reset()
            raise ApiError(429, "quota_exceeded",
                           f"Bạn đã dùng hết {limit} câu hỏi hôm nay. Hạn mức được làm mới lúc 0 giờ, "
                           "hoặc nâng cấp gói để hỏi thêm.",
                           headers={"Retry-After": str(int((reset - datetime.now(VN_TZ)).total_seconds()))},
                           limit=limit, reset_at=reset.astimezone(UTC).isoformat())
        return n

    async def refund(self, org_id) -> None:
        await self.redis.decr(self._key(org_id))

    # ---- chi phí LLM (USD) theo tổ chức và toàn hệ thống
    async def add_cost(self, org_id, usd: float) -> None:
        if usd <= 0:
            return
        d = day_key()
        pipe = self.redis.pipeline()
        for k in (f"cost:{org_id}:{d}", f"cost:all:{d}"):
            pipe.incrbyfloat(k, usd)
            pipe.expire(k, 60 * 60 * 48)
        await pipe.execute()

    async def cost_today(self, org_id=None) -> float:
        return float(await self.redis.get(f"cost:{org_id or 'all'}:{day_key()}") or 0.0)
