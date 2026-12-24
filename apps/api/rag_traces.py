"""Ghi `rag_traces`: vòng phản hồi chất lượng AI (xem db/migrations/005_rag_traces.sql).

Lấy mẫu: 100% khi lỗi / no_basis / bị từ chối / LLM sự cố / bị chặn / kiểm chứng không đạt; còn lại theo
RAG_TRACE_SAMPLE_RATE (mặc định 10%). Câu trả lời không được lấy mẫu vẫn được giữ tạm trong Redis 24 giờ
(`ragtrace:pending:<message_id>`): nếu người dùng bấm 👎 thì dòng được ghi lại (lý do "feedback").
Không bao giờ lưu nguyên văn câu hỏi/câu trả lời ở đây — chỉ hash + độ dài.
"""
from __future__ import annotations

import json
import logging
import random
from collections.abc import Callable

from apps.api.metrics import RAG_TRACES_SAVED
from core.security import BLOCKED_STATUS
from core.telemetry import content_hash

log = logging.getLogger(__name__)

ALWAYS_STATUSES = frozenset({"error", "no_basis", "refused", "llm_unavailable", BLOCKED_STATUS, "partially_verified"})
SKIP_STATUSES = frozenset({"greeting", "out_of_scope"})
PENDING_TTL = 24 * 3600
MAX_RETRIEVED = 20


def pending_key(message_id) -> str:
    return f"ragtrace:pending:{message_id}"


def sample_decision(status: str, rate: float, rnd: Callable[[], float] = random.random, *,
                    verification_failed: bool = False) -> tuple[bool, str, float]:
    """(ghi?, lý do, trọng số). Trọng số = 1/rate cho mẫu ngẫu nhiên để thống kê không lệch.

    Câu trả lời còn câu không đạt kiểm chứng luôn được ghi, kể cả status "regenerated" (fallback được nhận nhưng vẫn
    còn câu lỗi): nếu lấy mẫu 10% thì một dòng mang trọng số 10 và làm tỷ lệ lỗi kiểm chứng dao động rất mạnh."""
    if status in ALWAYS_STATUSES:
        return True, f"always:{status}", 1.0
    if verification_failed and status not in SKIP_STATUSES:
        return True, "always:verification_failed", 1.0
    if status in SKIP_STATUSES:
        return False, "skipped", 0.0
    if rate >= 1 or (rate > 0 and rnd() < rate):
        return True, "random", 1.0 / min(1.0, rate)
    return False, "unsampled", 0.0


def build_row(final: dict | None, *, status: str, org_id, user_id=None, conversation_id=None, message_id=None,
              question: str = "", source: str = "chat", obs: dict | None = None) -> dict:
    final = final or {}
    obs = obs or final.get("obs") or {}
    usage = final.get("usage") or []
    ver = final.get("verification")
    verification = None
    if ver is not None:
        verification = {"fail_ratio": ver.get("fail_ratio", 0), "failed": len(ver.get("failed") or []),
                        "cited": len(final.get("cited") or []), "checked": ver.get("checked"),
                        "support_unchecked": ver.get("support_unchecked", 0)}
    return {
        "org_id": str(org_id), "user_id": str(user_id) if user_id else None,
        "conversation_id": str(conversation_id) if conversation_id else None,
        "message_id": str(message_id) if message_id else None,
        "trace_id": obs.get("trace_id") or final.get("trace_id"), "source": source, "status": status,
        "lang": final.get("lang"), "model": obs.get("model"),
        "cost_usd": float(final.get("cost_usd") or 0),
        "latency_ms": int(final.get("latency_ms") or 0) or None,
        "ttft_ms": int(obs["ttft_ms"]) if obs.get("ttft_ms") is not None else None,
        "input_tokens": sum(int(u.get("input_tokens", 0)) + int(u.get("cache_read_tokens", 0)) for u in usage),
        "output_tokens": sum(int(u.get("output_tokens", 0)) for u in usage),
        "top_score": obs.get("top_score"), "cached": bool(obs.get("cached")), "fallback": obs.get("fallback"),
        "provider_failover": bool(obs.get("provider_failover")),
        "stage_ms": obs.get("stage_ms") or {}, "retrieved": (obs.get("retrieved") or [])[:MAX_RETRIEVED],
        "verification": verification,
        "question_sha256": content_hash(question) if question else None,
        "question_len": len(question) if question else None,
    }


_COLS = ("org_id", "user_id", "conversation_id", "message_id", "trace_id", "source", "status", "lang",
         "sample_reason", "sample_weight", "model", "cost_usd", "latency_ms", "ttft_ms", "input_tokens",
         "output_tokens", "top_score", "cached", "fallback", "provider_failover", "stage_ms", "retrieved",
         "verification", "question_sha256", "question_len", "feedback")


async def insert_row(db, row: dict) -> str:
    vals = [row.get(c) for c in _COLS]  # jsonb: codec của apps/api/db.py tự mã hóa dict/list
    placeholders = ", ".join(f"${i}" for i in range(1, len(_COLS) + 1))
    async with db.tenant_tx(row["org_id"]) as conn:
        tid = await conn.fetchval(f"INSERT INTO rag_traces ({', '.join(_COLS)}) VALUES ({placeholders}) RETURNING id",
                                  *vals)
    RAG_TRACES_SAVED.labels(row["sample_reason"].split(":")[0]).inc()
    return str(tid)


async def save(st, row: dict, *, rnd: Callable[[], float] = random.random) -> str | None:
    """Lấy mẫu rồi ghi. Không bao giờ làm hỏng luồng trả lời (lỗi chỉ ghi log)."""
    try:
        failed = bool((row.get("verification") or {}).get("failed"))
        keep, reason, weight = sample_decision(row["status"], st.settings.RAG_TRACE_SAMPLE_RATE, rnd,
                                               verification_failed=failed)
        if keep:
            return await insert_row(st.db, row | {"sample_reason": reason, "sample_weight": weight})
        if reason == "unsampled" and row.get("message_id") and getattr(st, "redis", None) is not None:
            await st.redis.set(pending_key(row["message_id"]), json.dumps(row, default=str), ex=PENDING_TTL)
    except Exception as exc:  # noqa: BLE001
        log.warning("không ghi được rag_traces: %s", exc)
    return None


async def on_feedback(st, org_id, message_id, value: int) -> None:
    """Cập nhật feedback cho dòng đã có; 👎 cho câu trả lời chưa được lấy mẫu -> ghi từ bản tạm trong Redis."""
    try:
        async with st.db.tenant_tx(org_id) as conn:
            n = await conn.fetchval("WITH u AS (UPDATE rag_traces SET feedback = $2 WHERE message_id = $1 "
                                    "RETURNING 1) SELECT count(*) FROM u", message_id, value)
        if n or value != -1 or getattr(st, "redis", None) is None:
            return
        raw = await st.redis.get(pending_key(message_id))
        if not raw:
            return
        row = json.loads(raw)
        if str(row.get("org_id")) != str(org_id):
            return
        await insert_row(st.db, row | {"sample_reason": "feedback", "sample_weight": 1.0, "feedback": value})
        await st.redis.delete(pending_key(message_id))
    except Exception as exc:  # noqa: BLE001
        log.warning("không cập nhật được rag_traces theo phản hồi: %s", exc)


async def purge(db, days: int) -> int:
    async with db.system_tx() as conn:
        n = await conn.fetchval("WITH d AS (DELETE FROM rag_traces WHERE created_at < now() - make_interval(days => $1) "
                                "RETURNING 1) SELECT count(*) FROM d", days)
    return int(n or 0)
