"""LLM offline cho demo và dev khi chưa có API key (LLM_PROVIDER=offline).

Không sinh ngôn ngữ: trả lời bằng cách trích nguyên văn khoản tìm được kèm [n],
nên vẫn qua được bước kiểm chứng trích dẫn. Không dùng cho production.
"""
from __future__ import annotations

import re
from collections.abc import AsyncIterator
from datetime import date

from core.conversation.rewrite import heuristic_understanding
from core.llm import QueryUnderstanding, StreamResult, UsageRecord

RE_SOURCE = re.compile(r'<nguon so="(\d+)" trich_dan="([^"]*)"[^>]*>\n(.*?)\n</nguon>', re.DOTALL)


class OfflineLLM:
    small_model = "offline"
    fallback_model = "offline"

    async def understand(self, system: str, user: str) -> tuple[QueryUnderstanding, UsageRecord]:
        m = re.search(r"<cau_hoi_moi>\n(.*?)\n</cau_hoi_moi>", user, re.DOTALL)
        q = m.group(1).strip() if m else user
        t = re.search(r"Hôm nay: (\d{4}-\d{2}-\d{2})", user)
        today = date.fromisoformat(t.group(1)) if t else None
        # Không có LLM: vẫn bắt được "Điều N ..." và mốc "năm 2020" để tra cứu đúng thời điểm.
        return heuristic_understanding(q, today), UsageRecord(self.small_model, "understand")

    async def stream_answer(self, system: str, user: str, result: StreamResult) -> AsyncIterator[str]:
        sources = RE_SOURCE.findall(user)
        if not sources:
            text = "Mình chưa tìm thấy căn cứ trong các nguồn được cung cấp."
        else:
            n, citation, body = sources[0]
            lines = [l for l in body.splitlines()[1:] if l.strip()] or body.splitlines()
            body_lines = "\n\n".join(f"{l.strip().rstrip(';.')} [{n}]." for l in lines[:8])
            text = (f"Mình tìm thấy căn cứ tại {citation} [{n}].\n{body_lines}\n\n"
                    "Chế độ demo offline: câu trả lời trích nguyên văn nguồn, chưa dùng LLM.\n"
                    "### GỢI Ý\n")
            for _, cit, _ in sources[1:3]:
                text += f"- {cit.split(';')[0]} quy định gì?\n"
        for i in range(0, len(text), 12):
            piece = text[i:i + 12]
            result.text += piece
            yield piece
        result.usage = UsageRecord(self.small_model, "answer")

    async def complete(self, system: str, user: str, *, model=None, purpose="complete", max_tokens=4096):
        return "", UsageRecord(self.small_model, purpose)
