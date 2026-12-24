"""Quan sát khối AI: span theo bước RAG, metric Prometheus, không lộ PII trong thuộc tính span, lấy mẫu rag_traces,
log JSON."""
import json
import logging

import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import REGISTRY

from core import telemetry
from core.conversation.memory import ConversationState
from tests.fakes import FakeLLM
from tests.test_pipeline import GOOD, U, mk, run

Q = "Nghỉ việc với hợp đồng không xác định thời hạn thì phải báo trước bao nhiêu ngày?"
PII_Q = "Tôi là Nguyễn Văn A, email nva@example.com, sđt 0912345678: nghỉ việc phải báo trước bao nhiêu ngày?"

_EXPORTER = InMemorySpanExporter()
telemetry.get_provider().add_span_processor(SimpleSpanProcessor(_EXPORTER))


@pytest.fixture
def spans():
    _EXPORTER.clear()
    yield _EXPORTER
    _EXPORTER.clear()


def _metric(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def _llm(q=Q):
    return FakeLLM(GOOD, U(q, search_queries=["thời hạn báo trước đơn phương chấm dứt hợp đồng lao động"]))


async def test_spans_for_every_rag_stage(corpus, spans):
    events = await run(mk(corpus, _llm()), Q, ConversationState("s"))
    final = events[-1]
    names = {s.name for s in spans.get_finished_spans()}
    for stage in ("understand", "lookup", "hybrid", "bm25", "dense", "fusion", "graph_expand", "rerank",
                  "sufficiency", "generate", "verify_citations", "retrieve"):
        assert f"rag.{stage}" in names, (stage, names)
    root = next(s for s in spans.get_finished_spans() if s.name == "rag.answer")
    # mọi span con cùng trace với span gốc; trace_id đi ra sự kiện final
    assert all(s.context.trace_id == root.context.trace_id for s in spans.get_finished_spans())
    assert final["trace_id"] == format(root.context.trace_id, "032x")
    assert root.attributes["rag.status"] == final["status"]
    gen = next(s for s in spans.get_finished_spans() if s.name == "rag.generate")
    assert gen.attributes["gen_ai.operation.name"] == "chat"
    assert gen.attributes["gen_ai.usage.input_tokens"] >= 0 and "gen_ai.usage.output_tokens" in gen.attributes
    assert "gen_ai.response.model" in gen.attributes and "llm.cost_usd" in gen.attributes
    assert gen.attributes["llm.outcome"] == "ok" and gen.attributes["llm.provider_failover"] is False
    assert gen.parent.span_id == root.context.span_id
    # dữ liệu cho rag_traces
    obs = final["obs"]
    assert obs["trace_id"] == final["trace_id"] and obs["retrieved"] and obs["retrieved"][0]["chunk_id"]
    assert {"understand", "bm25", "rerank", "generate", "verify_citations"} <= set(obs["stage_ms"])
    assert obs["model"]


async def test_no_question_text_or_pii_in_span_attributes(corpus, spans, monkeypatch):
    monkeypatch.setattr(telemetry, "_trace_content", False)
    await run(mk(corpus, _llm(PII_Q)), PII_Q, ConversationState("s"))
    dump = json.dumps([dict(s.attributes or {}) for s in spans.get_finished_spans()], ensure_ascii=False, default=str)
    for needle in (PII_Q, "nva@example.com", "0912345678", "Nguyễn Văn A", "báo trước"):
        assert needle not in dump
    root = next(s for s in spans.get_finished_spans() if s.name == "rag.answer")
    assert root.attributes["rag.question.length"] == len(PII_Q)
    assert root.attributes["rag.question.sha256"] == telemetry.content_hash(PII_Q)


async def test_trace_content_opt_in(corpus, spans, monkeypatch):
    monkeypatch.setattr(telemetry, "_trace_content", True)
    await run(mk(corpus, _llm()), Q, ConversationState("s"))
    root = next(s for s in spans.get_finished_spans() if s.name == "rag.answer")
    assert root.attributes["rag.question.content"] == Q


async def test_metrics_emitted(corpus):
    before_ok = _metric("rag_answers_total", status="ok", lang="vi")
    before_stage = _metric("rag_stage_duration_seconds_count", stage="generate")
    before_ver = _metric("rag_citation_verification_total", outcome="verified")
    before_top = _metric("rag_rerank_top_score_count")
    events = await run(mk(corpus, _llm()), Q, ConversationState("s"))
    assert events[-1]["status"] == "ok"
    assert _metric("rag_answers_total", status="ok", lang="vi") == before_ok + 1
    assert _metric("rag_stage_duration_seconds_count", stage="generate") == before_stage + 1
    assert _metric("rag_citation_verification_total", outcome="verified") == before_ver + 1
    assert _metric("rag_rerank_top_score_count") == before_top + 1
    model = events[-1]["obs"]["model"]
    assert _metric("llm_requests_total", model=model, purpose="answer", outcome="ok") >= 1


async def test_no_basis_counted(corpus):
    before = _metric("rag_answers_total", status="no_basis", lang="vi")
    q = "Giá vé máy bay Tết năm nay bao nhiêu?"
    p = mk(corpus, FakeLLM(GOOD, U(q)))
    p.cfg.min_rerank_score = 0.99
    events = await run(p, q, ConversationState("s"))
    assert events[-1]["status"] == "no_basis" and events[-1]["trace_id"]
    assert _metric("rag_answers_total", status="no_basis", lang="vi") == before + 1


def test_sampling_rules():
    from apps.api.rag_traces import sample_decision

    for status in ("error", "no_basis", "refused", "llm_unavailable", "blocked_injection", "partially_verified"):
        assert sample_decision(status, 0.0) == (True, f"always:{status}", 1.0)
    assert sample_decision("ok", 0.1, rnd=lambda: 0.05) == (True, "random", 10.0)
    assert sample_decision("ok", 0.1, rnd=lambda: 0.5)[0] is False
    assert sample_decision("ok", 0.0)[0] is False
    assert sample_decision("ok", 1.0, rnd=lambda: 0.99) == (True, "random", 1.0)
    assert sample_decision("greeting", 1.0)[0] is False


def test_sampling_keeps_real_blocked_status():
    """Pipeline trả BLOCKED_STATUS ("blocked_injection"), không phải "blocked": phải luôn được lưu vết."""
    from apps.api.rag_traces import ALWAYS_STATUSES, sample_decision
    from core.security import BLOCKED_STATUS

    assert BLOCKED_STATUS in ALWAYS_STATUSES and "blocked" not in ALWAYS_STATUSES
    assert sample_decision(BLOCKED_STATUS, 0.0, rnd=lambda: 0.99)[0] is True


def test_build_row_has_no_raw_text():
    from apps.api.rag_traces import build_row

    final = {"status": "ok", "answer": "Câu trả lời bí mật", "lang": "vi", "cost_usd": 0.001, "latency_ms": 900,
             "usage": [{"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2}],
             "verification": {"fail_ratio": 0.5, "failed": [{"text": "x", "reasons": []}]}, "cited": [1],
             "obs": {"trace_id": "a" * 32, "stage_ms": {"generate": 10.0}, "retrieved": [{"chunk_id": "c"}],
                     "model": "m", "top_score": 0.7}}
    row = build_row(final, status="ok", org_id="o", question=PII_Q)
    dump = json.dumps(row, ensure_ascii=False)
    assert PII_Q not in dump and "bí mật" not in dump and "nva@example.com" not in dump
    assert row["question_len"] == len(PII_Q) and row["input_tokens"] == 12 and row["output_tokens"] == 5
    assert row["verification"] == {"fail_ratio": 0.5, "failed": 1, "cited": 1, "checked": None,
                                   "support_unchecked": 0}
    assert row["trace_id"] == "a" * 32 and row["top_score"] == 0.7


def test_json_log_formatter_has_trace_and_masks_pii(spans):
    from apps.api.logging_setup import JsonFormatter, bind_log_context, org_hash, reset_log_context

    fmt = JsonFormatter()
    token = bind_log_context(route="/api/v1/x", method="POST")
    try:
        with telemetry.get_tracer().start_as_current_span("t") as span:
            rec = logging.LogRecord("api", logging.WARNING, __file__, 1, "gửi tới %s", ("nva@example.com",), None)
            rec.org_id = "11111111-1111-1111-1111-111111111111"
            rec.status = 500
            out = json.loads(fmt.format(rec))
    finally:
        reset_log_context(token)
    assert out["trace_id"] == format(span.get_span_context().trace_id, "032x")
    assert "nva@example.com" not in out["msg"] and "[email]" in out["msg"]
    assert out["route"] == "/api/v1/x" and out["status"] == 500
    assert out["org"] == org_hash("11111111-1111-1111-1111-111111111111") and "org_id" not in out
