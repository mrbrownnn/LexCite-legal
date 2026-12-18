"""Sự kiện sản phẩm ẩn danh từ trang công khai (không bên thứ ba, không cookie, không IP/user trong dữ liệu lưu).

POST /events {"name": "landing_view" | "cta_click" | "guest_question" | "signup_start", "path", "locale", "props"}
-> 204. Ghi qua write-behind (Redis stream, gom lô) nên không chạm Postgres trên đường request; giới hạn theo IP chỉ
để chống spam (khóa bucket trong Redis, hết hạn sau vài phút, không lưu vào bảng).
"""
from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from apps.api.deps import client_ip
from apps.api.net import ip_bucket

router = APIRouter(tags=["events"])

EVENTS_PER_MIN = 30
EventName = Literal["landing_view", "cta_click", "guest_question", "signup_start"]
PROP_KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
# Đường dẫn trang (không query string, không fragment): chặn lưu nhầm token/email trong URL.
PATH = re.compile(r"^/[A-Za-z0-9/_\-.]{0,199}$")


class EventIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    name: EventName
    path: str = Field(default="/", max_length=200)
    locale: Literal["vi", "en", ""] = ""
    props: dict[str, str | int | bool] = Field(default_factory=dict)

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        v = v.split("?", 1)[0].split("#", 1)[0] or "/"
        return v if PATH.match(v) else "/"

    @field_validator("props")
    @classmethod
    def _props(cls, v: dict) -> dict:
        if len(v) > 8:
            raise ValueError("too many props")
        out: dict = {}
        for k, val in v.items():
            if not PROP_KEY.match(k):
                raise ValueError(f"invalid prop key {k!r}")
            out[k] = val[:64] if isinstance(val, str) else val
        return out


@router.post("/events", status_code=204)
async def track(body: EventIn, request: Request) -> Response:
    st = request.app.state
    await st.ratelimiter.enforce(request, [(f"events:{ip_bucket(client_ip(request))}", EVENTS_PER_MIN)])
    await st.writebehind.web_event(body.name, path=body.path, locale=body.locale, props=body.props)
    return Response(status_code=204)
