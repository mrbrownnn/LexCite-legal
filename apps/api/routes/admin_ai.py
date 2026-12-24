"""Trang quản trị khối AI (is_admin + 2FA): chi phí, độ trễ từng bước, trạng thái, kiểm chứng, câu trả lời điểm thấp.

Chi phí và tỷ lệ trạng thái đọc từ usage_events (mọi câu hỏi). Độ trễ từng bước, kiểm chứng, fallback đọc từ
rag_traces (lấy mẫu; tỷ lệ tính có trọng số sample_weight để không lệch về phía lỗi luôn được ghi 100%).

verification_failure_rate: tỷ lệ câu trả lời (có kiểm chứng) mà bản cuối còn >= 1 câu không đạt.
fallback_rate: tỷ lệ câu trả lời đã gọi model dự phòng (bản nháp đầu fail_ratio > max_fail_ratio), mọi kết quả.
Định nghĩa đầy đủ và vì sao khác status_mix: docs/api.md, mục quản trị AI.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from apps.api.deps import require_admin
from apps.api.errors import not_found

router = APIRouter(prefix="/admin/ai", tags=["admin"], dependencies=[Depends(require_admin)])

VN_DAY = "(created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"
ANSWERED = ("ok", "partially_verified", "regenerated", "no_basis")
TRACE_COLS = ("id, created_at, status, source, lang, model, cost_usd, latency_ms, ttft_ms, top_score, cached, "
              "fallback, provider_failover, sample_reason, feedback, trace_id")


def _f(v) -> float | None:
    return None if v is None else round(float(v), 6)


def _trace_brief(r) -> dict:
    return {"id": str(r["id"]), "created_at": r["created_at"], "status": r["status"], "source": r["source"],
            "lang": r["lang"], "model": r["model"], "cost_usd": _f(r["cost_usd"]), "latency_ms": r["latency_ms"],
            "ttft_ms": r["ttft_ms"], "top_score": _f(r["top_score"]), "cached": r["cached"],
            "fallback": r["fallback"], "provider_failover": r["provider_failover"],
            "sample_reason": r["sample_reason"], "feedback": r["feedback"], "trace_id": r["trace_id"]}


@router.get("/overview")
async def overview(request: Request, days: int = Query(7, ge=1, le=90), lowest: int = Query(20, ge=1, le=100)):
    async with request.app.state.db.system_tx() as conn:
        cost = await conn.fetch(
            f"SELECT {VN_DAY} AS day, COALESCE(model, 'none') AS model, sum(cost_usd) AS cost_usd, count(*) AS n "
            "FROM usage_events WHERE kind = 'question' AND created_at > now() - make_interval(days => $1) "
            "GROUP BY 1, 2 ORDER BY 1, 2", days)
        statuses = await conn.fetch(
            "SELECT status, count(*) AS n FROM usage_events WHERE kind = 'question' "
            "AND created_at > now() - make_interval(days => $1) GROUP BY 1 ORDER BY 2 DESC", days)
        latency = await conn.fetch(
            "SELECT s.key AS stage, count(*) AS n, "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY s.value::float) AS p50, "
            "percentile_cont(0.95) WITHIN GROUP (ORDER BY s.value::float) AS p95 "
            "FROM rag_traces t, jsonb_each_text(t.stage_ms) s "
            "WHERE t.created_at > now() - make_interval(days => $1) GROUP BY 1 ORDER BY p95 DESC", days)
        total = await conn.fetchrow(
            "SELECT count(*) AS traces, "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms) AS p50, "
            "percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95, "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY ttft_ms) AS ttft_p50, "
            "sum(sample_weight) FILTER (WHERE verification IS NOT NULL) AS ver_w, "
            "sum(sample_weight) FILTER (WHERE (verification->>'failed')::int > 0) AS ver_fail_w, "
            "sum(sample_weight) FILTER (WHERE fallback IS NOT NULL) AS fb_w, "
            "sum(sample_weight) FILTER (WHERE status <> ALL($2::text[]) OR status IS NULL) AS other_w, "
            "sum(sample_weight) AS all_w, "
            "count(*) FILTER (WHERE feedback = -1) AS thumbs_down "
            "FROM rag_traces WHERE created_at > now() - make_interval(days => $1)", days, list(ANSWERED))
        low = await conn.fetch(
            f"SELECT {TRACE_COLS} FROM rag_traces WHERE created_at > now() - make_interval(days => $1) "
            "AND top_score IS NOT NULL AND status = ANY($2::text[]) ORDER BY top_score ASC, created_at DESC "
            "LIMIT $3", days, list(ANSWERED), lowest)
        recent_bad = await conn.fetch(
            f"SELECT {TRACE_COLS} FROM rag_traces WHERE created_at > now() - make_interval(days => $1) "
            "AND (feedback = -1 OR status IN ('error', 'llm_unavailable', 'refused', 'partially_verified')) "
            "ORDER BY created_at DESC LIMIT 20", days)
    n_q = sum(r["n"] for r in statuses)
    all_w = float(total["all_w"] or 0)
    ver_w = float(total["ver_w"] or 0)
    return {
        "days": days,
        "demo_data": request.app.state.settings.demo_data,
        "questions": n_q,
        "cost_usd": round(sum(float(r["cost_usd"] or 0) for r in cost), 6),
        "cost_by_day": [{"day": r["day"].isoformat(), "model": r["model"], "cost_usd": _f(r["cost_usd"]),
                         "questions": r["n"]} for r in cost],
        "status_mix": [{"status": r["status"], "count": r["n"], "ratio": round(r["n"] / n_q, 4) if n_q else 0}
                       for r in statuses],
        "stage_latency_ms": [{"stage": r["stage"], "count": r["n"], "p50": round(float(r["p50"]), 1),
                              "p95": round(float(r["p95"]), 1)} for r in latency],
        "latency_ms": {"p50": _f(total["p50"]), "p95": _f(total["p95"]), "ttft_p50": _f(total["ttft_p50"])},
        "traces": total["traces"],
        "verification_failure_rate": round(float(total["ver_fail_w"] or 0) / ver_w, 4) if ver_w else None,
        "fallback_rate": round(float(total["fb_w"] or 0) / all_w, 4) if all_w else None,
        "thumbs_down": total["thumbs_down"],
        "lowest_scoring": [_trace_brief(r) for r in low],
        "recent_problems": [_trace_brief(r) for r in recent_bad],
    }


@router.get("/traces")
async def list_traces(request: Request, status: str = Query("", max_length=40), limit: int = Query(50, le=200)):
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch(f"SELECT {TRACE_COLS} FROM rag_traces WHERE ($1 = '' OR status = $1) "
                                "ORDER BY created_at DESC LIMIT $2", status.strip(), limit)
    return [_trace_brief(r) for r in rows]


@router.get("/traces/{trace_id}")
async def get_trace(trace_id: UUID, request: Request):
    async with request.app.state.db.system_tx() as conn:
        r = await conn.fetchrow("SELECT * FROM rag_traces WHERE id = $1", trace_id)
        if r is None:
            raise not_found("err.traceNotFound")
        msg = None
        if r["message_id"]:
            msg = await conn.fetchrow(
                "SELECT m.content AS answer, m.feedback_note, "
                "(SELECT u.content FROM messages u WHERE u.conversation_id = m.conversation_id AND u.role = 'user' "
                " AND u.created_at <= m.created_at ORDER BY u.created_at DESC LIMIT 1) AS question "
                "FROM messages m WHERE m.id = $1", r["message_id"])
    out = _trace_brief(r) | {
        "org_id": str(r["org_id"]), "message_id": str(r["message_id"]) if r["message_id"] else None,
        "conversation_id": str(r["conversation_id"]) if r["conversation_id"] else None,
        "sample_weight": r["sample_weight"], "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"],
        "stage_ms": r["stage_ms"], "retrieved": r["retrieved"], "verification": r["verification"],
        "question_sha256": r["question_sha256"], "question_len": r["question_len"],
    }
    # Nội dung chỉ còn khi hội thoại chưa bị xóa (theo history_days của gói); quản trị viên đã xem được ở /admin/feedback.
    out["question"] = msg["question"] if msg else None
    out["answer"] = msg["answer"] if msg else None
    out["feedback_note"] = msg["feedback_note"] if msg else None
    return out
