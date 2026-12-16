"""LLM giả lập cho test: không gọi mạng, trả lời theo kịch bản."""
from __future__ import annotations

from collections.abc import AsyncIterator

from core.llm import QueryUnderstanding, StreamResult, UsageRecord


class FakeLLM:
    small_model = "fake-small"
    fallback_model = "fake-big"

    def __init__(self, answer: str = "", understanding: QueryUnderstanding | None = None,
                 fallback_answer: str | None = None):
        self.answer = answer
        self.understanding = understanding
        self.fallback_answer = fallback_answer
        self.calls: list[str] = []
        self.last_answer_input = ""

    async def understand(self, system: str, user: str):
        self.calls.append("understand")
        if self.understanding is None:
            raise RuntimeError("no understanding scripted")
        return self.understanding, UsageRecord(self.small_model, "understand", 100, 50)

    async def stream_answer(self, system: str, user: str, result: StreamResult) -> AsyncIterator[str]:
        self.calls.append("answer")
        self.last_answer_input = user
        for i in range(0, len(self.answer), 7):  # cắt nhỏ để thử logic giữ lại marker gợi ý
            piece = self.answer[i:i + 7]
            result.text += piece
            yield piece
        result.usage = UsageRecord(self.small_model, "answer", 2000, 300)

    async def complete(self, system: str, user: str, *, model=None, purpose="complete", max_tokens=4096):
        self.calls.append(purpose)
        text = self.fallback_answer if purpose == "answer_fallback" and self.fallback_answer else "tóm tắt"
        return text, UsageRecord(model or self.small_model, purpose, 2000, 300)
