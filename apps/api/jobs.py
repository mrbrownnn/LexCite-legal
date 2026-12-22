"""Job định kỳ. Chạy hằng ngày (cron / scheduler):

    python -m apps.api.jobs daily      # hằng ngày
    python -m apps.api.jobs billing    # mỗi 5 phút: đối soát đơn PayOS/VNPay còn chờ + phát hành hóa đơn điện tử

- Gói trả trước (PayOS/VNPay): email nhắc gia hạn D-7, D-1, khi hết kỳ; hết kỳ -> ân hạn (past_due); quá ân hạn
  -> hạ về Free.
- Hết thời gian ân hạn thanh toán -> hạ về Free (không xóa dữ liệu).
- Gói đặt thủ công (quản trị viên) hết hạn -> hạ về Free.
- Xóa hội thoại cũ hơn history_days của gói.
- Điều khoản đang theo dõi đã bị sửa đổi / có phiên bản mới -> gửi email, đánh dấu notified_at.
- Xóa rag_traces cũ hơn RAG_TRACE_RETENTION_DAYS (30 ngày).
- Xóa web_events (sự kiện ẩn danh trang công khai) cũ hơn WEB_EVENT_RETENTION_DAYS (180 ngày).

Thời gian chạy ghi vào Redis (`metrics:jobs`) để /metrics của API phơi ra job_last_success_timestamp_seconds.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import time
from pathlib import Path

from apps.api.audit import audit
from apps.api.billing.einvoice import process_invoices
from apps.api.billing.orders import reconcile
from apps.api.billing.prepaid import expire_prepaid, renewal_reminders
from apps.api.billing.subscriptions import downgrade_to_free
from apps.api.db import Database
from apps.api.email import make_email_sender
from apps.api.i18n import catalog, tr
from apps.api.metrics import record_job_run
from apps.api.rag_traces import purge as purge_rag_traces
from apps.api.routes.watches import provision_info
from apps.api.settings import Settings, get_settings

log = logging.getLogger("jobs")

PLAN_OF_ORG = ("COALESCE((SELECT CASE WHEN s.status = 'canceled' OR (s.status = 'past_due' AND s.grace_until < now()) "
               "THEN 'free' ELSE s.plan_id END FROM subscriptions s WHERE s.org_id = c.org_id), 'free')")


async def expire_grace(db: Database) -> int:
    async with db.system_tx() as conn:
        rows = await conn.fetch("SELECT org_id FROM subscriptions WHERE status = 'past_due' AND grace_until < now()")
        for r in rows:
            await downgrade_to_free(conn, r["org_id"], reason="grace_expired")
    return len(rows)


async def expire_manual(db: Database) -> int:
    async with db.system_tx() as conn:
        rows = await conn.fetch("SELECT org_id FROM subscriptions WHERE provider = 'manual' AND plan_id <> 'free' "
                                "AND current_period_end < now()")
        for r in rows:
            await downgrade_to_free(conn, r["org_id"], reason="manual_expired")
    return len(rows)


async def purge_web_events(db: Database, days: int) -> int:
    """Xóa sự kiện ẩn danh của trang công khai cũ hơn `days` ngày."""
    async with db.system_tx() as conn:
        res = await conn.execute("DELETE FROM web_events WHERE created_at < now() - make_interval(days => $1)", days)
    return int(res.split()[-1])


async def purge_history(db: Database) -> int:
    total = 0
    async with db.system_tx() as conn:
        plans = await conn.fetch("SELECT plan_id, value FROM plan_entitlements WHERE key = 'history_days'")
        for p in plans:
            if p["value"] is None:
                continue
            rows = await conn.fetch(
                f"DELETE FROM conversations c WHERE c.updated_at < now() - make_interval(days => $2) "
                f"AND {PLAN_OF_ORG} = $1 RETURNING c.org_id", p["plan_id"], int(p["value"]))
            by_org: dict = {}
            for r in rows:
                by_org[r["org_id"]] = by_org.get(r["org_id"], 0) + 1
            for org_id, n in by_org.items():
                await audit(conn, "data_deletion", org_id=org_id, kind="conversation_retention", count=n,
                            history_days=int(p["value"]))
            total += len(rows)
    return total


async def notify_watches(db: Database, corpus, email, web_url: str) -> int:
    sent = 0
    async with db.system_tx() as conn:
        rows = await conn.fetch("SELECT w.user_id, w.org_id, w.provision_id, w.created_at, w.baseline, u.email, u.locale "
                                "FROM provision_watches w JOIN users u ON u.id = w.user_id WHERE w.notified_at IS NULL")
        by_user: dict = {}
        for r in rows:
            # Chỉ thay đổi sau khi bắt đầu theo dõi (so dấu vân tay lúc tạo, hoặc ngày tạo với theo dõi cũ).
            info = provision_info(corpus, r["provision_id"], baseline=r["baseline"], since=r["created_at"])
            if info and info[1]:
                by_user.setdefault((r["user_id"], r["email"], r["locale"]), []).append((r["provision_id"], info[0]))
        for (user_id, addr, loc), items in by_user.items():
            lines = "\n".join(f"- {cit}" for _, cit in items)
            await email.send(addr, tr("email.watch.subject", loc),
                             tr("email.watch.body", loc, items=lines, link=f"{web_url}/account/watches"))
            await conn.execute("UPDATE provision_watches SET notified_at = now() WHERE user_id = $1 "
                               "AND provision_id = ANY($2::text[])", user_id, [p for p, _ in items])
            sent += 1
    return sent


async def load_public_corpus(settings: Settings):
    """Kho văn bản công khai cho job: từ Postgres khi CORPUS_SOURCE=postgres (production), ngược lại từ CORPUS_PATH."""
    from core.corpus import Corpus

    if settings.CORPUS_SOURCE == "postgres":
        from core.store.postgres import create_pool, load_corpus_from_postgres

        pool = await create_pool(settings.DATABASE_URL, min_size=1, max_size=1)
        try:
            return await load_corpus_from_postgres(pool)
        finally:
            await pool.close()
    path = Path(settings.CORPUS_PATH)
    return Corpus.load(path) if path.exists() else Corpus()


async def daily(db: Database, settings: Settings, email=None, corpus=None) -> dict:
    if corpus is None:
        corpus = await load_public_corpus(settings)
        if not corpus.docs:
            log.warning("kho văn bản rỗng (CORPUS_SOURCE=%s): không gửi được email điều khoản theo dõi",
                        settings.CORPUS_SOURCE)
    email = email or make_email_sender(settings)
    try:
        await catalog.load(db)   # bản dịch quản trị viên đã sửa (email theo ngôn ngữ người dùng)
    except Exception as exc:  # noqa: BLE001
        log.warning("không nạp được bản dịch, dùng seed: %s", exc)
    out = {"renewal_emails": await renewal_reminders(db, email, settings.WEB_URL),
           "prepaid": await expire_prepaid(db),
           "grace_expired": await expire_grace(db), "manual_expired": await expire_manual(db),
           "conversations_purged": await purge_history(db),
           "watch_emails": await notify_watches(db, corpus, email, settings.WEB_URL),
           "rag_traces_purged": await purge_rag_traces(db, settings.RAG_TRACE_RETENTION_DAYS),
           "web_events_purged": await purge_web_events(db, settings.WEB_EVENT_RETENTION_DAYS)}
    log.info("daily: %s", out)
    return out


async def billing(db: Database, settings: Settings, email=None, signer=None) -> dict:
    email = email or make_email_sender(settings)
    try:
        await catalog.load(db)
    except Exception as exc:  # noqa: BLE001
        log.warning("không nạp được bản dịch, dùng seed: %s", exc)
    out = {"reconcile": await reconcile(db, settings),
           "invoices": await process_invoices(db, settings, email_sender=email, signer=signer)}
    log.info("billing: %s", out)
    return out


def _signer(settings: Settings):
    from apps.api.auth.jwt import KeyStore
    from apps.api.signing import Signer

    return Signer.from_settings(settings, KeyStore.load(settings.JWT_KEYS_DIR, generate_if_missing=False))


async def _main(cmd: str) -> None:
    settings = get_settings()
    settings.check_runtime()
    db = Database(settings.DATABASE_URL, max_size=2)
    await db.connect()
    redis = None
    t0, ok = time.perf_counter(), False
    try:
        if cmd not in ("daily", "billing"):
            raise SystemExit(f"lệnh không hợp lệ: {cmd} (dùng: daily | billing)")
        import redis.asyncio as aioredis

        redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        if cmd == "daily":
            print(await daily(db, settings))
        else:
            signer = _signer(settings) if settings.EINVOICE_PROVIDER == "mock" else None
            print(await billing(db, settings, signer=signer))
        ok = True
    finally:
        if redis is not None:
            await record_job_run(redis, f"jobs_{cmd}", time.perf_counter() - t0, ok)
            await redis.aclose()
        await db.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(_main(sys.argv[1] if len(sys.argv) > 1 else "daily"))


if __name__ == "__main__":
    main()
