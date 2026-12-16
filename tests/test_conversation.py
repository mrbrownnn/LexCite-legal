from datetime import date

import pytest

from core.conversation import memory
from core.conversation.memory import (
    RECENT_TURNS,
    SUMMARIZE_EVERY,
    ConversationState,
    ConversationStore,
    RedisConversationStore,
    parse_as_of,
)
from core.conversation.rewrite import (
    build_understand_input,
    detect_article_refs,
    detect_as_of,
    heuristic_understanding,
    understand,
)
from core.llm import LLMUnavailable, QueryUnderstanding, UsageRecord
from core.llm_offline import OfflineLLM

TODAY = date(2026, 12, 16)


# ---------------------------------------------------------------------------- as_of
@pytest.mark.parametrize("raw,expected", [
    ("2020-12-31", date(2020, 12, 31)), ("2020", date(2020, 12, 31)), ("15/03/2020", date(2020, 3, 15)),
    ("2021-07-01T00:00:00", date(2021, 7, 1)), (" 2020-01-02 ", date(2020, 1, 2)),
    ("", None), ("abc", None), ("2020-13-45", None), ("31/02/2020", None), ("0001-01-01", None), (None, None),
])
def test_parse_as_of(raw, expected):
    assert parse_as_of(raw) == expected


def test_state_as_of_invalid_falls_back_to_today():
    s = ConversationState("s", as_of_date="not-a-date")
    assert s.as_of() == date.today()
    assert ConversationState("s", as_of_date="2020-12-31").as_of() == date(2020, 12, 31)


# ---------------------------------------------------------------------------- trimming / summary
def test_trim_and_summary_thresholds():
    s = ConversationState("s")
    for i in range(RECENT_TURNS):
        s.add_user(f"q{i}")
        s.add_assistant(f"a{i}", [f"p{i}"])
    assert len(s.messages) == RECENT_TURNS * 2 and not s.pending_summary and not s.needs_summary()
    s.add_user("q-next")
    assert len(s.messages) == RECENT_TURNS * 2 and [t.content for t in s.pending_summary] == ["q0"]
    while len(s.pending_summary) < SUMMARIZE_EVERY - 1:
        s.add_user("x")
    assert not s.needs_summary()
    s.add_user("y")
    assert s.needs_summary()
    assert s.messages[0].content != "q0"  # tin cũ nhất đã rời cửa sổ gần đây


def test_active_provisions_and_facts():
    s = ConversationState("s")
    s.add_assistant("a", [f"p{i}" for i in range(12)])
    assert s.active_provisions == [f"p{i}" for i in range(8)]
    s.add_assistant("b", [])
    assert len(s.active_provisions) == 8  # lượt không trích dẫn không xóa ngữ cảnh
    s.merge_facts(["f1", "f1", "", *[f"g{i}" for i in range(20)]])
    assert len(s.user_facts) == memory.MAX_FACTS and s.user_facts[-1] == "g19" and "" not in s.user_facts


def test_history_text_truncates_and_includes_summary():
    s = ConversationState("s", summary="đang hỏi về nghỉ việc")
    s.add_user("x" * 1000)
    h = s.history_text(max_chars=100)
    assert h.startswith("[Tóm tắt trước đó] đang hỏi về nghỉ việc") and "…" in h and len(h) < 300


def test_json_roundtrip_and_unknown_fields():
    s = ConversationState("s", as_of_date="2020-12-31", user_facts=["hợp đồng 12 tháng"])
    s.add_user("q")
    s.add_assistant("a", ["p1"])
    s2 = ConversationState.from_json(s.to_json())
    assert s2 == s
    raw = s.to_json()[:-1] + ', "future_field": 1}'
    assert ConversationState.from_json(raw.encode()) == s


# ---------------------------------------------------------------------------- stores
class FakeRedis:
    def __init__(self):
        self.data: dict[str, bytes] = {}
        self.ex: dict[str, int] = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value.encode() if isinstance(value, str) else value
        self.ex[key] = ex


async def test_redis_store_roundtrip_ttl_prefix():
    r = FakeRedis()
    store = RedisConversationStore(r, ttl_seconds=3600, prefix="t:")
    fresh = await store.get("abc")
    assert fresh.session_id == "abc" and fresh.messages == []
    fresh.add_user("xin chào")
    fresh.as_of_date = "2020-12-31"
    await store.put(fresh)
    assert list(r.data) == ["t:abc"] and r.ex["t:abc"] == 3600
    loaded = await store.get("abc")
    assert loaded == fresh  # bytes từ redis vẫn đọc được


async def test_memory_store_isolated_sessions():
    store = ConversationStore()
    a = await store.get("a")
    a.add_user("q")
    await store.put(a)
    assert (await store.get("b")).messages == []
    assert (await store.get("a")).messages[0].content == "q"


# ---------------------------------------------------------------------------- heuristic understanding
@pytest.mark.parametrize("q,expected", [
    ("Năm 2020 nghỉ việc phải báo trước bao nhiêu ngày?", "2020-12-31"),
    ("Hồi năm 2019 tôi bị sa thải thì sao?", "2019-12-31"),
    ("Trước năm 2021 quy định thế nào?", "2020-12-31"),
    ("trước 2021 thì sao", "2020-12-31"),
    ("Sự việc ngày 15/3/2020 áp dụng luật nào?", "2020-03-15"),
    ("Theo Bộ luật Lao động năm 2019 thì báo trước bao lâu?", ""),
    ("Năm 2026 lương tối thiểu là bao nhiêu?", ""),
    ("Nghỉ việc phải báo trước bao nhiêu ngày?", ""),
    ("ngày 31/02/2020 thì sao", ""),
])
def test_detect_as_of(q, expected):
    assert detect_as_of(q, TODAY) == expected


def test_detect_article_refs():
    refs = detect_article_refs("Điều 35 Bộ luật Lao động và khoản 2 Điều 36 quy định gì? Còn điều 5a?")
    assert refs[0].startswith("Điều 35 Bộ luật Lao động")
    assert "khoản 2 Điều 36" in refs and "điều 5a" in refs


def test_heuristic_understanding():
    u = heuristic_understanding("Năm 2020, Điều 35 Bộ luật Lao động 45/2019/QH14 quy định gì?", TODAY)
    assert u.intent == "legal" and u.as_of_date == "2020-12-31"
    assert u.article_refs and u.doc_refs == ["45/2019/QH14"] and u.search_queries == [u.standalone_question]
    g = heuristic_understanding("xin chào", TODAY)
    assert g.intent == "greeting" and g.as_of_date == "" and g.article_refs == []


class StubLLM:
    small_model = fallback_model = "stub"

    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, 0

    async def understand(self, system, user):
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.result, UsageRecord("stub", "understand")


async def test_understand_falls_back_on_llm_error():
    llm = StubLLM(exc=LLMUnavailable("down"))
    u, rec = await understand(llm, ConversationState("s"), "Điều 35 năm 2020?", [], TODAY)
    assert rec is None and u.as_of_date == "2020-12-31" and u.article_refs == ["Điều 35"]


async def test_understand_sanitizes_model_date():
    for raw, want in (("31/12/2020", "2020-12-31"), ("không rõ", ""), ("2020", "2020-12-31")):
        llm = StubLLM(QueryUnderstanding(standalone_question="q", intent="legal", as_of_date=raw))
        u, _ = await understand(llm, ConversationState("s"), "q", [], TODAY)
        assert u.as_of_date == want


async def test_greeting_skips_llm():
    llm = StubLLM(exc=AssertionError("must not call"))
    u, _rec = await understand(llm, ConversationState("s"), "cảm ơn bạn", [], TODAY)
    assert u.intent == "greeting" and llm.calls == 0


async def test_offline_llm_supports_past_as_of():
    state = ConversationState("s")
    user = build_understand_input(state, "Năm 2020 Điều 35 quy định gì?", ["lao_dong"], TODAY)
    u, rec = await OfflineLLM().understand("", user)
    assert u.as_of_date == "2020-12-31" and u.article_refs == ["Điều 35"] and rec.model == "offline"


def test_understand_input_contains_volatile_parts_not_system():
    s = ConversationState("s", user_facts=["lương 10 triệu"], active_provisions=["p1"])
    s.add_user("trước")
    text = build_understand_input(s, "mới", ["lao_dong"], TODAY)
    assert "Hôm nay: 2026-12-16" in text and "<lich_su>" in text and "<cau_hoi_moi>\nmới\n</cau_hoi_moi>" in text
