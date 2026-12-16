"""Ngữ cảnh tổ chức của request: mọi truy vấn bảng multi-tenant đi qua Tenant.tx() (= db.tenant_tx(org_id))."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request

from apps.api.deps import AuthContext, get_auth


@dataclass
class Tenant:
    db: object
    org_id: str
    user_id: str | None

    def tx(self):
        return self.db.tenant_tx(self.org_id)


async def get_tenant(request: Request, auth: AuthContext = Depends(get_auth)) -> Tenant:
    return Tenant(request.app.state.db, auth.org_id, auth.user_id)
