"""Nhật ký kiểm toán: đăng nhập, đổi gói, tạo/thu hồi API key, xóa dữ liệu, đổi mật khẩu."""
from __future__ import annotations

import logging

log = logging.getLogger("audit")


async def audit(conn, action: str, *, user_id=None, org_id=None, ip: str | None = None, **detail) -> None:
    await conn.execute("INSERT INTO audit_log (org_id, user_id, action, detail, ip) VALUES ($1, $2, $3, $4, $5::inet)",
                       org_id, user_id, action, detail, ip)
    log.info("audit %s user=%s org=%s", action, user_id, org_id)
