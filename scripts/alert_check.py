"""Kiểm tra ngưỡng vận hành và gửi cảnh báo (Telegram, email). Chạy mỗi 5 phút bằng cron / systemd timer.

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

Job / thanh toán / ghi trễ / sao lưu (`collect_ops`, `evaluate_ops`):
  - job cron trong Redis `metrics:jobs` (apps/api/jobs.py ghi): lần chạy cuối lỗi, hoặc quá hạn
    ALERT_JOBS (mặc định "jobs_billing=30,jobs_daily=1560" — phút). Chưa từng chạy chỉ báo khi ENV=prod.
  - thanh toán trong ALERT_BILLING_HOURS giờ (mặc định 6): đơn PayOS/VNPay `failed` (ALERT_FAILED_ORDERS, 3),
    hóa đơn điện tử `failed` (ALERT_FAILED_INVOICES, 1), webhook/IPN bị từ chối — bộ đếm Redis
    `metrics:webhook_errors:<YYYYMMDDHH>` (ALERT_WEBHOOK_ERRORS, 5).
  - ghi trễ (Redis stream WRITE_BEHIND_STREAM, mặc định wb:events): tồn đọng > ALERT_WB_BACKLOG (5000) thông điệp,
    thông điệp cũ nhất chưa ghi quá ALERT_WB_MAX_AGE_MINUTES (10) phút, hoặc stream `:dead` tăng thêm.
  - sao lưu (khi đặt ALERT_BACKUP_DIR, thư mục BACKUP_DIR của scripts/backup.sh): `.last_backup` hoặc
    `.last_verify_ok` cũ hơn ALERT_BACKUP_MAX_AGE_HOURS (26) giờ.
Gửi: Telegram (TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID) và/hoặc email (ALERT_EMAIL_TO, phân cách bằng dấu phẩy; qua
Resend nếu có RESEND_API_KEY, ngược lại SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASSWORD; người gửi EMAIL_FROM).
Thiếu cả hai thì chỉ in ra stdout. Mã thoát 2 nếu có cảnh báo.
Cài đặt: ops/systemd/legalrag-alert.{service,timer} (docs/operations.md mục 6.2).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import smtplib
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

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


# ------------------------------------------------------------------ job / thanh toán / ghi trễ / sao lưu
@dataclass
class OpsMetrics:
    jobs: dict[str, dict] = field(default_factory=dict)   # job -> {"ts", "ok", ...} từ Redis metrics:jobs
    failed_orders: int = 0
    failed_invoices: int = 0
    webhook_errors: int = 0
    wb_backlog: int = 0
    wb_oldest_age_s: float = 0.0
    wb_dead_new: int = 0
    backup_age_h: float | None = None       # None = không kiểm tra
    verify_age_h: float | None = None
    now: float = field(default_factory=time.time)


def _parse_jobs(spec: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for part in spec.replace(";", ",").split(","):
        name, _, minutes = part.strip().partition("=")
        if name and minutes:
            out[name] = float(minutes)
    return out


@dataclass
class OpsThresholds:
    jobs: dict[str, float] = field(default_factory=lambda: {"jobs_billing": 30.0, "jobs_daily": 1560.0})
    require_jobs: bool = False
    billing_hours: int = 6
    failed_orders: int = 3
    failed_invoices: int = 1
    webhook_errors: int = 5
    wb_backlog: int = 5000
    wb_max_age_min: float = 10.0
    backup_max_age_h: float = 26.0

    @classmethod
    def from_env(cls) -> OpsThresholds:
        return cls(
            jobs=_parse_jobs(os.getenv("ALERT_JOBS", "jobs_billing=30,jobs_daily=1560")),
            require_jobs=os.getenv("ENV", "dev") == "prod",
            billing_hours=int(os.getenv("ALERT_BILLING_HOURS", "6")),
            failed_orders=int(os.getenv("ALERT_FAILED_ORDERS", "3")),
            failed_invoices=int(os.getenv("ALERT_FAILED_INVOICES", "1")),
            webhook_errors=int(os.getenv("ALERT_WEBHOOK_ERRORS", "5")),
            wb_backlog=int(os.getenv("ALERT_WB_BACKLOG", "5000")),
            wb_max_age_min=float(os.getenv("ALERT_WB_MAX_AGE_MINUTES", "10")),
            backup_max_age_h=float(os.getenv("ALERT_BACKUP_MAX_AGE_HOURS", "26")),
        )


def _file_age_h(path: Path, now: float) -> float:
    try:
        ts = float(path.read_text().strip())
    except (OSError, ValueError):
        return float("inf")
    return max(0.0, (now - ts) / 3600)


def _stream_id_ms(entry_id) -> int:
    v = entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id)
    return int(v.split("-")[0])


def collect_redis_ops(r, m: OpsMetrics, hours: int, stream: str, now: datetime) -> None:
    """Đọc job, bộ đếm webhook và trạng thái stream ghi trễ từ một client redis (đồng bộ)."""
    for job, raw in (r.hgetall("metrics:jobs") or {}).items():
        name = job.decode() if isinstance(job, bytes) else job
        try:
            m.jobs[name] = json.loads(raw)
        except ValueError:
            continue
    keys = [f"metrics:webhook_errors:{now - timedelta(hours=h):%Y%m%d%H}" for h in range(hours)]
    m.webhook_errors = sum(int(v or 0) for v in r.mget(keys))
    m.wb_backlog = int(r.xlen(stream) or 0)
    if m.wb_backlog:
        first = r.xrange(stream, count=1)
        if first:
            m.wb_oldest_age_s = max(0.0, now.timestamp() - _stream_id_ms(first[0][0]) / 1000)
    dead = int(r.xlen(f"{stream}:dead") or 0)
    seen_key = f"alert:seen:{stream}:dead"
    seen = int(r.get(seen_key) or 0)
    m.wb_dead_new = max(0, dead - seen)
    r.set(seen_key, dead)


async def collect_ops(dsn: str, redis_url: str = "", hours: int = 6, backup_dir: str = "",
                      stream: str = "wb:events", now: datetime | None = None) -> OpsMetrics:
    import asyncpg

    now = now or datetime.now(UTC)
    m = OpsMetrics(now=now.timestamp())
    since = now - timedelta(hours=hours)
    con = await asyncpg.connect(dsn.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        async with con.transaction():
            await con.execute("SELECT set_config('app.bypass_rls', 'on', true)")
            m.failed_orders = await con.fetchval(
                "SELECT count(*) FROM payment_orders WHERE status = 'failed' AND updated_at >= $1", since)
            m.failed_invoices = await con.fetchval(
                "SELECT count(*) FROM invoices WHERE status = 'failed' AND updated_at >= $1", since)
    finally:
        await con.close()
    if redis_url:
        import redis

        r = redis.Redis.from_url(redis_url)
        try:
            collect_redis_ops(r, m, hours, stream, now)
        finally:
            r.close()
    if backup_dir:
        m.backup_age_h = _file_age_h(Path(backup_dir) / ".last_backup", m.now)
        m.verify_age_h = _file_age_h(Path(backup_dir) / ".last_verify_ok", m.now)
    return m


def evaluate_ops(m: OpsMetrics, t: OpsThresholds) -> list[str]:
    alerts: list[str] = []
    for job, max_min in t.jobs.items():
        info = m.jobs.get(job)
        if info is None:
            if t.require_jobs:
                alerts.append(f"Job {job} chưa từng chạy (kiểm tra cron / systemd timer)")
            continue
        age_min = (m.now - float(info.get("ts", 0))) / 60
        if not info.get("ok", True):
            alerts.append(f"Job {job} lần chạy cuối LỖI ({age_min:.0f} phút trước)")
        elif age_min > max_min:
            alerts.append(f"Job {job} không chạy {age_min:.0f} phút (ngưỡng {max_min:.0f})")
    if m.failed_orders >= t.failed_orders:
        alerts.append(f"{m.failed_orders} đơn thanh toán thất bại trong {t.billing_hours} giờ")
    if m.failed_invoices >= t.failed_invoices:
        alerts.append(f"{m.failed_invoices} hóa đơn điện tử phát hành thất bại trong {t.billing_hours} giờ")
    if m.webhook_errors >= t.webhook_errors:
        alerts.append(f"{m.webhook_errors} webhook/IPN thanh toán bị từ chối trong {t.billing_hours} giờ")
    if m.wb_backlog > t.wb_backlog:
        alerts.append(f"Ghi trễ tồn đọng {m.wb_backlog} thông điệp (ngưỡng {t.wb_backlog})")
    if m.wb_backlog and m.wb_oldest_age_s / 60 > t.wb_max_age_min:
        alerts.append(f"Ghi trễ kẹt: thông điệp cũ nhất chờ {m.wb_oldest_age_s / 60:.0f} phút")
    if m.wb_dead_new:
        alerts.append(f"Ghi trễ: {m.wb_dead_new} thông điệp mới vào stream :dead")
    if m.backup_age_h is not None and m.backup_age_h > t.backup_max_age_h:
        alerts.append("Sao lưu: chưa có bản thành công" if m.backup_age_h == float("inf")
                      else f"Sao lưu: bản cuối cách đây {m.backup_age_h:.0f} giờ")
    if m.verify_age_h is not None and m.verify_age_h > t.backup_max_age_h:
        alerts.append("Diễn tập khôi phục: chưa thành công lần nào" if m.verify_age_h == float("inf")
                      else f"Diễn tập khôi phục: lần thành công cuối cách đây {m.verify_age_h:.0f} giờ")
    return alerts


def send_email(subject: str, text: str, recipients: list[str], *, client: httpx.Client | None = None,
               smtp_factory=smtplib.SMTP) -> bool:
    """Resend (RESEND_API_KEY) hoặc SMTP (SMTP_HOST). Trả về True khi gửi được."""
    sender = os.getenv("ALERT_EMAIL_FROM") or os.getenv("EMAIL_FROM") or "alerts@localhost"
    key = os.getenv("RESEND_API_KEY", "")
    if key:
        own = client is None
        client = client or httpx.Client(timeout=10)
        try:
            r = client.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {key}"},
                            json={"from": sender, "to": recipients, "subject": subject, "text": text})
            return r.status_code < 300
        except httpx.HTTPError:
            return False
        finally:
            if own:
                client.close()
    host = os.getenv("SMTP_HOST", "")
    if not host:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, ", ".join(recipients), subject
    msg.set_content(text)
    try:
        with smtp_factory(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as smtp:
            if os.getenv("SMTP_STARTTLS", "true").lower() != "false":
                smtp.starttls()
            if os.getenv("SMTP_USER"):
                smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException):
        return False


def format_message(alerts: list[str], env: str) -> str:
    return f"[legal-rag:{env}] Cảnh báo vận hành\n" + "\n".join(f"- {a}" for a in alerts)


def main(argv: list[str] | None = None, *, metrics: Metrics | None = None, ops: OpsMetrics | None = None,
         client: httpx.Client | None = None, smtp_factory=smtplib.SMTP) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window-minutes", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true", help="không gửi Telegram / email")
    ap.add_argument("--no-ops", action="store_true", help="bỏ qua kiểm tra job / thanh toán / ghi trễ / sao lưu")
    args = ap.parse_args(argv)
    if metrics is None:  # metrics/ops truyền vào (test) thì không đọc DB
        dsn = os.getenv("DATABASE_URL", "")
        if not dsn:
            print("thiếu DATABASE_URL", file=sys.stderr)
            return 1
        redis_url = os.getenv("REDIS_URL", "")
        metrics = asyncio.run(collect_metrics(dsn, args.window_minutes, redis_url))
        if ops is None and not args.no_ops:
            ops = asyncio.run(collect_ops(dsn, redis_url, int(os.getenv("ALERT_BILLING_HOURS", "6")),
                                          os.getenv("ALERT_BACKUP_DIR", ""),
                                          os.getenv("WRITE_BEHIND_STREAM", "wb:events")))
    alerts = evaluate(metrics, Thresholds.from_env())
    if ops is not None:
        alerts += evaluate_ops(ops, OpsThresholds.from_env())
    if not alerts:
        print(f"OK: {metrics}")
        return 0
    env = os.getenv("ENV", "dev")
    msg = format_message(alerts, env)
    print(msg)
    if args.dry_run:
        return 2
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", "")
    if token and chat and not send_telegram(msg, token, chat, client):
        print("gửi Telegram thất bại", file=sys.stderr)
    to = [a.strip() for a in os.getenv("ALERT_EMAIL_TO", "").split(",") if a.strip()]
    if to and not send_email(f"[legal-rag:{env}] {len(alerts)} cảnh báo vận hành", msg, to, client=client,
                             smtp_factory=smtp_factory):
        print("gửi email cảnh báo thất bại", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
