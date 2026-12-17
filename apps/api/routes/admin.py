"""Trang quản trị (is_admin + bắt buộc 2FA): thống kê, người dùng, chi phí theo gói, phản hồi xấu -> eval,
yêu cầu tư vấn Business và đặt gói thủ công cho tổ chức."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel

from apps.api.audit import audit
from apps.api.billing import entitlements
from apps.api.billing.subscriptions import set_subscription
from apps.api.deps import AuthContext, client_ip, require_admin
from apps.api.errors import not_found, validation

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

PLAN_SQL = ("CASE WHEN s.plan_id IS NULL OR s.status = 'canceled' "
            "OR (s.status = 'past_due' AND s.grace_until < now()) THEN 'free' ELSE s.plan_id END")
VN_DAY = "(created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"
TODAY_VN = "(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"


@router.get("/stats")
async def stats(request: Request):
    async with request.app.state.db.system_tx() as conn:
        users = await conn.fetchval("SELECT count(*) FROM users WHERE disabled_at IS NULL")
        orgs = await conn.fetchval("SELECT count(*) FROM orgs WHERE deleted_at IS NULL")
        paying = await conn.fetchval(f"SELECT count(*) FROM subscriptions s WHERE {PLAN_SQL} <> 'free'")
        today = await conn.fetchrow(f"SELECT count(*) AS q, COALESCE(sum(cost_usd), 0) AS c FROM usage_events "
                                    f"WHERE {VN_DAY} = {TODAY_VN}")
        days = await conn.fetch(f"SELECT {VN_DAY} AS day, sum(cost_usd) AS cost_usd, count(*) AS questions "
                                f"FROM usage_events WHERE created_at > now() - interval '30 days' GROUP BY 1 ORDER BY 1")
    return {"users": users, "orgs": orgs, "paying_orgs": paying, "questions_today": today["q"],
            "cost_today_usd": float(today["c"]),
            "cost_by_day": [{"day": d["day"].isoformat(), "cost_usd": float(d["cost_usd"]), "questions": d["questions"]}
                            for d in days]}


@router.get("/users")
async def users(request: Request, q: str = Query("", max_length=200), limit: int = Query(100, le=500)):
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch(
            f"SELECT u.id, u.email, u.name, u.default_org_id AS org_id, u.created_at, {PLAN_SQL} AS plan, "
            "COALESCE(ue.q, 0) AS questions_30d, COALESCE(ue.c, 0) AS cost_30d_usd "
            "FROM users u LEFT JOIN subscriptions s ON s.org_id = u.default_org_id "
            "LEFT JOIN (SELECT user_id, count(*) AS q, sum(cost_usd) AS c FROM usage_events "
            "           WHERE created_at > now() - interval '30 days' GROUP BY user_id) ue ON ue.user_id = u.id "
            "WHERE ($1 = '' OR u.email ILIKE '%' || $1 || '%' OR u.name ILIKE '%' || $1 || '%') "
            "ORDER BY u.created_at DESC LIMIT $2", q.strip(), limit)
    return [dict(r) | {"id": str(r["id"]), "org_id": str(r["org_id"]) if r["org_id"] else None,
                       "cost_30d_usd": float(r["cost_30d_usd"])} for r in rows]


@router.get("/costs")
async def costs(request: Request, days: int = Query(30, ge=1, le=365)):
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch(
            f"SELECT o.id AS org_id, o.name AS org_name, {PLAN_SQL} AS plan, p.price_usd_cents, "
            "COALESCE(ue.q, 0) AS questions, COALESCE(ue.c, 0) AS cost_usd "
            "FROM orgs o LEFT JOIN subscriptions s ON s.org_id = o.id "
            f"LEFT JOIN plans p ON p.id = {PLAN_SQL} "
            "LEFT JOIN (SELECT org_id, count(*) AS q, sum(cost_usd) AS c FROM usage_events "
            "           WHERE created_at > now() - make_interval(days => $1) GROUP BY org_id) ue ON ue.org_id = o.id "
            "ORDER BY cost_usd DESC NULLS LAST LIMIT 1000", days)
    return [{"org_id": str(r["org_id"]), "org_name": r["org_name"], "plan": r["plan"], "questions": r["questions"],
             "cost_usd": float(r["cost_usd"]),
             "revenue_usd": round((r["price_usd_cents"] or 0) / 100 * days / 30, 2)} for r in rows]


@router.get("/feedback")
async def bad_feedback(request: Request, limit: int = Query(100, le=500)):
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch(
            "SELECT m.id, m.content AS answer, m.feedback_note AS note, m.created_at, "
            "(SELECT u.content FROM messages u WHERE u.conversation_id = m.conversation_id AND u.role = 'user' "
            " AND u.created_at <= m.created_at ORDER BY u.created_at DESC LIMIT 1) AS question "
            "FROM messages m WHERE m.feedback = -1 ORDER BY m.created_at DESC LIMIT $1", limit)
    return [{"message_id": str(r["id"]), "question": r["question"] or "", "answer": r["answer"], "note": r["note"],
             "created_at": r["created_at"]} for r in rows]


@router.post("/feedback/{message_id}/to-eval", status_code=204)
async def to_eval(message_id: UUID, request: Request):
    auth: AuthContext = request.state.auth
    async with request.app.state.db.system_tx() as conn:
        m = await conn.fetchrow(
            "SELECT m.id, m.org_id, m.content, m.feedback_note, "
            "(SELECT u.content FROM messages u WHERE u.conversation_id = m.conversation_id AND u.role = 'user' "
            " AND u.created_at <= m.created_at ORDER BY u.created_at DESC LIMIT 1) AS question "
            "FROM messages m WHERE m.id = $1 AND m.role = 'assistant'", message_id)
        if m is None:
            raise not_found("Không tìm thấy câu trả lời.")
        exists = await conn.fetchval("SELECT 1 FROM eval_candidates WHERE message_id = $1", message_id)
        if not exists:
            await conn.execute("INSERT INTO eval_candidates (message_id, org_id, question, answer, note) "
                               "VALUES ($1, $2, $3, $4, $5)", m["id"], m["org_id"], m["question"] or "", m["content"],
                               m["feedback_note"])
            await audit(conn, "eval_candidate_add", user_id=auth.user_id, ip=client_ip(request),
                        message_id=str(message_id))
    return Response(status_code=204)


@router.get("/eval-candidates")
async def eval_candidates(request: Request, status: str = Query("", max_length=20)):
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch("SELECT id, question, answer, note, status, created_at FROM eval_candidates "
                                "WHERE ($1 = '' OR status = $1) ORDER BY created_at DESC LIMIT 500", status)
    return [dict(r) | {"id": str(r["id"])} for r in rows]


@router.get("/leads")
async def leads(request: Request, limit: int = Query(100, le=500)):
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch(
            f"SELECT l.id, l.name, l.email, l.company, l.team_size, l.message, l.org_id, l.created_at, "
            f"o.name AS org_name, {PLAN_SQL} AS org_plan "
            "FROM sales_leads l LEFT JOIN orgs o ON o.id = l.org_id AND o.deleted_at IS NULL "
            "LEFT JOIN subscriptions s ON s.org_id = o.id "
            "ORDER BY l.created_at DESC LIMIT $1", limit)
    return [dict(r) | {"id": str(r["id"]), "org_id": str(r["org_id"]) if r["org_name"] is not None else None,
                       "org_plan": r["org_plan"] if r["org_name"] is not None else None} for r in rows]


class OrgPlanIn(BaseModel):
    plan_id: str
    expires_at: datetime | None = None


@router.post("/orgs/{org_id}/plan")
async def set_org_plan(org_id: UUID, body: OrgPlanIn, request: Request):
    """Đặt gói thủ công (hợp đồng Business ký ngoài hệ thống). Áp dụng ngay; hết hạn -> job hằng ngày hạ về Free."""
    auth: AuthContext = request.state.auth
    if body.expires_at is not None:
        if body.expires_at.tzinfo is None:
            body.expires_at = body.expires_at.replace(tzinfo=UTC)
        if body.expires_at <= datetime.now(UTC):
            raise validation("Ngày hết hạn phải ở tương lai.")
    async with request.app.state.db.system_tx() as conn:
        if not await conn.fetchval("SELECT 1 FROM plans WHERE id = $1", body.plan_id):
            raise validation("Gói không hợp lệ.")
        if not await conn.fetchval("SELECT 1 FROM orgs WHERE id = $1 AND deleted_at IS NULL", org_id):
            raise not_found("Không tìm thấy tổ chức.")
        await set_subscription(conn, org_id, plan_id=body.plan_id, status="active", provider="manual",
                               current_period_end=body.expires_at, actor=auth.user_id, reason="admin_manual")
        await audit(conn, "admin_set_plan", org_id=org_id, user_id=auth.user_id, ip=client_ip(request),
                    plan_id=body.plan_id, expires_at=body.expires_at.isoformat() if body.expires_at else None)
        row = await conn.fetchrow("SELECT plan_id, status, current_period_end, grace_until, provider "
                                  "FROM subscriptions WHERE org_id = $1", org_id)
    entitlements.service().invalidate(org_id)
    return dict(row) | {"org_id": str(org_id)}
