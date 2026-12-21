"""Nhà cung cấp LLM OpenAI (LLM_PROVIDER=openai), cùng interface với AnthropicLLM.

Dùng Chat Completions: structured output qua `chat.completions.parse` (Pydantic), stream có kèm usage.
Model cấu hình bằng OPENAI_SMALL_MODEL / OPENAI_FALLBACK_MODEL; giá (USD / 1 triệu token) đặt qua
LLM_PRICES_JSON nếu muốn ghi chi phí, ví dụ {"gpt-5.4-mini": [0.25, 2.0, 0.025]}.
"""
from __future__ import annotations

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from core.llm import (
    InjectionVerdict,
    LLMError,
    LLMRefused,
    LLMUnavailable,
    QueryUnderstanding,
    StreamResult,
    UsageRecord,
)


def translate_openai_error(exc: Exception) -> Exception:
    import openai

    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, openai.APIConnectionError):  # gồm cả APITimeoutError
        return LLMUnavailable(f"connection: {exc}")
    if isinstance(exc, openai.APIStatusError):
        code = exc.status_code
        if code in (401, 403, 408, 409, 429) or code >= 500:
            return LLMUnavailable(f"http {code}: {exc.message}")
        return LLMError(f"http {code}: {exc.message}")
    if isinstance(exc, openai.OpenAIError):
        return LLMError(str(exc))
    return exc


def _usage(model: str, purpose: str, u: Any) -> UsageRecord:
    prompt = getattr(u, "prompt_tokens", 0) or 0
    details = getattr(u, "prompt_tokens_details", None)
    cached = (getattr(details, "cached_tokens", 0) or 0) if details else 0
    return UsageRecord(model=model, purpose=purpose, input_tokens=prompt - cached,
                       output_tokens=getattr(u, "completion_tokens", 0) or 0, cache_read_tokens=cached)


@dataclass
class OpenAILLM:
    small_model: str = field(default_factory=lambda: os.getenv("OPENAI_SMALL_MODEL", "gpt-5.4-mini"))
    fallback_model: str = field(default_factory=lambda: os.getenv("OPENAI_FALLBACK_MODEL", "gpt-5.5"))
    effort: str = field(default_factory=lambda: os.getenv("OPENAI_REASONING_EFFORT", "low"))
    client: Any = None
    name: str = "openai"

    def __post_init__(self) -> None:
        if self.client is None:
            import openai

            self.client = openai.AsyncOpenAI()

    def _msgs(self, system: str, user: str) -> list[dict]:
        # Prompt hệ thống đứng đầu và cố định -> OpenAI tự cache tiền tố.
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    async def _parse(self, system: str, user: str, schema: type[BaseModel], purpose: str, max_tokens: int):
        try:
            resp = await self.client.chat.completions.parse(
                model=self.small_model, messages=self._msgs(system, user), response_format=schema,
                max_completion_tokens=max_tokens, reasoning_effort=self.effort,
            )
        except ValidationError as exc:
            raise LLMError(f"{purpose}: invalid structured output: {exc}") from exc
        except Exception as exc:
            raise translate_openai_error(exc) from exc
        usage = _usage(resp.model or self.small_model, purpose, resp.usage)
        msg = resp.choices[0].message
        return msg, usage, resp.choices[0].finish_reason

    async def understand(self, system: str, user: str) -> tuple[QueryUnderstanding, UsageRecord]:
        msg, usage, finish = await self._parse(system, user, QueryUnderstanding, "understand", 4096)
        if msg.refusal:
            raise LLMRefused("openai_refusal", usage)
        if msg.parsed is None:
            raise LLMError(f"understand: no parsed output (finish_reason={finish})")
        return msg.parsed, usage

    async def screen(self, system: str, user: str) -> tuple[InjectionVerdict, UsageRecord]:
        msg, usage, finish = await self._parse(system, user, InjectionVerdict, "injection_screen", 1024)
        if msg.refusal:  # bộ lọc an toàn của nhà cung cấp từ chối: coi là đáng ngờ
            return InjectionVerdict(is_injection=True, confidence=1.0, category="other"), usage
        if msg.parsed is None:
            raise LLMError(f"screen: no parsed output (finish_reason={finish})")
        return msg.parsed, usage

    async def stream_answer(self, system: str, user: str, result: StreamResult) -> AsyncIterator[str]:
        refusal, usage, model = "", None, self.small_model
        try:
            stream = await self.client.chat.completions.create(
                model=self.small_model, messages=self._msgs(system, user), stream=True,
                stream_options={"include_usage": True}, max_completion_tokens=8000,
                reasoning_effort=self.effort,
            )
            async for chunk in stream:
                model = chunk.model or model
                if chunk.usage is not None:
                    usage = chunk.usage
                for choice in chunk.choices:
                    if choice.finish_reason:
                        result.stop_reason = choice.finish_reason
                    delta = choice.delta
                    if getattr(delta, "refusal", None):
                        refusal += delta.refusal
                    if delta.content:
                        result.text += delta.content
                        yield delta.content
        except LLMError:
            raise
        except Exception as exc:
            raise translate_openai_error(exc) from exc
        result.usage = _usage(model, "answer", usage)
        if refusal:
            result.stop_reason = "refusal"
            raise LLMRefused("openai_refusal", result.usage)

    async def complete(self, system: str, user: str, *, model: str | None = None,
                       purpose: str = "complete", max_tokens: int = 4096) -> tuple[str, UsageRecord]:
        model = model or self.small_model
        try:
            resp = await self.client.chat.completions.create(
                model=model, messages=self._msgs(system, user), max_completion_tokens=max_tokens,
                reasoning_effort=self.effort,
            )
        except Exception as exc:
            raise translate_openai_error(exc) from exc
        usage = _usage(resp.model or model, purpose, resp.usage)
        msg = resp.choices[0].message
        if msg.refusal:
            raise LLMRefused("openai_refusal", usage)
        return msg.content or "", usage
