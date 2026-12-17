"""Liên hệ bán hàng: form "Liên hệ tư vấn gói Business" trên trang Bảng giá (công khai, giới hạn theo IP)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from apps.api.deps import AuthContext, client_ip, get_optional_auth
from apps.api.errors import ApiError
from apps.api.i18n import DEFAULT_LOCALE, request_locale, tr

log = logging.getLogger(__name__)

router = APIRouter(prefix="/sales", tags=["sales"])

WINDOW_SECONDS = 3600


class LeadIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    company: str = Field(min_length=1, max_length=200)
    team_size: int = Field(ge=1, le=100_000)
    message: str = Field(default="", max_length=2000)


async def _check_limit(request: Request, ip: str | None) -> None:
    st = request.app.state
    key = f"leadrl:{ip or 'unknown'}"
    n = await st.redis.incr(key)
    if n == 1:
        await st.redis.expire(key, WINDOW_SECONDS)
    if n > st.settings.SALES_LEADS_PER_HOUR:
        retry = max(1, int(await st.redis.ttl(key)))
        raise ApiError(429, "rate_limited", "err.leadRateLimited",
                       headers={"Retry-After": str(retry)}, retry_after=retry)


@router.post("/leads", status_code=201)
async def create_lead(body: LeadIn, request: Request, auth: AuthContext | None = Depends(get_optional_auth)):
    st = request.app.state
    ip = client_ip(request)
    await _check_limit(request, ip)
    async with st.db.tx() as conn:
        lead_id = await conn.fetchval(
            "INSERT INTO sales_leads (name, email, company, team_size, message, user_id, org_id, ip) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8::inet) RETURNING id",
            body.name, str(body.email).lower(), body.company, body.team_size, body.message,
            auth.user_id if auth else None, auth.org_id if auth else None, ip)
    if st.settings.SALES_EMAIL:
        # Gửi cho đội bán hàng: ngôn ngữ mặc định của hệ thống, kèm ngôn ngữ khách đang dùng.
        loc = DEFAULT_LOCALE
        text = tr("email.lead.body", loc, name=body.name, email=str(body.email), company=body.company,
                  team_size=body.team_size, message=body.message, lang=request_locale(request),
                  link=f"{st.settings.WEB_URL}/admin")
        try:
            await st.email.send(st.settings.SALES_EMAIL, tr("email.lead.subject", loc, company=body.company), text)
        except Exception:  # yêu cầu đã lưu: lỗi gửi email không làm hỏng phản hồi
            log.exception("không gửi được email báo yêu cầu tư vấn %s", lead_id)
    return JSONResponse({"id": str(lead_id)}, status_code=201)
