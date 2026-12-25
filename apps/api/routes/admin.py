"""Trang quản trị (is_admin + bắt buộc 2FA): thống kê, người dùng, chi phí theo gói, phản hồi xấu -> eval,
yêu cầu tư vấn Business, đặt gói thủ công cho tổ chức, sửa bản dịch giao diện và duyệt cạnh graph chưa chắc chắn."""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from apps.api.audit import audit
from apps.api.billing import entitlements
from apps.api.billing.subscriptions import downgrade_to_free, set_subscription
from apps.api.deps import AuthContext, client_ip, require_admin
from apps.api.errors import not_found, validation
from apps.api.i18n import LOCALES, load_seed, placeholders
from apps.api.i18n import invalidate as invalidate_i18n
from apps.api.rag import RELOAD_CHANNEL
from core.graph.review import apply_edge_reviews, edge_key, reviewable

log = logging.getLogger(__name__)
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
            "cost_today_usd": float(today["c"]), "demo_data": request.app.state.settings.demo_data,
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
            raise not_found("err.answerNotFound")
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
            raise validation("err.expiryInPast")
    async with request.app.state.db.system_tx() as conn:
        if not await conn.fetchval("SELECT 1 FROM plans WHERE id = $1", body.plan_id):
            raise validation("err.planInvalid")
        if not await conn.fetchval("SELECT 1 FROM orgs WHERE id = $1 AND deleted_at IS NULL", org_id):
            raise not_found("err.orgNotFound")
        await set_subscription(conn, org_id, plan_id=body.plan_id, status="active", provider="manual",
                               current_period_end=body.expires_at, actor=auth.user_id, reason="admin_manual")
        await audit(conn, "admin_set_plan", org_id=org_id, user_id=auth.user_id, ip=client_ip(request),
                    plan_id=body.plan_id, expires_at=body.expires_at.isoformat() if body.expires_at else None)
        row = await conn.fetchrow("SELECT plan_id, status, current_period_end, grace_until, provider "
                                  "FROM subscriptions WHERE org_id = $1", org_id)
    entitlements.service().invalidate(org_id)
    return dict(row) | {"org_id": str(org_id)}


# ---------------------------------------------------------------------- thanh toán & hoàn tiền
@router.get("/payments")
async def payments(request: Request, status: str = Query("", max_length=20), provider: str = Query("", max_length=20),
                   q: str = Query("", max_length=200), limit: int = Query(100, ge=1, le=500)):
    """Đơn thanh toán trong nước (PayOS/VNPay/mock) kèm hóa đơn và tổng hoàn tiền."""
    async with request.app.state.db.system_tx() as conn:
        rows = await conn.fetch(
            "SELECT o.id, o.order_code, o.org_id, o.method, o.provider, o.plan_id, o.months, o.amount_vnd, o.status, "
            "o.refunded_vnd, o.provider_ref, o.provider_txn, o.failure_reason, o.created_at, o.paid_at, o.period_end, "
            "org.name AS org_name, u.email AS user_email, i.id AS invoice_id, i.status AS invoice_status, "
            "i.invoice_number, i.last_error AS invoice_error FROM payment_orders o "
            "JOIN orgs org ON org.id = o.org_id LEFT JOIN users u ON u.id = o.user_id "
            "LEFT JOIN invoices i ON i.order_id = o.id "
            "WHERE ($1 = '' OR o.status = $1) AND ($2 = '' OR o.provider = $2) AND ($3 = '' OR o.order_code::text = $3 "
            "OR u.email ILIKE '%' || $3 || '%' OR org.name ILIKE '%' || $3 || '%') "
            "ORDER BY o.created_at DESC LIMIT $4", status, provider, q.strip(), limit)
        totals = await conn.fetchrow(
            "SELECT COALESCE(sum(amount_vnd) FILTER (WHERE status IN ('paid', 'refunded')), 0) AS paid_vnd, "
            "COALESCE(sum(refunded_vnd), 0) AS refunded_vnd FROM payment_orders "
            "WHERE created_at > now() - interval '30 days'")
    out = []
    for r in rows:
        d = dict(r)
        for k in ("id", "org_id", "invoice_id"):
            d[k] = str(d[k]) if d[k] else None
        out.append(d)
    return {"items": out, "last_30_days": dict(totals)}


class RefundIn(BaseModel):
    amount_vnd: int = Field(gt=0)
    reason: str = Field(default="", max_length=500)
    provider_ref: str = Field(default="", max_length=200)
    revoke_plan: bool = False


@router.post("/payments/{order_id}/refunds", status_code=201)
async def record_refund(order_id: UUID, body: RefundIn, request: Request):
    """Ghi nhận hoàn tiền đã thực hiện thủ công trên cổng / ngân hàng (PayOS và VNPay sandbox không tự hoàn qua API
    ở đây). Hoàn đủ -> đơn 'refunded'; revoke_plan -> hạ tổ chức về Free ngay."""
    auth: AuthContext = request.state.auth
    async with request.app.state.db.system_tx() as conn:
        o = await conn.fetchrow("SELECT id, org_id, order_code, amount_vnd, refunded_vnd, status FROM payment_orders "
                                "WHERE id = $1 FOR UPDATE", order_id)
        if o is None:
            raise not_found("err.orderNotFound")
        if o["status"] not in ("paid", "refunded"):
            raise validation("err.refundNotPaid")
        if o["refunded_vnd"] + body.amount_vnd > o["amount_vnd"]:
            raise validation("err.refundTooLarge")
        await conn.execute("INSERT INTO payment_refunds (order_id, org_id, amount_vnd, reason, provider_ref, recorded_by) "
                           "VALUES ($1, $2, $3, $4, NULLIF($5, ''), $6)", o["id"], o["org_id"], body.amount_vnd,
                           body.reason, body.provider_ref, auth.user_id)
        total = o["refunded_vnd"] + body.amount_vnd
        await conn.execute("UPDATE payment_orders SET refunded_vnd = $2, status = CASE WHEN $2 >= amount_vnd "
                           "THEN 'refunded' ELSE status END, updated_at = now() WHERE id = $1", o["id"], total)
        await audit(conn, "payment_refund", org_id=o["org_id"], user_id=auth.user_id, ip=client_ip(request),
                    order_code=o["order_code"], amount_vnd=body.amount_vnd, total_refunded_vnd=total,
                    revoke_plan=body.revoke_plan)
        if body.revoke_plan:
            await downgrade_to_free(conn, o["org_id"], reason="refund")
    if body.revoke_plan:
        entitlements.service().invalidate(o["org_id"])
    return {"order_id": str(o["id"]), "refunded_vnd": total, "status": "refunded" if total >= o["amount_vnd"] else o["status"]}


@router.post("/invoices/{invoice_id}/retry", status_code=204)
async def retry_invoice(invoice_id: UUID, request: Request):
    """Đưa hóa đơn lỗi về hàng đợi (sau khi đã sửa cấu hình / kiểm tra với nhà cung cấp, tránh xuất trùng)."""
    auth: AuthContext = request.state.auth
    async with request.app.state.db.system_tx() as conn:
        done = await conn.fetchval("UPDATE invoices SET status = CASE WHEN tracking_code IS NULL THEN 'pending' "
                                   "ELSE 'processing' END, attempts = 0, next_attempt_at = now(), updated_at = now() "
                                   "WHERE id = $1 AND status = 'failed' RETURNING org_id", invoice_id)
        if done is None:
            raise not_found()
        await audit(conn, "invoice_retry", org_id=done, user_id=auth.user_id, invoice_id=str(invoice_id))
    return Response(status_code=204)


# ---------------------------------------------------------------------- bản dịch giao diện
class I18nEditIn(BaseModel):
    locale: str
    key: str = Field(max_length=200)
    value: str = Field(default="", max_length=5000)
    reset: bool = False   # true: khôi phục giá trị trong seed


def _i18n_item(key: str, rows: dict) -> dict:
    values = {loc: (rows.get(loc) or {}).get("value") for loc in LOCALES}
    seed = {loc: (rows.get(loc) or {}).get("seed_value") for loc in LOCALES}
    source = {loc: (rows.get(loc) or {}).get("source") for loc in LOCALES}
    missing = [loc for loc in LOCALES if not values[loc]]
    changed = [loc for loc in LOCALES if source[loc] == "admin" and values[loc] != seed[loc]]
    ph = {loc: sorted(placeholders(values[loc] or seed[loc] or "")) for loc in LOCALES}
    return {"key": key, "values": values, "seed": seed, "source": source, "missing": missing, "changed": changed,
            "untranslated": bool(values["vi"] and values["en"] and values["vi"] == values["en"]
                                 and any(c.isalpha() for c in values["vi"]) and not seed_untranslated(key)),
            "placeholders": ph,
            "updated_at": max((r["updated_at"] for r in rows.values() if r.get("updated_at")), default=None)}


def seed_untranslated(key: str) -> bool:
    """Chuỗi giống nhau ở hai ngôn ngữ ngay trong seed (tên riêng như "Pro", "Email") không coi là chưa dịch."""
    s = load_seed().get(key)
    return bool(s) and s["vi"] == s["en"]


async def _i18n_rows(conn, key: str | None = None) -> dict[str, dict]:
    rows = await conn.fetch("SELECT locale, key, value, seed_value, source, updated_at FROM ui_messages "
                            "WHERE ($1::text IS NULL OR key = $1) ORDER BY key", key)
    by_key: dict[str, dict] = {}
    for r in rows:
        by_key.setdefault(r["key"], {})[r["locale"]] = dict(r)
    return by_key


@router.get("/i18n")
async def list_translations(request: Request, q: str = Query("", max_length=200),
                            filter: Literal["all", "missing", "untranslated", "changed"] = "all"):
    async with request.app.state.db.tx() as conn:
        by_key = await _i18n_rows(conn)
    keys = sorted(set(by_key) | set(load_seed()))
    items = [_i18n_item(k, by_key.get(k, {})) for k in keys]
    needle = q.strip().lower()
    if needle:
        items = [i for i in items if needle in i["key"].lower()
                 or any(needle in (v or "").lower() for v in i["values"].values())]
    if filter == "missing":
        items = [i for i in items if i["missing"]]
    elif filter == "untranslated":
        items = [i for i in items if i["untranslated"] or i["missing"]]
    elif filter == "changed":
        items = [i for i in items if i["changed"]]
    counts = {"total": len(keys), "missing": sum(1 for k in keys if _i18n_item(k, by_key.get(k, {}))["missing"])}
    return {"locales": list(LOCALES), "counts": counts, "items": items}


@router.put("/i18n")
async def edit_translation(body: I18nEditIn, request: Request):
    auth: AuthContext = request.state.auth
    st = request.app.state
    if body.locale not in LOCALES:
        raise validation("err.localeNotFound")
    seed = load_seed().get(body.key)
    if seed is None:
        raise not_found("err.i18nKeyNotFound")
    async with st.db.system_tx() as conn:
        rows = await _i18n_rows(conn, body.key)
        cur = rows.get(body.key, {})
        if body.reset:
            value, source = seed[body.locale], "seed"
        else:
            value, source = body.value.strip(), "admin"
            if not value:
                raise validation("err.i18nEmpty")
            # Tập placeholder phải khớp ngôn ngữ còn lại (và seed): thiếu/thừa {tên} làm hỏng chuỗi khi hiển thị.
            other = next(loc for loc in LOCALES if loc != body.locale)
            expected = placeholders((cur.get(other) or {}).get("value") or seed[other])
            got = placeholders(value)
            if got != expected:
                raise validation("err.i18nPlaceholders",
                                 params={"expected": ", ".join(p if p.startswith("<") else "{" + p + "}"
                                                           for p in sorted(expected)) or "—"},
                                 expected=sorted(expected), got=sorted(got))
        old = (cur.get(body.locale) or {}).get("value")
        await conn.execute(
            "INSERT INTO ui_messages (locale, key, value, seed_value, source, updated_at, updated_by) "
            "VALUES ($1, $2, $3, $4, $5, now(), $6) ON CONFLICT (locale, key) DO UPDATE SET value = EXCLUDED.value, "
            "source = EXCLUDED.source, updated_at = now(), updated_by = EXCLUDED.updated_by",
            body.locale, body.key, value, seed[body.locale], source, auth.user_id)
        await audit(conn, "i18n_edit", user_id=auth.user_id, ip=client_ip(request), locale=body.locale, key=body.key,
                    old=old, new=value, reset=body.reset)
        rows = await _i18n_rows(conn, body.key)
    await invalidate_i18n(st)
    return _i18n_item(body.key, rows.get(body.key, {}))


# ---------------------------------------------------------------------- duyệt cạnh graph chưa chắc chắn
def _edge_view(corpus, src: str, dst: str, type_: str, **extra) -> dict:
    def cite(pid: str) -> str:
        chunks = corpus.chunks_for_provision(pid) if corpus else []
        if chunks:
            return next((c.citation for c in chunks if c.provision_id == pid), chunks[0].citation)
        doc = corpus.docs.get(pid) if corpus else None
        return doc.display_name if doc else ""

    return {"src": src, "dst": dst, "type": type_, "src_citation": cite(src), "dst_citation": cite(dst), **extra}


@router.get("/graph-edges")
async def graph_edges(request: Request, status: Literal["pending", "approved", "rejected"] = "pending",
                      q: str = Query("", max_length=200), limit: int = Query(200, ge=1, le=1000)):
    """Cạnh graph chưa chắc chắn (regex độ tin cậy thấp) chờ duyệt, hoặc lịch sử đã duyệt / đã bác."""
    st = request.app.state
    corpus = st.rag.pipeline.corpus if st.rag.pipeline else None
    needle = q.strip().lower()
    async with st.db.system_tx() as conn:
        decided = await conn.fetch(
            "SELECT r.src, r.dst, r.type, r.verified, r.note, r.reviewed_at, u.email AS reviewed_by "
            "FROM legal_edge_reviews r LEFT JOIN users u ON u.id = r.reviewed_by ORDER BY r.reviewed_at DESC")
    if status != "pending":
        want = status == "approved"
        rows = [r for r in decided if r["verified"] is want
                and (not needle or needle in f"{r['src']} {r['dst']}".lower())]
        return {"total": len(rows), "items": [
            _edge_view(corpus, r["src"], r["dst"], r["type"], verified=r["verified"], note=r["note"],
                       reviewed_at=r["reviewed_at"], reviewed_by=r["reviewed_by"]) for r in rows[:limit]]}
    done = {(r["src"], r["dst"], r["type"]) for r in decided}
    unsure = await st.rag.graph.pending_edges() if st.rag.graph else (corpus.uncertain_edges if corpus else [])
    pending = [e for e in dict.fromkeys(unsure)
               if reviewable(e) and edge_key(e) not in done
               and (not needle or needle in f"{e.src} {e.dst} {e.evidence}".lower())]
    pending.sort(key=lambda e: (e.confidence, e.src, e.dst))
    return {"total": len(pending), "items": [
        _edge_view(corpus, e.src, e.dst, str(e.type), evidence=e.evidence, confidence=e.confidence, method=e.method)
        for e in pending[:limit]]}


class EdgeReviewIn(BaseModel):
    src: str = Field(min_length=1, max_length=300)
    dst: str = Field(min_length=1, max_length=300)
    type: str = Field(min_length=1, max_length=40)
    verified: bool
    note: str | None = Field(default=None, max_length=1000)


@router.post("/graph-edges/review")
async def review_graph_edge(body: EdgeReviewIn, request: Request):
    """Duyệt (dùng như cạnh chắc chắn) hoặc bác một cạnh graph. Áp ngay vào corpus đang chạy và báo các tiến trình
    API khác qua kênh corpus:reload ({"edge_reviews": true})."""
    auth: AuthContext = request.state.auth
    st = request.app.state
    corpus = st.rag.pipeline.corpus if st.rag.pipeline else None
    key = (body.src, body.dst, body.type)
    graph = st.rag.graph
    if graph is not None:
        known = await graph.has_edge(key)
    else:
        known = any(edge_key(e) == key and reviewable(e)
                    for e in (corpus.uncertain_edges + corpus.edges if corpus else []))
    if not known:
        raise not_found("err.edgeNotFound")
    async with st.db.system_tx() as conn:
        await conn.execute(
            "INSERT INTO legal_edge_reviews (src, dst, type, verified, note, reviewed_by, reviewed_at) "
            "VALUES ($1, $2, $3, $4, $5, $6, now()) ON CONFLICT (src, dst, type) DO UPDATE SET "
            "verified = EXCLUDED.verified, note = EXCLUDED.note, reviewed_by = EXCLUDED.reviewed_by, "
            "reviewed_at = now()", *key, body.verified, body.note, auth.user_id)
        await audit(conn, "graph_edge_review", user_id=auth.user_id, ip=client_ip(request), src=body.src,
                    dst=body.dst, type=body.type, verified=body.verified)
        if graph is not None:   # trong transaction: Neo4j lỗi thì quyết định cũng không được ghi
            await graph.apply_reviews({key: body.verified})
    res = ({"approved": int(body.verified), "rejected": int(not body.verified)} if graph is not None
           else apply_edge_reviews(corpus, {key: body.verified}))
    await st.cache.invalidate("corpus")
    try:
        await st.redis.publish(RELOAD_CHANNEL, json.dumps({"edge_reviews": True}))
    except Exception as exc:  # noqa: BLE001 - Redis lỗi: tiến trình này đã áp; tiến trình khác áp khi nạp lại
        log.warning("không báo được %s: %s", RELOAD_CHANNEL, exc)
    return {"src": body.src, "dst": body.dst, "type": body.type, "verified": body.verified, **res}
