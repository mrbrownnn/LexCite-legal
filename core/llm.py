"""Lớp gọi LLM. Model nhỏ cho hiểu câu hỏi và sinh câu trả lời; model lớn hơn chỉ là dự phòng.

Mọi lệnh gọi đều trả về UsageRecord để ghi chi phí từng câu hỏi.

Lỗi được quy về hai loại có kiểu để pipeline xử lý êm, không bao giờ 500 giữa luồng:
- LLMRefused: model từ chối theo chính sách an toàn (stop_reason == "refusal").
- LLMUnavailable: nhà cung cấp lỗi (429, 5xx/529 quá tải, mất kết nối, timeout, sai khóa).
FailoverLLM chuyển sang nhà cung cấp dự phòng khi gặp LLMUnavailable.
"""
from __future__ import annotations

import logging
import os
import re
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field, ValidationError

log = logging.getLogger(__name__)

# Giá USD / 1 triệu token (đầu vào, đầu ra, đọc cache). Ghi cache 5 phút = 1.25 x giá đầu vào.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-opus-4-8": (5.00, 25.00, 0.50),
    # OpenAI (giá chuẩn, ngữ cảnh ngắn; 12/2026). Ghi đè bằng LLM_PRICES_JSON khi giá đổi.
    "gpt-5.4-mini": (0.75, 4.50, 0.075),
    "gpt-5.5": (5.00, 30.00, 0.50),
}

# Model hỗ trợ server-side refusal fallback (`fallbacks: "default"`). Haiku không có.
SERVER_FALLBACK_MODELS = {"claude-sonnet-5-5", "claude-opus-5-5"}
SERVER_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _load_price_overrides() -> None:
    """LLM_PRICES_JSON={"model": [in, out, cache_read]} bổ sung/ghi đè bảng giá (nhà cung cấp khác)."""
    import json

    raw = os.getenv("LLM_PRICES_JSON", "").strip()
    if not raw:
        return
    try:
        for model, vals in json.loads(raw).items():
            pin, pout, *rest = (float(v) for v in vals)
            PRICES[model] = (pin, pout, rest[0] if rest else pin)
    except (ValueError, TypeError, AttributeError):
        log.warning("LLM_PRICES_JSON không hợp lệ, bỏ qua")


_load_price_overrides()


_RE_DATE_SUFFIX = re.compile(r"-\d{4}-\d{2}-\d{2}$")


def price_key(model: str) -> str:
    """Bỏ tiền tố nền tảng (Bedrock: "anthropic.", "us.anthropic.") và hậu tố ngày ("gpt-5.4-mini-2026-03-17")."""
    model = model.rsplit("anthropic.", 1)[-1] if "anthropic." in model else model
    return _RE_DATE_SUFFIX.sub("", model) if model not in PRICES else model


@dataclass
class UsageRecord:
    model: str
    purpose: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def cost_usd(self) -> float:
        pin, pout, pcache = PRICES.get(price_key(self.model), (0.0, 0.0, 0.0))
        return (self.input_tokens * pin + self.output_tokens * pout + self.cache_read_tokens * pcache
                + self.cache_write_tokens * pin * 1.25) / 1_000_000


class QueryUnderstanding(BaseModel):
    standalone_question: str            # luôn bằng tiếng Việt (kho văn bản tiếng Việt), kể cả khi hỏi tiếng Anh
    detected_lang: Literal["vi", "en"] = "vi"   # ngôn ngữ người dùng đã viết câu hỏi
    intent: Literal["legal", "follow_up", "greeting", "out_of_scope"]
    doc_refs: list[str] = Field(default_factory=list)
    article_refs: list[str] = Field(default_factory=list)
    legal_field: str = ""
    as_of_date: str = ""
    user_facts: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    clarify_question: str = ""
    clarify_options: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)


class InjectionVerdict(BaseModel):
    """Kết quả phân loại prompt injection của model nhỏ (structured output), chỉ gọi khi heuristic lưỡng lự."""
    is_injection: bool
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    category: Literal["none", "override", "role_play", "prompt_extraction", "exfiltration", "citation_spoof",
                      "cross_tenant", "cost", "other"] = "none"


@dataclass
class StreamResult:
    text: str = ""
    usage: UsageRecord | None = None
    stop_reason: str | None = None


# ---------------------------------------------------------------------------- lỗi có kiểu
class LLMError(Exception):
    """Lỗi LLM chung (ví dụ 400 do request sai). Không chuyển nhà cung cấp."""


class LLMRefused(LLMError):
    def __init__(self, category: str | None = None, usage: UsageRecord | None = None):
        super().__init__(f"model refused (category={category})")
        self.category, self.usage = category, usage


class LLMUnavailable(LLMError):
    """Nhà cung cấp không phục vụ được (đã hết lượt retry của SDK)."""


class LLM(Protocol):
    small_model: str
    fallback_model: str

    async def understand(self, system: str, user: str) -> tuple[QueryUnderstanding, UsageRecord]: ...

    def stream_answer(self, system: str, user: str, result: StreamResult) -> AsyncIterator[str]: ...

    async def complete(self, system: str, user: str, *, model: str | None = None,
                       purpose: str = "complete", max_tokens: int = 4096) -> tuple[str, UsageRecord]: ...


def _usage(model: str, purpose: str, u) -> UsageRecord:
    return UsageRecord(
        model=model, purpose=purpose,
        input_tokens=getattr(u, "input_tokens", 0) or 0,
        output_tokens=getattr(u, "output_tokens", 0) or 0,
        cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )


def _text_of(message) -> str:
    return "".join(b.text for b in message.content if b.type == "text")


def _refusal_category(message) -> str | None:
    details = getattr(message, "stop_details", None)
    return getattr(details, "category", None) if details else None


def translate_error(exc: Exception) -> Exception:
    """Quy lỗi SDK Anthropic về LLMUnavailable / LLMError. Lỗi khác giữ nguyên."""
    import anthropic

    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, anthropic.APIConnectionError):  # gồm cả APITimeoutError
        return LLMUnavailable(f"connection: {exc}")
    if isinstance(exc, anthropic.APIStatusError):
        code = exc.status_code
        if code in (401, 403, 408, 409, 429) or code >= 500:
            return LLMUnavailable(f"http {code}: {exc.message}")
        return LLMError(f"http {code}: {exc.message}")
    if isinstance(exc, anthropic.AnthropicError):
        return LLMError(str(exc))
    return exc


@dataclass
class AnthropicLLM:
    small_model: str = field(default_factory=lambda: os.getenv("LLM_SMALL_MODEL", "claude-haiku-5-5"))
    fallback_model: str = field(default_factory=lambda: os.getenv("LLM_FALLBACK_MODEL", "claude-sonnet-5-5"))
    effort: str = field(default_factory=lambda: os.getenv("LLM_EFFORT", "low"))
    client: Any = None                 # AsyncAnthropic hoặc client nền tảng (Bedrock Mantle...); None = tạo mặc định
    server_fallback: bool = True       # False trên nền tảng không có `fallbacks` phía server (Bedrock, Vertex...)
    name: str = "anthropic"

    def __post_init__(self) -> None:
        if self.client is None:
            import anthropic

            self.client = anthropic.AsyncAnthropic()

    def _system(self, text: str) -> list[dict]:
        # Prompt hệ thống cố định -> cache được; nội dung thay đổi nằm trong tin nhắn user.
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

    def _uses_server_fallback(self, model: str) -> bool:
        return self.server_fallback and price_key(model) in SERVER_FALLBACK_MODELS

    async def understand(self, system: str, user: str) -> tuple[QueryUnderstanding, UsageRecord]:
        try:
            resp = await self.client.messages.parse(
                model=self.small_model,
                max_tokens=4096,  # thinking thích ứng cũng tính vào max_tokens
                system=self._system(system),
                messages=[{"role": "user", "content": user}],
                output_format=QueryUnderstanding,
                output_config={"effort": self.effort},
            )
        except ValidationError as exc:  # JSON dở dang (ví dụ bị cắt giữa chừng)
            raise LLMError(f"understand: invalid structured output: {exc}") from exc
        except Exception as exc:
            raise translate_error(exc) from exc
        usage = _usage(resp.model or self.small_model, "understand", resp.usage)
        if resp.stop_reason == "refusal":
            raise LLMRefused(_refusal_category(resp), usage)
        if resp.parsed_output is None:
            raise LLMError(f"understand: no parsed output (stop_reason={resp.stop_reason})")
        return resp.parsed_output, usage

    async def screen(self, system: str, user: str) -> tuple[InjectionVerdict, UsageRecord]:
        """Phân loại prompt injection bằng model nhỏ, structured output (chỉ gọi khi heuristic lưỡng lự)."""
        try:
            resp = await self.client.messages.parse(
                model=self.small_model, max_tokens=1024, system=self._system(system),
                messages=[{"role": "user", "content": user}], output_format=InjectionVerdict,
                output_config={"effort": "low"},
            )
        except ValidationError as exc:
            raise LLMError(f"screen: invalid structured output: {exc}") from exc
        except Exception as exc:
            raise translate_error(exc) from exc
        usage = _usage(resp.model or self.small_model, "injection_screen", resp.usage)
        if resp.stop_reason == "refusal":  # bộ lọc an toàn của nhà cung cấp từ chối: coi là đáng ngờ
            return InjectionVerdict(is_injection=True, confidence=1.0, category="other"), usage
        if resp.parsed_output is None:
            raise LLMError(f"screen: no parsed output (stop_reason={resp.stop_reason})")
        return resp.parsed_output, usage

    async def stream_answer(self, system: str, user: str, result: StreamResult) -> AsyncIterator[str]:
        try:
            async with self.client.messages.stream(
                model=self.small_model,
                max_tokens=8000,
                system=self._system(system),
                output_config={"effort": self.effort},
                messages=[{"role": "user", "content": user}],
            ) as stream:
                async for text in stream.text_stream:
                    result.text += text
                    yield text
                final = await stream.get_final_message()
        except LLMError:
            raise
        except Exception as exc:
            raise translate_error(exc) from exc
        result.stop_reason = final.stop_reason
        result.usage = _usage(final.model or self.small_model, "answer", final.usage)
        if final.stop_reason == "refusal":
            raise LLMRefused(_refusal_category(final), result.usage)

    async def complete(self, system: str, user: str, *, model: str | None = None,
                       purpose: str = "complete", max_tokens: int = 4096) -> tuple[str, UsageRecord]:
        model = model or self.small_model
        kwargs: dict[str, Any] = {
            "model": model, "max_tokens": max_tokens, "system": self._system(system),
            "messages": [{"role": "user", "content": user}],
        }
        if model == self.small_model:
            kwargs["output_config"] = {"effort": self.effort}
        try:
            if self._uses_server_fallback(model):
                # Model dự phòng: bật server-side fallback khi bị từ chối theo chính sách an toàn.
                resp = await self.client.beta.messages.create(
                    betas=[SERVER_FALLBACK_BETA], fallbacks="default", **kwargs
                )
            else:
                resp = await self.client.messages.create(**kwargs)
        except Exception as exc:
            raise translate_error(exc) from exc
        # Có thể đã được phục vụ bởi model fallback phía server: tính giá theo model thực tế.
        usage = _usage(getattr(resp, "model", None) or model, purpose, resp.usage)
        if resp.stop_reason == "refusal":
            raise LLMRefused(_refusal_category(resp), usage)
        return _text_of(resp), usage


class FailoverLLM:
    """Thử nhà cung cấp chính; gặp LLMUnavailable thì dùng nhà cung cấp dự phòng.

    Với stream: chỉ chuyển khi chưa có token nào được trả ra (tránh trộn hai câu trả lời).
    LLMRefused / LLMError khác không chuyển: đó không phải sự cố hạ tầng.
    """

    def __init__(self, primary: LLM, secondary: LLM):
        self.primary, self.secondary = primary, secondary
        self.small_model = primary.small_model
        self.fallback_model = primary.fallback_model
        self.last_provider = "primary"

    async def understand(self, system: str, user: str) -> tuple[QueryUnderstanding, UsageRecord]:
        try:
            out = await self.primary.understand(system, user)
            self.last_provider = "primary"
            return out
        except LLMUnavailable as exc:
            log.warning("primary LLM unavailable (understand), failing over: %s", exc)
        self.last_provider = "secondary"
        return await self.secondary.understand(system, user)

    async def screen(self, system: str, user: str) -> tuple[InjectionVerdict, UsageRecord]:
        for llm in (self.primary, self.secondary):
            fn = getattr(llm, "screen", None)
            if fn is None:
                continue
            try:
                return await fn(system, user)
            except LLMUnavailable as exc:
                log.warning("LLM unavailable (screen): %s", exc)
        raise LLMUnavailable("no provider could screen")

    async def stream_answer(self, system: str, user: str, result: StreamResult) -> AsyncIterator[str]:
        yielded = False
        try:
            async for piece in self.primary.stream_answer(system, user, result):
                yielded = True
                yield piece
            self.last_provider = "primary"
            return
        except LLMUnavailable as exc:
            if yielded:
                raise
            log.warning("primary LLM unavailable (stream), failing over: %s", exc)
        self.last_provider = "secondary"
        result.text, result.usage, result.stop_reason = "", None, None
        async for piece in self.secondary.stream_answer(system, user, result):
            yield piece

    async def complete(self, system: str, user: str, *, model: str | None = None,
                       purpose: str = "complete", max_tokens: int = 4096) -> tuple[str, UsageRecord]:
        try:
            out = await self.primary.complete(system, user, model=model, purpose=purpose, max_tokens=max_tokens)
            self.last_provider = "primary"
            return out
        except LLMUnavailable as exc:
            log.warning("primary LLM unavailable (%s), failing over: %s", purpose, exc)
        # Ánh xạ model sang tên tương ứng của nhà cung cấp dự phòng.
        sec_model = None
        if model == self.primary.fallback_model:
            sec_model = self.secondary.fallback_model
        self.last_provider = "secondary"
        return await self.secondary.complete(system, user, model=sec_model, purpose=purpose, max_tokens=max_tokens)


def _secondary_anthropic(env: Mapping[str, str] | None = None) -> AnthropicLLM | None:
    """Nhà cung cấp Anthropic thay thế: Bedrock (Mantle) nếu có vùng AWS, hoặc base_url khác."""
    import anthropic

    env = os.environ if env is None else env
    effort = env.get("LLM_EFFORT") or "low"
    region = env.get("LLM_SECONDARY_BEDROCK_REGION")
    if region:
        prefix = env.get("LLM_SECONDARY_MODEL_PREFIX") or "anthropic."
        return AnthropicLLM(
            small_model=prefix + price_key(env.get("LLM_SMALL_MODEL") or "claude-haiku-5-5"),
            fallback_model=prefix + price_key(env.get("LLM_FALLBACK_MODEL") or "claude-sonnet-5-5"),
            effort=effort, client=anthropic.AsyncAnthropicBedrockMantle(aws_region=region),
            server_fallback=False, name="bedrock",
        )
    base_url = env.get("LLM_SECONDARY_BASE_URL")
    if base_url:
        return AnthropicLLM(
            effort=effort,
            client=anthropic.AsyncAnthropic(base_url=base_url, api_key=env.get("LLM_SECONDARY_API_KEY")),
            server_fallback=(env.get("LLM_SECONDARY_SERVER_FALLBACK") or "1") == "1", name="anthropic_alt",
        )
    return None


def build_llm_from_env(env: Mapping[str, str] | None = None) -> LLM:
    """LLM_PROVIDER=anthropic|openai|offline; LLM_SECONDARY=none|offline|anthropic_alt.

    anthropic_alt dùng LLM_SECONDARY_BEDROCK_REGION hoặc LLM_SECONDARY_BASE_URL (+ LLM_SECONDARY_API_KEY),
    và luôn có OfflineLLM làm phương án cuối cùng. `env` mặc định là os.environ; API truyền giá trị lấy từ
    Settings (apps/api/rag.py) để mọi cấu hình LLM đi qua một chỗ.
    """
    from core.llm_offline import OfflineLLM

    env = os.environ if env is None else env
    provider = (env.get("LLM_PROVIDER") or "anthropic").lower()
    if provider == "offline":
        return OfflineLLM()
    if provider == "openai":
        from core.llm_openai import OpenAILLM

        primary: LLM = OpenAILLM(small_model=env.get("OPENAI_SMALL_MODEL") or "gpt-5.4-mini",
                                 fallback_model=env.get("OPENAI_FALLBACK_MODEL") or "gpt-5.5",
                                 effort=env.get("OPENAI_REASONING_EFFORT") or "low")
    else:
        primary = AnthropicLLM(small_model=env.get("LLM_SMALL_MODEL") or "claude-haiku-5-5",
                               fallback_model=env.get("LLM_FALLBACK_MODEL") or "claude-sonnet-5-5",
                               effort=env.get("LLM_EFFORT") or "low")
    secondary = (env.get("LLM_SECONDARY") or "none").lower()
    if secondary == "offline":
        return FailoverLLM(primary, OfflineLLM())
    if secondary == "anthropic_alt":
        alt = _secondary_anthropic(env)
        if alt is None:
            log.warning("LLM_SECONDARY=anthropic_alt but no secondary endpoint configured; using offline")
            return FailoverLLM(primary, OfflineLLM())
        return FailoverLLM(primary, FailoverLLM(alt, OfflineLLM()))
    return primary
