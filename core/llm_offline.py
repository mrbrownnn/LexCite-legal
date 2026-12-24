"""LLM offline cho demo và dev khi chưa có API key (LLM_PROVIDER=offline).

Không sinh ngôn ngữ: trả lời bằng cách trích nguyên văn khoản tìm được kèm [n],
nên vẫn qua được bước kiểm chứng trích dẫn. Không dùng cho production.

Chế độ tiếng Anh (tin nhắn có "Ngôn ngữ trả lời: en"): khung câu bằng tiếng Anh, còn nội dung nguồn vẫn trích
nguyên văn tiếng Việt trong ngoặc kép “...” để kiểm chứng trích dẫn khớp đúng như bản tiếng Việt.
"""
from __future__ import annotations

import re
from collections.abc import AsyncIterator
from datetime import date

from core.conversation.rewrite import heuristic_understanding
from core.conversation.suggest import SUGGEST_MARKERS
from core.generation.verify_citations import split_sentences
from core.i18n_messages import msg
from core.llm import QueryUnderstanding, StreamResult, UsageRecord

RE_SOURCE = re.compile(r'<nguon so="(\d+)" trich_dan="([^"]*)"[^>]*>\n(.*?)\n</nguon(?: ma="[0-9a-f]+")?>', re.DOTALL)
RE_SOURCE_EN = re.compile(r'<nguon so="(\d+)" trich_dan="[^"]*" trich_dan_en="([^"]*)"')
RE_LANG = re.compile(r"^Ngôn ngữ trả lời: (vi|en)\b", re.MULTILINE)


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
        m = RE_LANG.search(user)
        lang = m.group(1) if m else "vi"
        en_cits = dict(RE_SOURCE_EN.findall(user))
        if not sources:
            text = msg("offline_no_source", lang)
        else:
            n, citation, body = sources[0]
            lines = [l for l in body.splitlines()[1:] if l.strip()] or body.splitlines()
            if lang == "en":
                # Nguyên văn tiếng Việt trong ngoặc kép, không dịch: kiểm chứng trích dẫn so khớp đúng chuỗi nguồn.
                body_lines = "\n\n".join(f"- “{l.strip().rstrip(';.')}” [{n}]." for l in lines[:8])
                cit = en_cits.get(n) or citation
            else:
                # [n] sau từng câu (khoản nhiều câu): mỗi câu pháp lý đều có trích dẫn, đúng như yêu cầu với model.
                body_lines = "\n\n".join(" ".join(f"{x.rstrip(';.')} [{n}]." for x in split_sentences(l.strip()))
                                           for l in lines[:8])
                cit = citation
            text = (f"{msg('offline_found', lang, citation=cit, n=n)}\n{body_lines}\n\n"
                    f"{msg('offline_demo_note', lang)}\n"
                    f"{SUGGEST_MARKERS[lang]}\n")
            for sn, cit2, _ in sources[1:3]:
                # tiếng Anh: chỉ phần tên tiếng Anh (bỏ nhãn tiếng Việt trong ngoặc) cho gọn
                label = (en_cits.get(sn) or cit2).split(" (")[0] if lang == "en" else cit2.split(";")[0]
                text += f"- {msg('offline_suggest', lang, citation=label)}\n"
        for i in range(0, len(text), 12):
            piece = text[i:i + 12]
            result.text += piece
            yield piece
        result.usage = UsageRecord(self.small_model, "answer")

    async def complete(self, system: str, user: str, *, model=None, purpose="complete", max_tokens=4096):
        return "", UsageRecord(self.small_model, purpose)
