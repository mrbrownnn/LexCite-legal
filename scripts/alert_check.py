"""Kiểm tra ngưỡng vận hành và gửi cảnh báo Telegram. Chạy mỗi 5 phút bằng cron / systemd timer.

    python scripts/alert_check.py [--window-minutes 15] [--dry-run]

Đọc:
  - bảng usage_events (Postgres, DATABASE_URL): tỷ lệ lỗi và p95 độ trễ trong cửa sổ gần nhất,
    tổng chi phí LLM từ 00:00 hôm nay (giờ Việt Nam).
  - bộ đếm lỗi đơn giản trong Redis (REDIS_URL, tùy chọn): key `metrics:errors:<YYYYMMDDHH>` (UTC) mà
    API INCR mỗi khi trả 5xx. Thiếu key thì coi như 0.
Ngưỡng (biến môi trường):
  ALERT_ERROR_RATE (mặc định 0.05), ALERT_P95_MS (15000), ALERT_MIN_REQUESTS (20 — dưới mức này không xét
  tỷ lệ lỗi/p95 để tránh báo động giả), ALERT_ERRORS_PER_HOUR (50),
  ALERT_COST_USD (mặc định 80% của LLM_DAILY_COST_CAP_USD).
Gửi: TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID. Thiếu thì chỉ in ra stdout. Mã thoát 2 nếu có cảnh báo.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import httpx

VN_TZ = timezone(timedelta(hours=7))


@dataclass
class Metrics:
    requests: int = 0
    errors: int = 0
    p95_ms: float = 0.0
    cost_today_usd: float = 0.0
    errors_last_hour: int = 0          # từ bộ đếm Redis

    @property
    def error_rate(self) -> float:
        return self.errors / self.requests if self.requests else 0.0


@dataclass
class Thresholds:
    error_rate: float = 0.05
    p95_ms: float = 15000
    min_requests: int = 20
    errors_per_hour: int = 50
    cost_usd: float = 40.0

    @classmethod
    def from_env(cls) -> Thresholds:
        cap = float(os.getenv("LLM_DAILY_COST_CAP_USD", "50"))
        return cls(
            error_rate=float(os.getenv("ALERT_ERROR_RATE", "0.05")),
            p95_ms=float(os.getenv("ALERT_P95_MS", "15000")),
            min_requests=int(os.getenv("ALERT_MIN_REQUESTS", "20")),
            errors_per_hour=int(os.getenv("ALERT_ERRORS_PER_HOUR", "50")),
            cost_usd=float(os.getenv("ALERT_COST_USD", str(round(cap * 0.8, 2)))),
        )


async def collect_metrics(dsn: str, window_minutes: int = 15, redis_url: str = "",
                          now: datetime | None = None) -> Metrics:
    import asyncpg

    now = now or datetime.now(UTC)
    day_start = now.astimezone(VN_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    con = await asyncpg.connect(dsn.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        async with con.transaction():
            # usage_events bật FORCE RLS: job hệ thống đọc toàn bộ các tổ chức.
            await con.execute("SELECT set_config('app.bypass_rls', 'on', true)")
            row = await con.fetchrow(
                """SELECT count(*) AS n,
                          count(*) FILTER (WHERE status NOT IN ('ok', 'cached', 'no_basis')) AS err,
                          COALESCE(percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms), 0) AS p95
                   FROM usage_events WHERE kind = 'question' AND created_at >= $1""",
                now - timedelta(minutes=window_minutes),
            )
            cost = await con.fetchval("SELECT COALESCE(sum(cost_usd), 0) FROM usage_events WHERE created_at >= $1",
                                      day_start)
    finally:
        await con.close()
    m = Metrics(requests=row["n"], errors=row["err"], p95_ms=float(row["p95"]), cost_today_usd=float(cost))
    if redis_url:
        import redis

        r = redis.Redis.from_url(redis_url)
        try:
            m.errors_last_hour = int(r.get(f"metrics:errors:{now:%Y%m%d%H}") or 0)
        finally:
            r.close()
    return m


def evaluate(m: Metrics, t: Thresholds) -> list[str]:
    alerts: list[str] = []
    if m.requests >= t.min_requests and m.error_rate > t.error_rate:
        alerts.append(f"Tỷ lệ lỗi {m.error_rate:.1%} ({m.errors}/{m.requests}) vượt ngưỡng {t.error_rate:.0%}")
    if m.requests >= t.min_requests and m.p95_ms > t.p95_ms:
        alerts.append(f"p95 độ trễ {m.p95_ms / 1000:.1f}s vượt ngưỡng {t.p95_ms / 1000:.1f}s")
    if m.errors_last_hour > t.errors_per_hour:
        alerts.append(f"{m.errors_last_hour} lỗi 5xx trong giờ này (ngưỡng {t.errors_per_hour})")
    if m.cost_today_usd > t.cost_usd:
        alerts.append(f"Chi phí LLM hôm nay ${m.cost_today_usd:.2f} vượt ngưỡng ${t.cost_usd:.2f}")
    return alerts


def send_telegram(text: str, token: str, chat_id: str, client: httpx.Client | None = None) -> bool:
    own = client is None
    client = client or httpx.Client(timeout=10)
    try:
        r = client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True})
        return r.status_code == 200 and bool(r.json().get("ok"))
    except httpx.HTTPError:
        return False
    finally:
        if own:
            client.close()


def format_message(alerts: list[str], env: str) -> str:
    return f"[legal-rag:{env}] Cảnh báo vận hành\n" + "\n".join(f"- {a}" for a in alerts)


def main(argv: list[str] | None = None, *, metrics: Metrics | None = None, client: httpx.Client | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window-minutes", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true", help="không gửi Telegram")
    args = ap.parse_args(argv)
    if metrics is None:
        dsn = os.getenv("DATABASE_URL", "")
        if not dsn:
            print("thiếu DATABASE_URL", file=sys.stderr)
            return 1
        metrics = asyncio.run(collect_metrics(dsn, args.window_minutes, os.getenv("REDIS_URL", "")))
    alerts = evaluate(metrics, Thresholds.from_env())
    if not alerts:
        print(f"OK: {metrics}")
        return 0
    msg = format_message(alerts, os.getenv("ENV", "dev"))
    print(msg)
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", "")
    if token and chat and not args.dry_run and not send_telegram(msg, token, chat, client):
        print("gửi Telegram thất bại", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
