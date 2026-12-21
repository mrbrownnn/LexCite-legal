"""Ghi trễ (write-behind) các bản ghi giá trị thấp qua Redis stream, gom lô rồi mới INSERT vào Postgres.

Loại sự kiện:
- `usage`: một dòng usage_events (mỗi câu hỏi). Hạn mức đọc bộ đếm Redis nên không cần dòng này ngay.
- `audit`: một dòng audit_log giá trị thấp (đăng nhập).
- `api_key_used`: cập nhật api_keys.last_used_at (gộp theo khóa, lấy thời điểm mới nhất).
- `web_event`: một dòng web_events (sự kiện ẩn danh của trang công khai, POST /events).

Bảo đảm:
- Ít nhất một lần: worker đọc bằng consumer group (XREADGROUP), chỉ XACK + XDEL sau khi transaction commit.
  Worker chết giữa chừng -> thông điệp nằm trong pending, worker khác (hoặc chính nó sau khi khởi động lại) nhận lại
  bằng XAUTOCLAIM sau WRITE_BEHIND_RECLAIM_MS.
- Không trùng: mỗi sự kiện có `idem` (UUID) ghi vào cột idem_key có chỉ mục duy nhất -> ON CONFLICT DO NOTHING.
- Lô lỗi: thử từng thông điệp; thông điệp hỏng chuyển sang stream `<stream>:dead` để xem sau, không chặn cả hàng.
- Redis lỗi khi enqueue: ghi thẳng vào Postgres (không mất dữ liệu usage).
- Lô bị chặn trên: tối đa WRITE_BEHIND_BATCH thông điệp, đợi tối đa WRITE_BEHIND_INTERVAL_MS.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import socket
import uuid
from datetime import UTC, datetime

from redis.exceptions import ResponseError

from apps.api.metrics import incr_local

log = logging.getLogger(__name__)

GROUP = "writers"
MAXLEN = 1_000_000  # chặn trên kích thước stream (xấp xỉ) phòng worker dừng quá lâu

USAGE_SQL = (
    "INSERT INTO usage_events (org_id, user_id, api_key_id, conversation_id, kind, status, model, input_tokens, "
    "output_tokens, cost_usd, latency_ms, created_at, idem_key) "
    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13) "
    "ON CONFLICT (idem_key) WHERE idem_key IS NOT NULL DO NOTHING")
AUDIT_SQL = ("INSERT INTO audit_log (org_id, user_id, action, detail, ip, created_at, idem_key) "
             "VALUES ($1, $2, $3, $4, $5::inet, $6, $7) ON CONFLICT (idem_key) WHERE idem_key IS NOT NULL DO NOTHING")
WEB_EVENT_SQL = ("INSERT INTO web_events (name, path, locale, props, created_at, idem_key) "
                 "VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT (idem_key) WHERE idem_key IS NOT NULL DO NOTHING")
KEY_USED_SQL = ("UPDATE api_keys SET last_used_at = GREATEST(COALESCE(last_used_at, $2), $2) WHERE id = $1")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _ts(v) -> datetime:
    return datetime.fromisoformat(v) if isinstance(v, str) else (v or datetime.now(UTC))


def usage_event(*, org_id, user_id=None, api_key_id=None, conversation_id=None, kind="question", status="ok",
                model=None, input_tokens=0, output_tokens=0, cost_usd=0.0, latency_ms=0, created_at=None,
                idem: str | None = None) -> dict:
    return {"org_id": str(org_id) if org_id else None, "user_id": str(user_id) if user_id else None,
            "api_key_id": str(api_key_id) if api_key_id else None,
            "conversation_id": str(conversation_id) if conversation_id else None, "kind": kind, "status": status,
            "model": model, "input_tokens": int(input_tokens), "output_tokens": int(output_tokens),
            "cost_usd": float(cost_usd), "latency_ms": int(latency_ms or 0), "created_at": created_at or _now(),
            "idem": idem or str(uuid.uuid4())}


async def apply_events(conn, events: list[tuple[str, dict]]) -> None:
    """Ghi một lô sự kiện trong transaction đã mở (system_tx: bỏ qua RLS)."""
    usage = [e for k, e in events if k == "usage"]
    audits = [e for k, e in events if k == "audit"]
    web = [e for k, e in events if k == "web_event"]
    keys: dict[str, datetime] = {}
    for k, e in events:
        if k == "api_key_used":
            t = _ts(e["at"])
            keys[e["key_id"]] = max(keys.get(e["key_id"], t), t)
    if usage:
        await conn.executemany(USAGE_SQL, [
            (e["org_id"], e.get("user_id"), e.get("api_key_id"), e.get("conversation_id"), e.get("kind", "question"),
             e.get("status", "ok"), e.get("model"), int(e.get("input_tokens", 0)), int(e.get("output_tokens", 0)),
             float(e.get("cost_usd", 0)), e.get("latency_ms"), _ts(e.get("created_at")), e["idem"]) for e in usage])
    if audits:
        await conn.executemany(AUDIT_SQL, [
            (e.get("org_id"), e.get("user_id"), e["action"], e.get("detail") or {}, e.get("ip"),
             _ts(e.get("created_at")), e["idem"]) for e in audits])
    if web:
        await conn.executemany(WEB_EVENT_SQL, [
            (e["name"], e.get("path") or "", e.get("locale") or "", e.get("props") or {}, _ts(e.get("created_at")),
             e["idem"]) for e in web])
    if keys:
        await conn.executemany(KEY_USED_SQL, list(keys.items()))


class WriteBehind:
    def __init__(self, redis, db, *, stream: str = "wb:events", batch: int = 200, interval_ms: int = 1000,
                 reclaim_ms: int = 30_000, enabled: bool = True):
        self.redis, self.db = redis, db
        self.stream, self.dead = stream, f"{stream}:dead"
        self.batch, self.interval_ms, self.reclaim_ms = batch, interval_ms, reclaim_ms
        self.enabled = enabled
        self.consumer = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._task: asyncio.Task | None = None
        self._stopping = False

    # ------------------------------------------------------------------ phía ghi
    async def enqueue(self, kind: str, event: dict) -> None:
        event.setdefault("idem", str(uuid.uuid4()))
        if self.enabled:
            try:
                await self.redis.xadd(self.stream, {"k": kind, "d": json.dumps(event, default=str)},
                                      maxlen=MAXLEN, approximate=True)
                return
            except Exception as exc:  # noqa: BLE001 - Redis lỗi: ghi thẳng
                incr_local("writebehind_direct")
                log.warning("write-behind: Redis lỗi (%s), ghi thẳng vào Postgres", exc)
        async with self.db.system_tx() as conn:
            await apply_events(conn, [(kind, event)])

    async def usage(self, **kw) -> None:
        await self.enqueue("usage", usage_event(**kw))

    async def audit(self, action: str, *, user_id=None, org_id=None, ip: str | None = None, **detail) -> None:
        await self.enqueue("audit", {"action": action, "user_id": str(user_id) if user_id else None,
                                     "org_id": str(org_id) if org_id else None, "ip": ip, "detail": detail,
                                     "created_at": _now()})

    async def web_event(self, name: str, *, path: str = "", locale: str = "", props: dict | None = None) -> None:
        await self.enqueue("web_event", {"name": name, "path": path, "locale": locale, "props": props or {},
                                         "created_at": _now()})

    async def api_key_used(self, key_id) -> None:
        await self.enqueue("api_key_used", {"key_id": str(key_id), "at": _now()})

    # ------------------------------------------------------------------ worker
    async def ensure_group(self) -> None:
        try:
            await self.redis.xgroup_create(self.stream, GROUP, id="0", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def _flush(self, msgs: list) -> int:
        if not msgs:
            return 0
        parsed, bad = [], []
        for mid, fields in msgs:
            try:
                parsed.append((mid, fields["k"], json.loads(fields["d"])))
            except (KeyError, TypeError, ValueError):
                bad.append((mid, fields))
        try:
            async with self.db.system_tx() as conn:
                await apply_events(conn, [(k, e) for _, k, e in parsed])
            done = [mid for mid, _, _ in parsed]
        except Exception as exc:  # noqa: BLE001 - lô lỗi: thử từng thông điệp để tách thông điệp hỏng
            log.warning("write-behind: lô %d thông điệp lỗi (%s), thử từng cái", len(parsed), exc)
            done = []
            for mid, k, e in parsed:
                try:
                    async with self.db.system_tx() as conn:
                        await apply_events(conn, [(k, e)])
                    done.append(mid)
                except Exception as one:
                    if _is_db_down(one):
                        raise  # DB không truy cập được: để lại pending, XAUTOCLAIM nhận lại sau
                    bad.append((mid, {"k": k, "d": json.dumps(e, default=str), "err": str(one)[:500]}))
        for mid, fields in bad:
            await self.redis.xadd(self.dead, {k: str(v) for k, v in fields.items()}, maxlen=100_000, approximate=True)
            done.append(mid)
            incr_local("writebehind_dead")
        if done:
            await self.redis.xack(self.stream, GROUP, *done)
            await self.redis.xdel(self.stream, *done)
            incr_local("writebehind_flushed", len(done))
        return len(done)

    async def step(self, block_ms: int | None = None) -> int:
        """Một vòng: nhận lại thông điệp treo quá lâu, rồi đọc thông điệp mới. Trả về số thông điệp đã ghi."""
        n = 0
        claimed = await self.redis.xautoclaim(self.stream, GROUP, self.consumer, min_idle_time=self.reclaim_ms,
                                              start_id="0-0", count=self.batch)
        if claimed and claimed[1]:
            n += await self._flush([m for m in claimed[1] if m and m[1]])
        resp = await self.redis.xreadgroup(GROUP, self.consumer, {self.stream: ">"}, count=self.batch,
                                           block=block_ms)
        for _, msgs in resp or []:
            n += await self._flush(msgs)
        return n

    async def run(self) -> None:
        backoff = 1.0
        while not self._stopping:
            try:
                await self.ensure_group()
                while not self._stopping:
                    await self.step(block_ms=self.interval_ms)
                    backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - Redis/DB lỗi: đợi rồi thử lại (thông điệp vẫn pending)
                log.warning("write-behind worker lỗi: %s; thử lại sau %.0f giây", exc, backoff)
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2)

    def start(self) -> None:
        if self.enabled and self._task is None:
            self._task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        """Dừng worker rồi ghi nốt phần còn lại (best effort)."""
        self._stopping = True
        if self._task is not None:
            # Đợi vòng đang chạy kết thúc tự nhiên: hủy giữa lúc đang ghi một lô sẽ để thông điệp treo (pending)
            # dưới tên consumer đã chết, phải chờ reclaim_ms mới có replica nhận lại.
            done, _ = await asyncio.wait({self._task}, timeout=self.interval_ms / 1000 + 5)
            if not done:
                self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None
        if self.enabled:
            try:
                await self.drain(timeout=5)
            except Exception as exc:  # noqa: BLE001
                log.warning("write-behind: chưa ghi hết khi dừng (%s); replica khác sẽ nhận lại", exc)

    async def drain(self, timeout: float = 10.0) -> None:
        """Ghi hết thông điệp đang có (dùng khi dừng và trong test)."""
        await self.ensure_group()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            await self.step(block_ms=None)
            if not await self.redis.xlen(self.stream):
                return
            # Thông điệp đang thuộc consumer khác (ví dụ worker nền): đợi nó xử lý xong
            await asyncio.sleep(0.05)
        raise TimeoutError("write-behind: còn thông điệp chưa ghi")


def _is_db_down(exc: BaseException) -> bool:
    import asyncpg

    return isinstance(exc, (OSError, asyncio.TimeoutError, asyncpg.exceptions.ConnectionDoesNotExistError,
                            asyncpg.exceptions.CannotConnectNowError, asyncpg.exceptions.TooManyConnectionsError,
                            asyncpg.exceptions.InterfaceError))
