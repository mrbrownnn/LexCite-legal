"""Quan sát khối AI: span OpenTelemetry + metric Prometheus cho từng bước RAG và từng lệnh gọi LLM.

- Span: luôn tạo bằng SDK (để trace_id có thật, dùng nối log / rag_traces / SSE). Chỉ xuất ra ngoài khi đặt
  OTEL_EXPORTER_OTLP_ENDPOINT (OTLP/HTTP); không đặt = không gửi đi đâu. Thuộc tính theo quy ước GenAI của OTel
  (gen_ai.*). KHÔNG bao giờ ghi câu hỏi / câu trả lời / PII vào thuộc tính: chỉ hash + độ dài, trừ khi bật
  TRACE_CONTENT=true (chỉ dùng ở dev).
- Metric: prometheus_client, registry mặc định; API phơi ra ở /metrics (apps/api/metrics.py).
- Thời gian từng bước gom vào một "collector" (contextvar) để pipeline ghi vào RetrievalTrace / rag_traces.
"""
from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from opentelemetry import context as otel_context
from opentelemetry import trace
from prometheus_client import Counter, Histogram

log = logging.getLogger(__name__)

TRACER_NAME = "legal.rag"
_provider_lock = threading.Lock()
_provider = None
_exporter_endpoint: str | None = None
_trace_content: bool | None = None


def trace_content_enabled() -> bool:
    if _trace_content is not None:
        return _trace_content
    return os.getenv("TRACE_CONTENT", "").strip().lower() in ("1", "true", "yes", "on")


def configure(*, endpoint: str | None = None, trace_content: bool | None = None) -> None:
    """Cấu hình từ Settings của API (ngoài biến môi trường): bật OTLP exporter nếu có endpoint."""
    global _trace_content
    if trace_content is not None:
        _trace_content = trace_content
    provider = get_provider()
    if endpoint:
        _add_otlp_exporter(provider, endpoint)


def _add_otlp_exporter(provider, endpoint: str) -> None:
    global _exporter_endpoint
    if _exporter_endpoint:
        return
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        url = endpoint.rstrip("/")
        if not url.endswith("/v1/traces"):
            url += "/v1/traces"
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=url)))
        _exporter_endpoint = url
        log.info("OpenTelemetry: xuất span tới %s", url)
    except Exception as exc:  # noqa: BLE001 - thiếu exporter không được làm hỏng app
        log.warning("không bật được OTLP exporter: %s", exc)


# ---------------------------------------------------------------------------- tracing
def get_provider():
    """TracerProvider của SDK (tạo một lần). Exporter OTLP chỉ gắn khi có OTEL_EXPORTER_OTLP_ENDPOINT."""
    global _provider
    if _provider is not None:
        return _provider
    with _provider_lock:
        if _provider is not None:
            return _provider
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

        ratio = float(os.getenv("OTEL_TRACES_SAMPLER_ARG", "1.0") or 1.0)
        resource = Resource.create({
            "service.name": os.getenv("OTEL_SERVICE_NAME", "legal-api"),
            "deployment.environment": os.getenv("ENV", "dev"),
        })
        provider = TracerProvider(resource=resource, sampler=ParentBased(TraceIdRatioBased(ratio)))
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
        if endpoint:
            _add_otlp_exporter(provider, endpoint)
        try:
            trace.set_tracer_provider(provider)
        except Exception as exc:  # noqa: BLE001 - đã có provider toàn cục khác (hiếm) -> vẫn dùng provider riêng
            log.debug("set_tracer_provider: %s", exc)
        _provider = provider
        return provider


def get_tracer():
    return get_provider().get_tracer(TRACER_NAME)


def shutdown() -> None:
    if _provider is not None:
        try:
            _provider.force_flush(timeout_millis=2000)
        except Exception as exc:  # noqa: BLE001
            log.debug("force_flush: %s", exc)


def trace_id_hex(span=None) -> str | None:
    ctx = (span or trace.get_current_span()).get_span_context()
    return format(ctx.trace_id, "032x") if ctx and ctx.trace_id else None


def content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def content_attrs(prefix: str, text: str | None) -> dict[str, Any]:
    """Thuộc tính an toàn cho nội dung người dùng: hash + độ dài; nguyên văn chỉ khi TRACE_CONTENT=true."""
    text = text or ""
    out: dict[str, Any] = {f"{prefix}.sha256": content_hash(text), f"{prefix}.length": len(text)}
    if trace_content_enabled():
        out[f"{prefix}.content"] = text[:4000]
    return out


# ---------------------------------------------------------------------------- metric
STAGE_BUCKETS = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 40, 80)

RAG_STAGE_SECONDS = Histogram("rag_stage_duration_seconds", "Thời gian từng bước RAG", ["stage"],
                              buckets=STAGE_BUCKETS)
RAG_ANSWERS = Counter("rag_answers_total", "Câu trả lời theo trạng thái", ["status", "lang"])
RAG_CACHE = Counter("rag_semantic_cache_requests_total", "Tra semantic cache", ["result"])
RAG_TOP_SCORE = Histogram("rag_rerank_top_score", "Điểm rerank cao nhất (theo dõi trôi ngưỡng)",
                          buckets=tuple(round(i * 0.05, 2) for i in range(1, 21)))
RAG_VERIFICATION = Counter("rag_citation_verification_total", "Kết quả kiểm chứng trích dẫn", ["outcome"])
RAG_UNSUPPORTED_SENTENCES = Counter("rag_citation_unsupported_sentences_total",
                                    "Số câu không được nguồn hỗ trợ")
RAG_FALLBACK = Counter("rag_model_fallback_total", "Sinh lại bằng model dự phòng", ["outcome"])
LLM_TOKENS = Counter("llm_tokens_total", "Token LLM", ["model", "purpose", "type"])
LLM_COST = Counter("llm_cost_usd_total", "Chi phí LLM (USD)", ["model", "purpose"])
LLM_REQUESTS = Counter("llm_requests_total", "Lệnh gọi LLM", ["model", "purpose", "outcome"])
LLM_SECONDS = Histogram("llm_request_duration_seconds", "Độ trễ lệnh gọi LLM", ["model", "purpose"],
                        buckets=STAGE_BUCKETS)
LLM_TTFT = Histogram("llm_time_to_first_token_seconds", "Thời gian tới token đầu tiên", ["model"],
                     buckets=STAGE_BUCKETS)
LLM_PROVIDER_FAILOVER = Counter("llm_provider_failover_total", "Chuyển sang nhà cung cấp LLM dự phòng",
                                ["purpose"])


# ---------------------------------------------------------------------------- bước RAG
_timings: ContextVar[dict[str, float] | None] = ContextVar("rag_stage_timings", default=None)


@contextmanager
def collect_timings() -> Iterator[dict[str, float]]:
    """Gom thời gian (ms) mọi bước chạy trong khối này (kể cả trong retriever) vào một dict."""
    bucket: dict[str, float] = {}
    token = _timings.set(bucket)
    try:
        yield bucket
    finally:
        _timings.reset(token)


def add_timing(stage: str, ms: float) -> None:
    bucket = _timings.get()
    if bucket is not None:
        bucket[stage] = bucket.get(stage, 0.0) + ms


@contextmanager
def stage(name: str, *, parent=None, sink: dict[str, float] | None = None, **attrs) -> Iterator[Any]:
    """Span `rag.<name>` + cộng thời gian vào collector hiện tại. Không bao giờ dùng quanh `yield` của generator.

    parent: Context OTel cha tường minh (span gốc của câu hỏi), dùng trong async generator.
    sink: dict nhận thêm thời gian (ms) của bước này, ngoài collector hiện tại.
    """
    t0 = time.perf_counter()
    attributes = {"rag.stage": name, **{k: v for k, v in attrs.items() if v is not None}}
    with get_tracer().start_as_current_span(f"rag.{name}", context=parent, attributes=attributes) as span:
        try:
            yield span
        finally:
            ms = (time.perf_counter() - t0) * 1000
            add_timing(name, ms)
            if sink is not None:
                sink[name] = sink.get(name, 0.0) + ms


def observe_stages(timings_ms: dict[str, float]) -> None:
    for name, ms in timings_ms.items():
        RAG_STAGE_SECONDS.labels(name).observe(ms / 1000)


def context_with(span) -> otel_context.Context:
    return trace.set_span_in_context(span)


# ---------------------------------------------------------------------------- LLM
def llm_attrs(rec, *, operation: str = "chat", provider: str = "anthropic", effort: str | None = None,
              request_model: str | None = None) -> dict[str, Any]:
    """Thuộc tính GenAI semantic conventions cho một UsageRecord."""
    out: dict[str, Any] = {
        "gen_ai.operation.name": operation,
        "gen_ai.provider.name": provider,
        "gen_ai.system": provider,
        "gen_ai.request.model": request_model or rec.model,
        "gen_ai.response.model": rec.model,
        "gen_ai.usage.input_tokens": rec.input_tokens,
        "gen_ai.usage.output_tokens": rec.output_tokens,
        "gen_ai.usage.cache_read.input_tokens": rec.cache_read_tokens,
        "gen_ai.usage.cache_creation.input_tokens": rec.cache_write_tokens,
        "llm.purpose": rec.purpose,
        "llm.cost_usd": round(rec.cost_usd, 6),
    }
    if effort:
        out["llm.effort"] = effort
    return out


def record_llm(rec, seconds: float | None = None, outcome: str = "ok", span=None, **attr_kw) -> None:
    """Ghi metric token/chi phí/độ trễ cho một lệnh gọi LLM và gắn thuộc tính GenAI vào span (nếu có)."""
    if rec is None:
        return
    model, purpose = rec.model, rec.purpose
    for typ, n in (("input", rec.input_tokens), ("output", rec.output_tokens),
                   ("cache_read", rec.cache_read_tokens), ("cache_write", rec.cache_write_tokens)):
        if n:
            LLM_TOKENS.labels(model, purpose, typ).inc(n)
    if rec.cost_usd:
        LLM_COST.labels(model, purpose).inc(rec.cost_usd)
    LLM_REQUESTS.labels(model, purpose, outcome).inc()
    if seconds is not None:
        LLM_SECONDS.labels(model, purpose).observe(seconds)
    if span is not None:
        span.set_attributes(llm_attrs(rec, **attr_kw))


def provider_of(llm) -> str:
    """Tên nhà cung cấp phục vụ lệnh gọi gần nhất (FailoverLLM ghi last_provider)."""
    last = getattr(llm, "last_provider", None)
    if last == "secondary":
        sec = getattr(llm, "secondary", None)
        return getattr(sec, "name", None) or type(sec).__name__.lower()
    inner = getattr(llm, "primary", llm)
    return getattr(inner, "name", None) or ("offline" if "Offline" in type(inner).__name__ else "anthropic")


def failover_used(llm) -> bool:
    return getattr(llm, "last_provider", "primary") == "secondary"
