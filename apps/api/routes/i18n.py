"""Bản dịch giao diện cho web: GET /api/v1/i18n/{locale} -> {locale, version, messages} (ETag, cache Redis)."""
from __future__ import annotations

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from apps.api.errors import not_found
from apps.api.i18n import LOCALES, get_bundle

router = APIRouter(tags=["i18n"])


@router.get("/i18n/{locale}")
async def bundle(locale: str, request: Request):
    if locale not in LOCALES:
        raise not_found("err.localeNotFound")
    data = await get_bundle(request.app.state, locale)
    etag = f'"{data["version"]}"'
    headers = {"ETag": etag, "Cache-Control": "public, max-age=60, stale-while-revalidate=600", "Vary": "Accept-Encoding"}
    inm = request.headers.get("if-none-match", "")
    if etag in [t.strip() for t in inm.split(",")]:
        return Response(status_code=304, headers=headers)
    return JSONResponse(data, headers=headers)
