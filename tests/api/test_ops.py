"""Vận hành: nạp lại corpus qua Redis, bộ đếm lỗi, chế độ LLM sự cố."""
import asyncio
import json
from datetime import UTC, datetime

from core.llm import LLMUnavailable
from tests.api.conftest import QUESTION, ask, new_conv, register


async def test_corpus_reload_via_pubsub_invalidates_cache(app):
    rag = app.state.rag
    old_corpus = rag.pipeline.corpus
    cache = rag.pipeline.cache
    # Semantic cache dùng chung (Postgres): xóa mục theo văn bản đổi, giữ mục khác.
    await cache.put("câu hỏi A", "2026-12-16", {"45/2019/QH14"}, {"answer": "a"})
    await cache.put("câu hỏi B", "2026-12-16", {"03/2091/NĐ-CP"}, {"answer": "b"})
    await app.state.redis.delete("corpus:changed")
    await app.state.redis.sadd("corpus:changed", "45/2019/QH14")
    await asyncio.sleep(0.1)  # chờ subscriber đăng ký
    await app.state.redis.publish("corpus:reload", json.dumps({"doc_ids": ["45/2019/QH14"], "provision_ids": []}))
    for _ in range(50):
        if rag.pipeline.corpus is not old_corpus:
            break
        await asyncio.sleep(0.05)
    assert rag.pipeline.corpus is not old_corpus and rag.pipeline.corpus.docs
    assert await cache.get("câu hỏi A", "2026-12-16") is None
    assert await cache.get("câu hỏi B", "2026-12-16") == {"answer": "b"}


async def test_llm_unavailable_is_streamed_persisted_and_not_charged(app, client, monkeypatch):
    llm = app.state.rag.pipeline.llm

    async def broken(system, user, result):
        raise LLMUnavailable("http 529: overloaded")
        yield ""  # pragma: no cover

    monkeypatch.setattr(llm, "stream_answer", broken)
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 200
    final = events[-1]
    assert final[0] == "final" and final[1]["status"] == "llm_unavailable" and final[1]["sources"]
    msgs = (await client.get(f"/api/v1/conversations/{cid}", headers=u["h"])).json()["messages"]
    assert msgs[-1]["payload"]["status"] == "llm_unavailable"
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["usage"]["questions_today"] == 0


async def test_sse_error_event_counts_metric(app, client, monkeypatch):
    async def boom(*a, **kw):
        raise RuntimeError("hỏng")
        yield {}  # pragma: no cover

    monkeypatch.setattr(app.state.rag.pipeline, "answer", boom)
    u = await register(client)
    cid = await new_conv(client, u["h"])
    r, events = await ask(client, u["h"], cid, QUESTION)
    assert r.status_code == 200 and events[-1][0] == "error"
    key = f"metrics:errors:{datetime.now(UTC):%Y%m%d%H}"
    assert int(await app.state.redis.get(key)) >= 1
    assert (await client.get("/api/v1/me", headers=u["h"])).json()["usage"]["questions_today"] == 0


def test_pii_masked_in_logs():
    import io
    import logging

    from apps.api.pii import PIIFilter

    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.addFilter(PIIFilter())
    log = logging.getLogger("pii-test")
    log.addHandler(handler)
    log.propagate = False
    log.warning("email %s sđt %s cccd %s", "nguoi.dung@example.com", "0912 345 678", "012345678901")
    out = buf.getvalue()
    assert "example.com" not in out and "0912" not in out and "012345678901" not in out
