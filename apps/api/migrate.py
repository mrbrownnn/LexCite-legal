"""Áp dụng db/migrations/*.sql theo thứ tự, ghi lại trong bảng schema_migrations, rồi nạp bản dịch giao diện
từ db/seed/ui_messages.json (không ghi đè bản dịch quản trị viên đã sửa).

    python -m apps.api.migrate
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import asyncpg

from apps.api.i18n import sync_seed
from apps.api.settings import get_settings

log = logging.getLogger("migrate")
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "db" / "migrations"
LOCK_ID = 74_210_001


async def migrate(dsn: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
    conn = await asyncpg.connect(dsn)
    applied_now: list[str] = []
    try:
        await conn.execute("SELECT pg_advisory_lock($1)", LOCK_ID)
        await conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                           "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {r["version"] for r in await conn.fetch("SELECT version FROM schema_migrations")}
        for path in sorted(directory.glob("*.sql")):
            if path.name in done:
                continue
            log.info("áp dụng %s", path.name)
            async with conn.transaction():
                await conn.execute(path.read_text(encoding="utf-8"))
                await conn.execute("INSERT INTO schema_migrations (version) VALUES ($1)", path.name)
            applied_now.append(path.name)
        if await conn.fetchval("SELECT to_regclass('ui_messages') IS NOT NULL"):
            async with conn.transaction():
                res = await sync_seed(conn)
            log.info("bản dịch: %d dòng cập nhật, %d dòng xóa", res["upserted"], res["removed"])
    finally:
        await conn.execute("SELECT pg_advisory_unlock($1)", LOCK_ID)
        await conn.close()
    return applied_now


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    settings.check_runtime()    # cấu hình sai thì dừng trước khi đổi schema (014 xóa bảng bản cũ còn đọc)
    applied = asyncio.run(migrate(settings.DATABASE_URL))
    log.info("xong: %d migration mới", len(applied))


if __name__ == "__main__":
    main()
