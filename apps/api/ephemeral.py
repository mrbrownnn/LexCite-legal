"""Lưu trữ tạm trong Redis cho khách dùng thử và tài khoản chưa xác minh email (không ghi Postgres).

Chủ sở hữu (owner): `g:<guest_id>` (khách, token ký HMAC, không có dòng DB) hoặc `u:<user_id>` (chưa xác minh).
Khóa Redis, cùng TTL EPHEMERAL_TTL_SECONDS (làm mới mỗi lần ghi):
- `eph:<owner>:convs`     ZSET id hội thoại -> thời điểm cập nhật
- `eph:<owner>:c:<id>`    JSON hội thoại {id, title, state, created_at, updated_at, messages[]}
- `eph:<owner>:usage`     LIST sự kiện usage (JSON) — ghi vào usage_events khi chuyển sang Postgres

Chuyển sang Postgres (`migrate_to_db`): khi xác minh email, khi khách đăng ký/đăng nhập rồi nhận lại hội thoại, hoặc
lười (request đầu tiên sau khi đã xác minh). Một transaction, giữ nguyên id hội thoại/tin nhắn (URL /chat/<id> vẫn
đúng), ON CONFLICT DO NOTHING nên chạy lại an toàn; chỉ xóa khóa Redis sau khi commit.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
import uuid
from datetime import UTC, datetime

from apps.api.errors import ApiError
from apps.api.middleware.quota import day_key, next_reset
from apps.api.writebehind import apply_events

log = logging.getLogger(__name__)

def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _dt(v) -> datetime:
    return datetime.fromisoformat(v) if isinstance(v, str) else v


class EphemeralStore:
    def __init__(self, redis, settings):
        self.redis, self.s = redis, settings

    @property
    def ttl(self) -> int:
        return int(self.s.EPHEMERAL_TTL_SECONDS)

    @staticmethod
    def k_index(owner: str) -> str:
        return f"eph:{owner}:convs"

    @staticmethod
    def k_conv(owner: str, cid: str) -> str:
        return f"eph:{owner}:c:{cid}"

    @staticmethod
    def k_usage(owner: str) -> str:
        return f"eph:{owner}:usage"

    async def exists(self, owner: str) -> bool:
        return bool(await self.redis.exists(self.k_index(owner), self.k_usage(owner)))

    async def ids(self, owner: str) -> list[str]:
        return list(await self.redis.zrevrange(self.k_index(owner), 0, -1))

    async def list(self, owner: str) -> list[dict]:
        out = []
        for cid in await self.ids(owner):
            c = await self.get(owner, cid)
            if c is None:
                await self.redis.zrem(self.k_index(owner), cid)
                continue
            out.append({"id": c["id"], "title": c["title"], "updated_at": c["updated_at"]})
        return out

    async def get(self, owner: str, cid: str) -> dict | None:
        raw = await self.redis.get(self.k_conv(owner, str(cid)))
        return json.loads(raw) if raw else None

    async def create(self, owner: str, title: str | None, default_title: str) -> dict:
        if await self.redis.zcard(self.k_index(owner)) >= self.s.EPHEMERAL_MAX_CONVERSATIONS:
            raise ApiError(409, "conversation_limit", "err.ephemeralConversationLimit",
                           params={"max": self.s.EPHEMERAL_MAX_CONVERSATIONS},
                           limit=self.s.EPHEMERAL_MAX_CONVERSATIONS)
        ts = now_iso()
        conv = {"id": str(uuid.uuid4()), "title": (title or "").strip()[:200] or default_title, "state": None,
                "lang": None, "created_at": ts, "updated_at": ts, "messages": []}
        await self.save(owner, conv)
        return conv

    async def save(self, owner: str, conv: dict) -> None:
        conv["updated_at"] = now_iso()
        raw = json.dumps(conv, ensure_ascii=False, default=str)
        if len(raw.encode()) > self.s.EPHEMERAL_MAX_BYTES:
            # bỏ tin nhắn đã bị thay thế (sửa câu hỏi / tạo lại) trước khi từ chối
            conv["messages"] = [m for m in conv["messages"] if not m.get("superseded")]
            raw = json.dumps(conv, ensure_ascii=False, default=str)
        pipe = self.redis.pipeline()
        pipe.set(self.k_conv(owner, conv["id"]), raw, ex=self.ttl)
        pipe.zadd(self.k_index(owner), {conv["id"]: time.time()})
        pipe.expire(self.k_index(owner), self.ttl)
        await pipe.execute()

    def check_room(self, conv: dict) -> None:
        """Gọi trước khi thêm một lượt hỏi-đáp."""
        active = [m for m in conv["messages"] if not m.get("superseded")]
        size = len(json.dumps(conv, ensure_ascii=False, default=str).encode())
        if len(active) + 2 > self.s.EPHEMERAL_MAX_MESSAGES or size > self.s.EPHEMERAL_MAX_BYTES:
            raise ApiError(409, "conversation_full", "err.ephemeralConversationFull")

    async def delete(self, owner: str, cid: str) -> bool:
        pipe = self.redis.pipeline()
        pipe.delete(self.k_conv(owner, cid))
        pipe.zrem(self.k_index(owner), cid)
        n, _ = await pipe.execute()
        return bool(n)

    async def add_usage(self, owner: str, event: dict) -> None:
        pipe = self.redis.pipeline()
        pipe.rpush(self.k_usage(owner), json.dumps(event, default=str))
        pipe.ltrim(self.k_usage(owner), -1000, -1)
        pipe.expire(self.k_usage(owner), self.ttl)
        await pipe.execute()

    async def purge(self, owner: str) -> None:
        keys = [self.k_index(owner), self.k_usage(owner)] + [self.k_conv(owner, c) for c in await self.ids(owner)]
        await self.redis.delete(*keys)

    async def move(self, src: str, dst: str) -> list[str]:
        """Chuyển toàn bộ dữ liệu của `src` sang `dst` (khách -> tài khoản chưa xác minh)."""
        moved = []
        for cid in await self.ids(src):
            conv = await self.get(src, cid)
            if conv is None:
                continue
            await self.save(dst, conv)
            moved.append(cid)
        for raw in await self.redis.lrange(self.k_usage(src), 0, -1):
            await self.add_usage(dst, json.loads(raw))
        await self.purge(src)
        return moved


MIGRATE_WAIT_SECONDS = 10.0


async def _wait_unlocked(redis, lock: str, timeout: float = MIGRATE_WAIT_SECONDS) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and await redis.exists(lock):
        await asyncio.sleep(0.05)


async def migrate_to_db(st, owner: str, user_id, org_id) -> list[str]:
    """Ghi hội thoại + tin nhắn + usage của `owner` vào Postgres (một transaction, idempotent) rồi xóa khóa Redis."""
    store: EphemeralStore = st.ephemeral
    lock = f"eph:{owner}:migrating"
    token = secrets.token_hex(8)
    if not await st.redis.set(lock, token, nx=True, ex=60):
        # Request song song đang chuyển: đợi nó commit xong rồi mới trả về, để request này đọc Postgres thấy dữ liệu
        # (không thì GET /conversations/<id> chạy cùng lúc với GET /conversations trả 404).
        await _wait_unlocked(st.redis, lock)
        return []
    try:
        cids = await store.ids(owner)
        convs = [c for c in [await store.get(owner, cid) for cid in cids] if c is not None]
        usage = [json.loads(x) for x in await st.redis.lrange(store.k_usage(owner), 0, -1)]
        if not convs and not usage:
            await store.purge(owner)
            return []
        async with st.db.tenant_tx(org_id) as conn:
            for c in convs:
                await conn.execute(
                    "INSERT INTO conversations (id, org_id, user_id, title, state, lang, created_at, updated_at) "
                    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8) ON CONFLICT (id) DO NOTHING",
                    c["id"], org_id, user_id, c["title"], c.get("state"), c.get("lang") or "vi",
                    _dt(c["created_at"]), _dt(c["updated_at"]))
                if c["messages"]:
                    await conn.executemany(
                        "INSERT INTO messages (id, conversation_id, org_id, role, content, payload, lang, superseded, "
                        "created_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) ON CONFLICT (id) DO NOTHING",
                        [(m["id"], c["id"], org_id, m["role"], m["content"], m.get("payload"), m.get("lang"),
                          bool(m.get("superseded")), _dt(m["created_at"])) for m in c["messages"]])
            events = []
            for e in usage:
                e = dict(e, org_id=str(org_id), user_id=str(user_id))
                if e.get("conversation_id") and e["conversation_id"] not in cids:
                    e["conversation_id"] = None
                events.append(("usage", e))
            await apply_events(conn, events)
        await store.purge(owner)
        log.info("đã chuyển %d hội thoại tạm (%s) vào Postgres", len(convs), owner.split(":")[0])
        return [c["id"] for c in convs]
    finally:
        if await st.redis.get(lock) == token:
            await st.redis.delete(lock)


async def is_verified(st, user_id) -> bool:
    if st.local_cache.get(f"verified:{user_id}"):
        return True
    async with st.db.tx() as conn:
        ok = bool(await conn.fetchval("SELECT email_verified_at IS NOT NULL FROM users WHERE id = $1", user_id))
    if ok:  # chỉ nhớ trạng thái đã xác minh (không đổi ngược lại)
        st.local_cache.set(f"verified:{user_id}", True, ttl=3600)
    return ok


async def ephemeral_owner(request, auth) -> str | None:
    """`u:<id>` nếu người dùng chưa xác minh email (dữ liệu hội thoại chỉ ở Redis), None nếu dùng Postgres.

    Người dùng vừa xác minh mà còn dữ liệu tạm: chuyển vào Postgres ngay tại đây (lười, idempotent).
    """
    st = request.app.state
    if not st.settings.UNVERIFIED_EPHEMERAL or auth.is_api_key or not auth.user_id:
        return None
    cached = st.local_cache.get(f"verified:{auth.user_id}")
    if await is_verified(st, auth.user_id):
        owner = f"u:{auth.user_id}"
        if not cached and await st.ephemeral.exists(owner):
            await migrate_to_db(st, owner, auth.user_id, auth.org_id)
        return None
    return f"u:{auth.user_id}"


# ---------------------------------------------------------------------- khách dùng thử
GUEST_PREFIX = "g1"


def issue_guest_token(st) -> tuple[str, str, int]:
    gid = uuid.uuid4().hex
    exp = int(time.time()) + int(st.settings.GUEST_TOKEN_TTL_SECONDS)
    return st.signer.sign("guest", f"{GUEST_PREFIX}:{gid}:{exp}"), gid, exp


def parse_guest_token(st, token: str | None, *, allow_expired: bool = False) -> str | None:
    payload = st.signer.verify("guest", (token or "")[:200])
    if payload is None:
        return None
    try:
        prefix, gid, exp = payload.split(":")
        if prefix != GUEST_PREFIX or (not allow_expired and int(exp) < time.time()):
            return None
    except ValueError:
        return None
    return gid


class GuestQuota:
    """N câu hỏi mỗi ngày (giờ VN) cho mỗi IP và mỗi token khách — tạo token mới không làm mới lượt."""

    def __init__(self, redis, settings):
        self.redis, self.s = redis, settings

    def _keys(self, ipb: str, gid: str) -> list[str]:
        d = day_key()
        return [f"gq:ip:{ipb}:{d}", f"gq:tok:{gid}:{d}"]

    async def used(self, ipb: str, gid: str) -> int:
        vals = await self.redis.mget(self._keys(ipb, gid))
        return max(int(v or 0) for v in vals)

    async def remaining(self, ipb: str, gid: str) -> int:
        return max(0, self.s.GUEST_QUESTIONS_PER_DAY - await self.used(ipb, gid))

    async def consume(self, ipb: str, gid: str) -> None:
        keys = self._keys(ipb, gid)
        pipe = self.redis.pipeline()
        for k in keys:
            pipe.incr(k)
            pipe.expire(k, 60 * 60 * 48)
        res = await pipe.execute()
        limit = self.s.GUEST_QUESTIONS_PER_DAY
        if max(res[0], res[2]) > limit:
            await self.refund(ipb, gid)
            raise ApiError(429, "quota_exceeded", "err.guestQuotaExceeded", params={"limit": limit},
                           limit=limit, reset_at=next_reset().astimezone(UTC).isoformat(), signup=True)

    async def refund(self, ipb: str, gid: str) -> None:
        pipe = self.redis.pipeline()
        for k in self._keys(ipb, gid):
            pipe.decr(k)
        await pipe.execute()


async def claim_guest(st, token: str, user_id, org_id) -> list[str]:
    """Gắn dữ liệu của khách vào tài khoản: đã xác minh -> Postgres; chưa -> Redis của tài khoản."""
    gid = parse_guest_token(st, token, allow_expired=True)
    if gid is None:
        raise ApiError(400, "invalid_guest_token", "err.guestTokenInvalid")
    claimed_by = await st.redis.get(f"guest:claimed:{gid}")
    if claimed_by and claimed_by != str(user_id):
        raise ApiError(409, "guest_claimed", "err.guestClaimedOther")
    await st.redis.set(f"guest:claimed:{gid}", str(user_id), ex=int(st.settings.GUEST_TOKEN_TTL_SECONDS) + 3600)
    src = f"g:{gid}"
    if st.settings.UNVERIFIED_EPHEMERAL and not await is_verified(st, user_id):
        return await st.ephemeral.move(src, f"u:{user_id}")
    return await migrate_to_db(st, src, user_id, org_id)
