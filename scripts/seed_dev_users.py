"""Tạo tài khoản test cho môi trường dev (KHÔNG chạy ở staging/production).

    python -m scripts.seed_dev_users            # dùng DATABASE_URL trong .env
    python -m scripts.seed_dev_users --reset    # xóa rồi tạo lại các tài khoản @example.com

Chạy lại được: tài khoản đã có thì cập nhật mật khẩu, gói và quyền cho đúng.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime, timedelta

import asyncpg

from apps.api.auth import passwords, totp
from apps.api.routes.auth import create_user
from apps.api.settings import Settings

PASSWORD = "MockTest@2026"
# Secret TOTP cố định để dễ thêm vào app xác thực; chỉ dùng cho dev.
ADMIN_TOTP_SECRET = "JBSWY3DPEHPK3PXPLEGALDEVADMIN234"

ACCOUNTS = [
    # email, tên, gói, admin, đã xác minh
    ("free@example.com", "Người dùng Free", "free", False, True),
    ("pro@example.com", "Người dùng Pro", "pro", False, True),
    ("business@example.com", "Chủ doanh nghiệp", "business", False, True),
    ("member@example.com", "Nhân viên doanh nghiệp", None, False, True),
    ("admin@example.com", "Quản trị viên", "pro", True, True),
    ("unverified@example.com", "Chưa xác minh email", "free", False, False),
]


async def _set_plan(conn, org_id, plan: str) -> None:
    end = datetime.now(UTC) + timedelta(days=365) if plan != "free" else None
    await conn.execute(
        "INSERT INTO subscriptions (org_id, plan_id, status, provider, current_period_end) "
        "VALUES ($1, $2, 'active', $3, $4) ON CONFLICT (org_id) DO UPDATE SET plan_id = $2, status = 'active', "
        "provider = $3, current_period_end = $4, grace_until = NULL, updated_at = now()",
        org_id, plan, "manual" if plan != "free" else "none", end)


async def seed(dsn: str, reset: bool) -> list[tuple[str, str]]:
    conn = await asyncpg.connect(dsn)
    out = []
    try:
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.bypass_rls', 'on', true)")
            if reset:
                emails = [a[0] for a in ACCOUNTS]
                orgs = await conn.fetch("SELECT default_org_id FROM users WHERE email = ANY($1)", emails)
                await conn.execute("DELETE FROM users WHERE email = ANY($1)", emails)
                await conn.execute("DELETE FROM orgs WHERE id = ANY($1::uuid[])", [r[0] for r in orgs])
            pw_hash = passwords.hash_password(PASSWORD)
            ids = {}
            for email, name, plan, admin, verified in ACCOUNTS:
                row = await conn.fetchrow("SELECT id, default_org_id FROM users WHERE email = $1", email)
                if row is None:
                    row = await create_user(conn, email=email, name=name, password_hash=pw_hash, verified=verified)
                await conn.execute(
                    "UPDATE users SET password_hash = $2, name = $3, is_admin = $4, "
                    "email_verified_at = CASE WHEN $5 THEN COALESCE(email_verified_at, now()) END, "
                    "totp_secret = $6, totp_enabled = $7 WHERE id = $1",
                    row["id"], pw_hash, name, admin, verified,
                    ADMIN_TOTP_SECRET if admin else None, admin)
                ids[email] = (row["id"], row["default_org_id"])
                if plan:
                    await _set_plan(conn, row["default_org_id"], plan)
                out.append((email, plan or "business (thành viên)"))
            # Tổ chức doanh nghiệp: business@ là owner, member@ là thành viên.
            biz_org = ids["business@example.com"][1]
            await conn.execute("UPDATE orgs SET name = 'Công ty TNHH Thử Nghiệm', personal = false WHERE id = $1",
                               biz_org)
            member_id = ids["member@example.com"][0]
            await conn.execute("INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, 'member') "
                               "ON CONFLICT DO NOTHING", biz_org, member_id)
            await conn.execute("UPDATE users SET default_org_id = $2 WHERE id = $1", member_id, biz_org)
    finally:
        await conn.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    s = Settings()
    if s.ENV not in ("dev", "test"):
        raise SystemExit(f"Từ chối: ENV={s.ENV}. Chỉ chạy ở dev/test.")
    for email, plan in asyncio.run(seed(s.DATABASE_URL, a.reset)):
        print(f"{email:24} {plan}")
    print(f"\nMật khẩu chung: {PASSWORD}")
    print(f"TOTP admin: {ADMIN_TOTP_SECRET}\n  {totp.provisioning_uri(ADMIN_TOTP_SECRET, 'admin@example.com')}")


if __name__ == "__main__":
    main()
