"""Quyền lợi theo gói: một chỗ duy nhất để hỏi `can(org, feature)` và `limit(org, metric)`.

Đọc plan_entitlements từ DB, cache ngắn trong tiến trình; đổi gói thì gọi invalidate(org_id).
"""
from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime

from apps.api.billing.plans import ENTITLEMENT_KEYS, effective_plan, load_plans

_pending: set = set()

PLAN_TTL = 60.0     # bảng quyền lợi
ORG_TTL = 5.0       # gói của từng tổ chức


class EntitlementService:
    def __init__(self, db):
        self.db = db
        self._plans: dict[str, dict] = {}
        self._plans_at = 0.0
        self._org: dict[str, tuple[float, str]] = {}
        # Gọi khi bảng gói đổi (invalidate() không tham số): huỷ cache "plans" (apps/api/cache.py) trên mọi replica.
        self.on_plans_changed = None

    async def plans(self) -> dict[str, dict]:
        if not self._plans or time.monotonic() - self._plans_at > PLAN_TTL:
            async with self.db.tx() as conn:
                self._plans = {p["id"]: p for p in await load_plans(conn)}
            self._plans_at = time.monotonic()
        return self._plans

    async def plan_of(self, org_id) -> str:
        key = str(org_id)
        hit = self._org.get(key)
        if hit and time.monotonic() - hit[0] < ORG_TTL:
            return hit[1]
        async with self.db.tx() as conn:
            sub = await conn.fetchrow("SELECT plan_id, status, grace_until, provider, current_period_end "
                                      "FROM subscriptions WHERE org_id = $1", org_id)
        plan = effective_plan(sub, datetime.now(UTC))
        self._org[key] = (time.monotonic(), plan)
        return plan

    def invalidate(self, org_id=None) -> None:
        if org_id is None:
            self._org.clear()
            self._plans_at = 0.0
            if self.on_plans_changed is not None:
                try:
                    task = asyncio.get_running_loop().create_task(self.on_plans_changed())
                except RuntimeError:  # không có event loop (script đồng bộ): cache tự hết hạn theo TTL
                    return
                _pending.add(task)
                task.add_done_callback(_pending.discard)
        else:
            self._org.pop(str(org_id), None)

    async def for_plan(self, plan_id: str) -> dict:
        plans = await self.plans()
        ents = (plans.get(plan_id) or plans.get("free") or {}).get("entitlements", {})
        return {k: ents.get(k) for k in ENTITLEMENT_KEYS}

    async def all_for(self, org_id) -> dict:
        return await self.for_plan(await self.plan_of(org_id))

    async def can(self, org_id, feature: str) -> bool:
        """Cổng NĂNG LỰC kiểu bool (export, api_keys, watch_provisions...). "null = không giới hạn" chỉ áp dụng cho
        hạn mức dạng SỐ (xem limit()); ở đây một quyền thiếu/không khai báo (None) phải bị TỪ CHỐI (fail-closed),
        nếu không một gói cấu hình sai sẽ mở quyền trả phí cho mọi tổ chức."""
        v = (await self.all_for(org_id)).get(feature)
        if isinstance(v, bool):
            return v
        if v is None:              # quyền không khai báo trong gói -> từ chối (fail-closed)
            return False
        return bool(v)             # số > 0

    async def limit(self, org_id, metric: str) -> int | None:
        """None = không giới hạn."""
        v = (await self.all_for(org_id)).get(metric)
        if v is None:
            return None
        return int(v)


_service: EntitlementService | None = None


def set_service(svc: EntitlementService) -> None:
    global _service
    _service = svc


def service() -> EntitlementService:
    assert _service is not None, "entitlements chưa khởi tạo"
    return _service


async def can(org_id, feature: str) -> bool:
    return await service().can(org_id, feature)


async def limit(org_id, metric: str) -> int | None:
    return await service().limit(org_id, metric)
