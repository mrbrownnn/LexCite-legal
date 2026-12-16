"""API key cho API công khai (gói Business). Key chỉ hiện một lần, lưu hash."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from apps.api.audit import audit
from apps.api.auth import api_keys as ak
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, client_ip, require_role
from apps.api.errors import not_found, plan_required

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


owner_or_admin = require_role("owner", "admin")


async def key_admin(auth: AuthContext = Depends(owner_or_admin)) -> AuthContext:
    if not await entitlements.can(auth.org_id, "api_keys"):
        raise plan_required("api_keys", "API key có trong gói Business.")
    return auth


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    rate_limit_per_min: int | None = Field(default=None, ge=1, le=10000)


@router.get("")
async def list_keys(request: Request, auth: AuthContext = Depends(key_admin)):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        rows = await conn.fetch("SELECT id, name, prefix, scopes, created_at, last_used_at FROM api_keys "
                                "WHERE org_id = $1 AND revoked_at IS NULL ORDER BY created_at DESC", auth.org_id)
    return [dict(r) | {"id": str(r["id"])} for r in rows]


@router.post("", status_code=201)
async def create_key(body: KeyIn, request: Request, auth: AuthContext = Depends(key_admin)):
    key, prefix, h = ak.generate()
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        kid = await conn.fetchval("INSERT INTO api_keys (org_id, created_by, name, prefix, key_hash, rate_limit_per_min) "
                                  "VALUES ($1, $2, $3, $4, $5, $6) RETURNING id", auth.org_id, auth.user_id,
                                  body.name.strip(), prefix, h, body.rate_limit_per_min)
        await audit(conn, "api_key_create", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request),
                    key_id=str(kid), prefix=prefix)
    return {"id": str(kid), "key": key, "prefix": prefix}


@router.delete("/{key_id}", status_code=204)
async def revoke_key(key_id: UUID, request: Request, auth: AuthContext = Depends(owner_or_admin)):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        n = await conn.fetchval("UPDATE api_keys SET revoked_at = now() WHERE id = $1 AND org_id = $2 "
                                "AND revoked_at IS NULL RETURNING id", key_id, auth.org_id)
        if n is None:
            raise not_found("Không tìm thấy API key.")
        await audit(conn, "api_key_revoke", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request),
                    key_id=str(key_id))
    return Response(status_code=204)
