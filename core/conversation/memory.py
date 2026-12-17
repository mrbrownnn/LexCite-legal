"""Trạng thái hội thoại theo phiên."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import date

RECENT_TURNS = 8          # số lượt gần nhất giữ nguyên văn
SUMMARIZE_EVERY = 6       # mỗi khi dồn đủ chừng này lượt cũ thì tóm tắt lại
MAX_FACTS = 12

_RE_DMY = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$")


def parse_as_of(value: str | None) -> date | None:
    """Chấp nhận YYYY-MM-DD, DD/MM/YYYY hoặc YYYY (-> 31/12). Giá trị sai -> None (bỏ qua)."""
    v = (value or "").strip()
    if not v:
        return None
    try:
        if re.fullmatch(r"\d{4}", v):
            return date(int(v), 12, 31)
        if m := _RE_DMY.match(v):
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        d = date.fromisoformat(v[:10])
    except ValueError:
        return None
    return d if 1900 <= d.year <= 2200 else None


@dataclass
class Turn:
    role: str              # user | assistant
    content: str
    citations: list[str] = field(default_factory=list)   # provision_id đã trích ở lượt này


@dataclass
class ConversationState:
    session_id: str
    messages: list[Turn] = field(default_factory=list)
    summary: str = ""
    active_provisions: list[str] = field(default_factory=list)  # điều khoản trích ở lượt trước
    user_facts: list[str] = field(default_factory=list)          # "hợp đồng xác định thời hạn 12 tháng"
    as_of_date: str = ""                                          # YYYY-MM-DD, rỗng = hôm nay
    lang: str = "vi"                                              # ngôn ngữ trả lời: vi | en
    pending_summary: list[Turn] = field(default_factory=list)

    def as_of(self) -> date:
        return parse_as_of(self.as_of_date) or date.today()

    def add_user(self, text: str) -> None:
        self.messages.append(Turn("user", text))
        self._trim()

    def add_assistant(self, text: str, citations: list[str]) -> None:
        self.messages.append(Turn("assistant", text, citations))
        if citations:
            self.active_provisions = citations[:8]
        self._trim()

    def merge_facts(self, facts: list[str]) -> None:
        for f in facts:
            if f and f not in self.user_facts:
                self.user_facts.append(f)
        self.user_facts = self.user_facts[-MAX_FACTS:]

    def _trim(self) -> None:
        while len(self.messages) > RECENT_TURNS * 2:
            self.pending_summary.append(self.messages.pop(0))

    def needs_summary(self) -> bool:
        return len(self.pending_summary) >= SUMMARIZE_EVERY

    def history_text(self, max_chars: int = 600) -> str:
        lines = []
        if self.summary:
            lines.append(f"[Tóm tắt trước đó] {self.summary}")
        for t in self.messages[-RECENT_TURNS * 2:]:
            who = "Người dùng" if t.role == "user" else "Trợ lý"
            content = t.content if len(t.content) <= max_chars else t.content[:max_chars] + "…"
            lines.append(f"{who}: {content}")
        return "\n".join(lines)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, s: str | bytes) -> ConversationState:
        d = json.loads(s)
        known = {f.name for f in fields(cls)}
        d = {k: v for k, v in d.items() if k in known}  # bỏ qua trường lạ từ phiên bản cũ/mới
        d["messages"] = [Turn(**t) for t in d.get("messages", [])]
        d["pending_summary"] = [Turn(**t) for t in d.get("pending_summary", [])]
        return cls(**d)


class ConversationStore:
    """Lưu trạng thái phiên. Bản trong bộ nhớ; production dùng RedisConversationStore."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    async def get(self, session_id: str) -> ConversationState:
        raw = self._data.get(session_id)
        return ConversationState.from_json(raw) if raw else ConversationState(session_id=session_id)

    async def put(self, state: ConversationState) -> None:
        self._data[state.session_id] = state.to_json()


class RedisConversationStore(ConversationStore):
    def __init__(self, redis, ttl_seconds: int = 7 * 86400, prefix: str = "conv:") -> None:
        self.redis, self.ttl, self.prefix = redis, ttl_seconds, prefix

    async def get(self, session_id: str) -> ConversationState:
        raw = await self.redis.get(self.prefix + session_id)
        return ConversationState.from_json(raw) if raw else ConversationState(session_id=session_id)

    async def put(self, state: ConversationState) -> None:
        await self.redis.set(self.prefix + state.session_id, state.to_json(), ex=self.ttl)
