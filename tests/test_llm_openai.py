"""OpenAILLM với client giả: không gọi mạng, không cần key."""
from types import SimpleNamespace as NS

import pytest

from core.llm import LLMRefused, LLMUnavailable, QueryUnderstanding, StreamResult, build_llm_from_env
from core.llm_openai import OpenAILLM, translate_openai_error

USAGE = NS(prompt_tokens=100, completion_tokens=20, prompt_tokens_details=NS(cached_tokens=40))


def _parsed(parsed=None, refusal=None):
    msg = NS(parsed=parsed, refusal=refusal, content=None)
    return NS(model="gpt-test", usage=USAGE, choices=[NS(message=msg, finish_reason="stop")])


class FakeCompletions:
    def __init__(self, parse_resp=None, chunks=None, create_resp=None):
        self.parse_resp, self.chunks, self.create_resp, self.calls = parse_resp, chunks, create_resp, []

    async def parse(self, **kw):
        self.calls.append(kw)
        return self.parse_resp

    async def create(self, **kw):
        self.calls.append(kw)
        if kw.get("stream"):
            async def gen():
                for c in self.chunks:
                    yield c
            return gen()
        return self.create_resp


def _llm(comp):
    return OpenAILLM(small_model="gpt-test", fallback_model="gpt-big", client=NS(chat=NS(completions=comp)))


async def test_understand_parses_and_counts_cache():
    q = QueryUnderstanding(standalone_question="câu hỏi", intent="legal")
    comp = FakeCompletions(parse_resp=_parsed(q))
    out, usage = await _llm(comp).understand("sys", "user")
    assert out.intent == "legal"
    assert (usage.input_tokens, usage.cache_read_tokens, usage.output_tokens) == (60, 40, 20)
    assert comp.calls[0]["messages"][0] == {"role": "system", "content": "sys"}


async def test_understand_refusal_raises():
    with pytest.raises(LLMRefused):
        await _llm(FakeCompletions(parse_resp=_parsed(refusal="no"))).understand("s", "u")


async def test_screen_refusal_is_suspicious():
    verdict, _ = await _llm(FakeCompletions(parse_resp=_parsed(refusal="no"))).screen("s", "u")
    assert verdict.is_injection


async def test_stream_collects_text_and_usage():
    def chunk(content=None, finish=None, usage=None):
        choices = [] if usage else [NS(delta=NS(content=content, refusal=None), finish_reason=finish)]
        return NS(model="gpt-test", usage=usage, choices=choices)
    comp = FakeCompletions(chunks=[chunk("Xin "), chunk("chào", "stop"), chunk(usage=USAGE)])
    res = StreamResult()
    parts = [t async for t in _llm(comp).stream_answer("s", "u", res)]
    assert parts == ["Xin ", "chào"] and res.text == "Xin chào"
    assert res.stop_reason == "stop" and res.usage.output_tokens == 20
    assert comp.calls[0]["stream_options"] == {"include_usage": True}


async def test_complete_uses_requested_model():
    resp = NS(model="gpt-big", usage=USAGE, choices=[NS(message=NS(refusal=None, content="OK"), finish_reason="stop")])
    comp = FakeCompletions(create_resp=resp)
    text, usage = await _llm(comp).complete("s", "u", model="gpt-big", purpose="regen")
    assert text == "OK" and usage.model == "gpt-big" and comp.calls[0]["model"] == "gpt-big"


def test_rate_limit_maps_to_unavailable():
    import httpx
    import openai

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    exc = openai.RateLimitError("slow down", response=httpx.Response(429, request=req), body=None)
    assert isinstance(translate_openai_error(exc), LLMUnavailable)


def test_factory_selects_openai(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_SECONDARY", "none")
    assert isinstance(build_llm_from_env(), OpenAILLM)


def test_dated_openai_model_is_priced():
    from core.llm import UsageRecord, price_key

    assert price_key("gpt-5.4-mini-2026-03-17") == "gpt-5.4-mini"
    u = UsageRecord(model="gpt-5.4-mini-2026-03-17", purpose="answer", input_tokens=1_000_000, output_tokens=0)
    assert u.cost_usd == 0.75
