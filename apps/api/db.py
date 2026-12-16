"""Kết nối Postgres (asyncpg) và transaction có ngữ cảnh tổ chức cho RLS.

- `tenant_tx(org_id)`: mọi truy vấn bảng multi-tenant chạy trong đây. Đặt `app.org_id` cục bộ cho
  transaction, nên Row-Level Security là lớp chặn thứ hai nếu code quên lọc theo org.
- `system_tx()`: job hệ thống / trang admin, đặt `app.bypass_rls = 'on'`.
- `tx()`: bảng không thuộc tổ chức (users, sessions, plans...).

Nếu vai trò `legal_app` tồn tại (migration 002) thì mỗi transaction chuyển sang vai trò đó, để RLS
có hiệu lực cả khi kết nối bằng superuser.
"""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import asyncpg

log = logging.getLogger(__name__)

APP_ROLE = "legal_app"


async def _init_conn(conn: asyncpg.Connection) -> None:
    for t in ("json", "jsonb"):
        await conn.set_type_codec(t, encoder=lambda v: json.dumps(v, ensure_ascii=False, default=str),
                                  decoder=json.loads, schema="pg_catalog")


class Database:
    def __init__(self, dsn: str, min_size: int = 1, max_size: int = 10):
        self.dsn, self.min_size, self.max_size = dsn, min_size, max_size
        self.pool: asyncpg.Pool | None = None
        self.use_role = False

    async def connect(self) -> None:
        self.pool = await asyncpg.create_pool(self.dsn, min_size=self.min_size, max_size=self.max_size,
                                              init=_init_conn, command_timeout=30)
        async with self.pool.acquire() as conn:
            self.use_role = bool(await conn.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = $1) "
                "AND pg_has_role(current_user, $1, 'MEMBER')", APP_ROLE))
        if not self.use_role:
            log.warning("vai trò %s không dùng được: RLS chỉ có hiệu lực nếu tài khoản DB không phải superuser",
                        APP_ROLE)

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    @asynccontextmanager
    async def _tx(self, org_id: str | UUID | None, bypass: bool) -> AsyncIterator[asyncpg.Connection]:
        assert self.pool is not None, "database not connected"
        async with self.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "SELECT set_config('app.org_id', $1, true), set_config('app.bypass_rls', $2, true)"
                + (", set_config('role', $3, true)" if self.use_role else ""),
                str(org_id) if org_id else "", "on" if bypass else "off",
                *([APP_ROLE] if self.use_role else []))
            yield conn

    def tenant_tx(self, org_id: str | UUID):
        if not org_id:
            raise ValueError("tenant_tx cần org_id")
        return self._tx(org_id, False)

    def system_tx(self):
        return self._tx(None, True)

    def tx(self):
        """Transaction không gắn tổ chức: chỉ dùng cho bảng không có RLS (users, sessions, plans...)."""
        return self._tx(None, False)

    async def ping(self) -> bool:
        try:
            async with self.pool.acquire() as conn:  # type: ignore[union-attr]
                return await conn.fetchval("SELECT 1") == 1
        except Exception:  # noqa: BLE001
            return False
