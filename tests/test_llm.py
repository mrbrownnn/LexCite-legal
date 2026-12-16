"""AnthropicLLM / FailoverLLM không cần mạng: client SDK thật + httpx2.MockTransport."""
from __future__ import annotations

import json

import anthropic
import httpx2
import pytest

from core.generation.prompts import SYSTEM_ANSWER, SYSTEM_UNDERSTAND
from core.llm import (
    SERVER_FALLBACK_BETA,
    AnthropicLLM,
    FailoverLLM,
    LLMError,
    LLMRefused,
    LLMUnavailable,
    StreamResult,
    UsageRecord,
    build_llm_from_env,
)
from core.llm_offline import OfflineLLM

UNDERSTANDING = {
    "standalone_question": "Nghỉ việc phải báo trước bao nhiêu ngày?", "intent": "legal",
    "doc_refs": [], "article_refs": [], "legal_field": "lao_dong", "as_of_date": "", "user_facts": [],
    "missing_info": [], "clarify_question": "", "clarify_options": [], "search_queries": ["báo trước"],
}
USAGE = {"input_tokens": 100, "output_tokens": 50, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 0}


def message(text: str | None, *, model: str = "claude-haiku-5-5", stop_reason: str = "end_turn",
            stop_details: dict | None = None, extra_blocks: list | None = None) -> dict:
    return {
        "id": "msg_test", "type": "message", "role": "assistant", "model": model,
        "content": [*(extra_blocks or []), *([{"type": "text", "text": text}] if text is not None else [])],
        "stop_reason": stop_reason, "stop_sequence": None, "stop_details": stop_details, "usage": USAGE,
    }


def sse(pieces: list[str], *, stop_reason: str = "end_turn", model: str = "claude-haiku-5-5") -> bytes:
    events = [("message_start", {"type": "message_start", "message": {
        "id": "msg_s", "type": "message", "role": "assistant", "model": model, "content": [],
        "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 2000, "output_tokens": 1, "cache_read_input_tokens": 1500,
                  "cache_creation_input_tokens": 0}}})]
    events.append(("content_block_start",
                   {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}))
    for p in pieces:
        events.append(("content_block_delta",
                       {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": p}}))
    events.append(("content_block_stop", {"type": "content_block_stop", "index": 0}))
    events.append(("message_delta", {"type": "message_delta",
                                     "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                                     "usage": {"output_tokens": 300}}))
    events.append(("message_stop", {"type": "message_stop"}))
    return "".join(f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for e, d in events).encode()


class Recorder:
    """Ghi lại request, trả response theo kịch bản (hàm hoặc danh sách)."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return r(request) if callable(r) else r

    def body(self, i: int = -1) -> dict:
        return json.loads(self.requests[i].content)


def json_resp(payload: dict, status: int = 200) -> httpx2.Response:
    return httpx2.Response(status, json=payload)


def sse_resp(body: bytes) -> httpx2.Response:
    return httpx2.Response(200, content=body, headers={"content-type": "text/event-stream"})


def error_resp(status: int, etype: str) -> httpx2.Response:
    return httpx2.Response(status, json={"type": "error", "error": {"type": etype, "message": "boom"}})


def mk_llm(rec: Recorder, **kw) -> AnthropicLLM:
    client = anthropic.AsyncAnthropic(
        api_key="test", max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(rec)),
    )
    return AnthropicLLM(small_model="claude-haiku-5-5", fallback_model="claude-sonnet-5-5", effort="low",
                        client=client, **kw)


# ---------------------------------------------------------------------------- understand
async def test_understand_request_shape():
    rec = Recorder(json_resp(message(json.dumps(UNDERSTANDING, ensure_ascii=False))))
    u, usage = await mk_llm(rec).understand(SYSTEM_UNDERSTAND, "<cau_hoi_moi>\nq\n</cau_hoi_moi>")
    assert u.intent == "legal" and u.legal_field == "lao_dong"
    req = rec.requests[0]
    assert req.url.path == "/v1/messages"
    assert "test" in (req.headers.get("x-api-key", "") + req.headers.get("authorization", ""))
    body = rec.body()
    assert body["model"] == "claude-haiku-5-5"
    assert body["max_tokens"] >= 2048
    assert body["output_config"]["effort"] == "low"
    fmt = body["output_config"]["format"]
    assert fmt["type"] == "json_schema" and "standalone_question" in fmt["schema"]["properties"]
    assert body["system"] == [{"type": "text", "text": SYSTEM_UNDERSTAND, "cache_control": {"type": "ephemeral"}}]
    assert "thinking" not in body and "temperature" not in body
    assert usage.purpose == "understand" and usage.cache_read_tokens == 900


async def test_system_prompt_byte_stable_across_calls():
    rec = Recorder(json_resp(message(json.dumps(UNDERSTANDING))))
    llm = mk_llm(rec)
    await llm.understand(SYSTEM_UNDERSTAND, "Hôm nay: a\nq1")
    await llm.understand(SYSTEM_UNDERSTAND, "Hôm nay: b\nq2")
    assert rec.body(0)["system"] == rec.body(1)["system"]
    assert rec.body(0)["messages"] != rec.body(1)["messages"]


async def test_understand_refusal_raises_typed():
    rec = Recorder(json_resp(message(None, stop_reason="refusal",
                                     stop_details={"type": "refusal", "category": "cyber", "explanation": None})))
    with pytest.raises(LLMRefused) as ei:
        await mk_llm(rec).understand(SYSTEM_UNDERSTAND, "q")
    assert ei.value.category == "cyber" and ei.value.usage is not None


@pytest.mark.parametrize("resp", [error_resp(429, "rate_limit_error"), error_resp(529, "overloaded_error"),
                                  error_resp(500, "api_error"), error_resp(401, "authentication_error")])
async def test_api_errors_become_unavailable(resp):
    with pytest.raises(LLMUnavailable):
        await mk_llm(Recorder(resp)).understand(SYSTEM_UNDERSTAND, "q")


async def test_connection_error_becomes_unavailable():
    def boom(request):
        raise httpx2.ConnectError("down", request=request)

    with pytest.raises(LLMUnavailable):
        await mk_llm(Recorder(boom)).complete("s", "u")


async def test_bad_request_is_plain_llm_error():
    with pytest.raises(LLMError) as ei:
        await mk_llm(Recorder(error_resp(400, "invalid_request_error"))).complete("s", "u")
    assert not isinstance(ei.value, LLMUnavailable)


# ---------------------------------------------------------------------------- stream
async def test_stream_answer_yields_pieces_and_records_usage():
    rec = Recorder(sse_resp(sse(["Bạn phải ", "báo trước ", "45 ngày [1]."])))
    result = StreamResult()
    pieces = [p async for p in mk_llm(rec).stream_answer(SYSTEM_ANSWER, "u", result)]
    assert pieces == ["Bạn phải ", "báo trước ", "45 ngày [1]."]
    assert result.text == "Bạn phải báo trước 45 ngày [1]."
    assert result.stop_reason == "end_turn"
    assert result.usage.model == "claude-haiku-5-5" and result.usage.purpose == "answer"
    assert result.usage.output_tokens == 300 and result.usage.input_tokens == 2000
    body = rec.body()
    assert body["stream"] is True and body["output_config"] == {"effort": "low"}
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["max_tokens"] == 8000


async def test_stream_refusal_raises_after_recording_usage():
    rec = Recorder(sse_resp(sse(["Một phần"], stop_reason="refusal")))
    result = StreamResult()
    with pytest.raises(LLMRefused):
        async for _ in mk_llm(rec).stream_answer(SYSTEM_ANSWER, "u", result):
            pass
    assert result.usage is not None and result.stop_reason == "refusal"


async def test_stream_overloaded_raises_unavailable():
    result = StreamResult()
    with pytest.raises(LLMUnavailable):
        async for _ in mk_llm(Recorder(error_resp(529, "overloaded_error"))).stream_answer("s", "u", result):
            pass


# ---------------------------------------------------------------------------- complete / server fallback
async def test_fallback_model_uses_beta_server_side_fallback():
    rec = Recorder(json_resp(message("Trả lời [1].", model="claude-sonnet-5-5")))
    text, usage = await mk_llm(rec).complete("s", "u", model="claude-sonnet-5-5", purpose="answer_fallback",
                                             max_tokens=8000)
    assert text == "Trả lời [1]."
    req = rec.requests[0]
    assert req.url.path == "/v1/messages"
    assert SERVER_FALLBACK_BETA in req.headers["anthropic-beta"]
    body = rec.body()
    assert body["fallbacks"] == "default" and body["model"] == "claude-sonnet-5-5"
    assert body["max_tokens"] == 8000 and "output_config" not in body
    assert usage.purpose == "answer_fallback"


async def test_small_model_complete_uses_plain_endpoint_with_effort():
    rec = Recorder(json_resp(message("tóm tắt")))
    await mk_llm(rec).complete("s", "u", purpose="summary", max_tokens=600)
    req = rec.requests[0]
    assert "anthropic-beta" not in req.headers
    assert rec.body()["output_config"] == {"effort": "low"} and "fallbacks" not in rec.body()


async def test_no_server_fallback_on_platforms_without_it():
    rec = Recorder(json_resp(message("x", model="claude-sonnet-5-5")))
    await mk_llm(rec, server_fallback=False).complete("s", "u", model="claude-sonnet-5-5")
    assert "fallbacks" not in rec.body() and "anthropic-beta" not in rec.requests[0].headers


async def test_cost_priced_by_served_model():
    # Yêu cầu Sonnet nhưng phía server phục vụ bằng Opus (fallback) -> tính giá Opus.
    rec = Recorder(json_resp(message("x", model="claude-opus-5-5")))
    _, usage = await mk_llm(rec).complete("s", "u", model="claude-sonnet-5-5", purpose="answer_fallback")
    assert usage.model == "claude-opus-5-5"
    expected = (100 * 4.00 + 50 * 20.00 + 900 * 0.20) / 1_000_000
    assert usage.cost_usd == pytest.approx(expected)


async def test_truncated_structured_output_is_llm_error():
    rec = Recorder(json_resp(message('{"standalone_question": "q', stop_reason="max_tokens")))
    with pytest.raises(LLMError):
        await mk_llm(rec).understand(SYSTEM_UNDERSTAND, "q")


async def test_complete_refusal_raises():
    rec = Recorder(json_resp(message("", model="claude-sonnet-5-5", stop_reason="refusal")))
    with pytest.raises(LLMRefused):
        await mk_llm(rec).complete("s", "u", model="claude-sonnet-5-5")


def test_usage_record_pricing():
    u = UsageRecord("claude-haiku-5-5", "answer", 1_000_000, 1_000_000, 1_000_000, 1_000_000)
    assert u.cost_usd == pytest.approx(0.10 + 0.50 + 0.01 + 0.125)
    assert UsageRecord("anthropic.claude-haiku-5-5", "x", 1_000_000).cost_usd == pytest.approx(0.10)
    assert UsageRecord("unknown-model", "x", 1_000_000).cost_usd == 0.0


# ---------------------------------------------------------------------------- failover
class ScriptedLLM:
    def __init__(self, name, *, fail_understand=None, stream_pieces=(), fail_stream_after=None,
                 fail_complete=None):
        self.small_model, self.fallback_model = f"{name}-small", f"{name}-big"
        self.name, self.fail_understand, self.fail_complete = name, fail_understand, fail_complete
        self.stream_pieces, self.fail_stream_after = list(stream_pieces), fail_stream_after
        self.calls: list[tuple] = []

    async def understand(self, system, user):
        self.calls.append(("understand",))
        if self.fail_understand:
            raise self.fail_understand
        from core.llm import QueryUnderstanding
        return QueryUnderstanding(standalone_question=self.name, intent="legal"), UsageRecord(self.name, "u")

    async def stream_answer(self, system, user, result):
        self.calls.append(("stream",))
        for i, p in enumerate(self.stream_pieces):
            if self.fail_stream_after is not None and i == self.fail_stream_after:
                raise LLMUnavailable("mid-stream")
            result.text += p
            yield p
        if self.fail_stream_after is not None and self.fail_stream_after >= len(self.stream_pieces):
            raise LLMUnavailable("at end")
        result.usage = UsageRecord(self.name, "answer")

    async def complete(self, system, user, *, model=None, purpose="complete", max_tokens=4096):
        self.calls.append(("complete", model))
        if self.fail_complete:
            raise self.fail_complete
        return self.name, UsageRecord(model or self.small_model, purpose)


async def test_failover_understand_and_complete():
    a = ScriptedLLM("a", fail_understand=LLMUnavailable("x"), fail_complete=LLMUnavailable("x"))
    b = ScriptedLLM("b")
    f = FailoverLLM(a, b)
    u, _ = await f.understand("s", "u")
    assert u.standalone_question == "b" and f.last_provider == "secondary"
    text, rec = await f.complete("s", "u", model="a-big", purpose="answer_fallback")
    assert text == "b" and b.calls[-1] == ("complete", "b-big") and rec.model == "b-big"
    assert f.small_model == "a-small" and f.fallback_model == "a-big"


async def test_failover_does_not_swallow_refusal():
    f = FailoverLLM(ScriptedLLM("a", fail_understand=LLMRefused("cyber")), ScriptedLLM("b"))
    with pytest.raises(LLMRefused):
        await f.understand("s", "u")


async def test_failover_stream_before_first_token():
    a = ScriptedLLM("a", stream_pieces=["x"], fail_stream_after=0)
    b = ScriptedLLM("b", stream_pieces=["Mình ", "trả lời"])
    result = StreamResult()
    pieces = [p async for p in FailoverLLM(a, b).stream_answer("s", "u", result)]
    assert pieces == ["Mình ", "trả lời"] and result.text == "Mình trả lời" and result.usage.model == "b"


async def test_failover_stream_after_token_reraises():
    a = ScriptedLLM("a", stream_pieces=["Mình ", "x"], fail_stream_after=1)
    b = ScriptedLLM("b", stream_pieces=["khác"])
    with pytest.raises(LLMUnavailable):
        async for _ in FailoverLLM(a, b).stream_answer("s", "u", StreamResult()):
            pass
    assert b.calls == []


async def test_failover_real_client_to_offline():
    rec = Recorder(error_resp(529, "overloaded_error"))
    f = FailoverLLM(mk_llm(rec), OfflineLLM())
    u, usage = await f.understand(SYSTEM_UNDERSTAND, "Hôm nay: 2026-12-16\n<cau_hoi_moi>\nĐiều 35 năm 2020?\n</cau_hoi_moi>")
    assert usage.model == "offline" and u.as_of_date == "2020-12-31" and u.article_refs


# ---------------------------------------------------------------------------- factory
def test_build_llm_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("LLM_PROVIDER", "offline")
    assert isinstance(build_llm_from_env(), OfflineLLM)

    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_SMALL_MODEL", "claude-haiku-5-5")
    monkeypatch.setenv("LLM_EFFORT", "medium")
    monkeypatch.setenv("LLM_SECONDARY", "none")
    llm = build_llm_from_env()
    assert isinstance(llm, AnthropicLLM) and llm.effort == "medium"

    monkeypatch.setenv("LLM_SECONDARY", "offline")
    llm = build_llm_from_env()
    assert isinstance(llm, FailoverLLM) and isinstance(llm.secondary, OfflineLLM)

    monkeypatch.setenv("LLM_SECONDARY", "anthropic_alt")
    monkeypatch.delenv("LLM_SECONDARY_BEDROCK_REGION", raising=False)
    monkeypatch.setenv("LLM_SECONDARY_BASE_URL", "https://alt.example.invalid")
    monkeypatch.setenv("LLM_SECONDARY_API_KEY", "alt")
    llm = build_llm_from_env()
    assert isinstance(llm, FailoverLLM) and isinstance(llm.secondary, FailoverLLM)
    alt = llm.secondary.primary
    assert isinstance(alt, AnthropicLLM) and str(alt.client.base_url).startswith("https://alt.example.invalid")
    assert isinstance(llm.secondary.secondary, OfflineLLM)


def test_anthropic_llm_backward_compatible_constructor(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    llm = AnthropicLLM(small_model="claude-haiku-5-5", fallback_model="claude-sonnet-5-5")
    assert isinstance(llm.client, anthropic.AsyncAnthropic)


# ---------------------------------------------------------------------------- pipeline xử lý lỗi LLM
def _pipeline(corpus, llm):
    from core.pipeline import RAGConfig, RAGPipeline
    from core.retrieval.dense import HashingEmbedder
    from core.retrieval.rerank import LexicalReranker
    from core.retrieval.search import HybridRetriever

    return RAGPipeline(corpus, HybridRetriever(corpus, HashingEmbedder()), llm, LexicalReranker(),
                       RAGConfig(min_rerank_score=0.05, support_threshold=0.1, suggest_threshold=0.2))


Q = "Nghỉ việc với hợp đồng không xác định thời hạn thì phải báo trước bao nhiêu ngày?"


async def _run(p, q=Q):
    from datetime import date

    from core.conversation.memory import ConversationState

    return [e async for e in p.answer(q, ConversationState("s"), today=date(2026, 12, 16))]


async def test_pipeline_understand_refusal_uses_heuristic_and_stream_refusal_is_graceful(corpus):
    refuse = {"type": "refusal", "category": "cyber", "explanation": None}
    rec = Recorder(json_resp(message(None, stop_reason="refusal", stop_details=refuse)),
                   sse_resp(sse(["Bạn phải báo trước "], stop_reason="refusal")))
    events = await _run(_pipeline(corpus, mk_llm(rec)))
    assert events[0]["type"] == "understanding" and events[0]["standalone_question"] == Q  # heuristic
    final = events[-1]
    assert final["type"] == "final" and final["status"] == "refused"
    assert "không thể trả lời" in final["answer"] and final["sources"]
    assert any(e["type"] == "replace" for e in events)  # thay phần đã stream
    assert [u["purpose"] for u in final["usage"]] == ["understand", "answer"]


async def test_pipeline_llm_unavailable_is_graceful(corpus):
    events = await _run(_pipeline(corpus, mk_llm(Recorder(error_resp(529, "overloaded_error")))))
    final = events[-1]
    assert final["type"] == "final" and final["status"] == "llm_unavailable"
    assert final["sources"] and "quá tải" in final["answer"]
    assert not any(e["type"] == "token" for e in events)


async def test_pipeline_failover_to_offline_answers(corpus):
    llm = FailoverLLM(mk_llm(Recorder(error_resp(429, "rate_limit_error"))), OfflineLLM())
    final = (await _run(_pipeline(corpus, llm)))[-1]
    assert final["status"] in ("ok", "partially_verified", "regenerated") and "[1]" in final["answer"]
