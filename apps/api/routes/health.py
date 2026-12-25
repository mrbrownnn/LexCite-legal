"""Sống / sẵn sàng."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from apps.api.metrics import LOCAL_COUNTERS

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz():
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request):
    st = request.app.state
    checks = {"db": await st.db.ping(), "redis": False, "corpus": bool(st.rag.pipeline and st.rag.corpus_loaded)}
    try:
        checks["redis"] = bool(await st.redis.ping())
    except Exception:  # noqa: BLE001
        checks["redis"] = False
    if st.rag.graph is not None:
        try:
            checks["graph"] = await st.rag.graph.ping() if st.rag.graph_ready else await st.rag.check_graph()
        except Exception:  # noqa: BLE001
            checks["graph"] = False
    ok = all(checks.values())
    return JSONResponse({"status": "ok" if ok else "not_ready", **checks, "counters": dict(LOCAL_COUNTERS)},
                        status_code=200 if ok else 503)
