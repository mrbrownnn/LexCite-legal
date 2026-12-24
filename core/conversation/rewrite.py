"""Bước 1: hiểu câu hỏi — viết lại, phân loại, trích thực thể, phát hiện thiếu dữ kiện. Một lệnh gọi LLM nhỏ.

Khi LLM lỗi (hoặc chạy offline) dùng heuristic: vẫn bắt được tham chiếu "Điều N ..." và mốc thời gian
"năm 2020", "trước năm 2021", "ngày 15/3/2020" để tra cứu đúng văn bản có hiệu lực tại thời điểm đó.

Câu hỏi tiếng Anh: LLM trả truy vấn tiếng Việt; heuristic dùng bảng thuật ngữ EN_VI (translate_query) để có
truy vấn tiếng Việt cho BM25/rerank, và bắt "Article 35 of the Labour Code", "in 2020", "before 2021".
"""
from __future__ import annotations

import logging
import re
from datetime import date

from core.conversation.memory import ConversationState, parse_as_of
from core.generation.prompts import LANG_NAMES, SYSTEM_UNDERSTAND
from core.i18n_messages import norm_lang
from core.llm import LLM, QueryUnderstanding, UsageRecord
from core.retrieval.lookup import RE_DIRECT_EN
from core.retrieval.synonyms import english_content_words, translate_query
from core.security.spotlight import escape_tags
from core.text.lang import detect_lang

log = logging.getLogger(__name__)

RE_GREETING = re.compile(
    r"^\s*(xin chào|chào|hello|hi|hey|good (?:morning|afternoon|evening)|thank you|cảm ơn|cám ơn|thanks?)\b"
    r"[\s!.,]*\w{0,10}[\s!.]*$", re.IGNORECASE
)

_DOC_KIND = r"(?:Bộ luật|Luật|Nghị định|Thông tư(?: liên tịch)?|Nghị quyết|Quyết định|Pháp lệnh|Hiến pháp)"
RE_ARTICLE_REF = re.compile(
    r"(?:(?:điểm\s+[a-zđ]\s+)?khoản\s+\d+\s+)?Điều\s+\d+[a-zđ]?(?:\s+(?:của\s+)?(" + _DOC_KIND + r"))?",
    re.IGNORECASE,
)
_RE_WORD = re.compile(r"\s+([^\s,.;:?!()]+)")
# Từ kết thúc tên văn bản trong câu hỏi ("Điều 35 Bộ luật Lao động quy định gì?").
_STOP_WORDS = {
    "và", "hoặc", "quy", "thì", "có", "là", "về", "cho", "khi", "nếu", "được", "phải", "không", "như",
    "gì", "nào", "thế", "bao", "ra", "sao", "nói", "ghi", "áp", "hiện", "mới", "cũ", "đã", "đang", "này",
}
RE_DOC_NUMBER = re.compile(r"\b\d{1,4}/\d{4}/[A-ZĐ0-9\-]+\b")
RE_DATE_DMY = re.compile(r"\b(?:ngày\s+)?(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b", re.IGNORECASE)
RE_BEFORE_YEAR = re.compile(r"\btrước\s+(?:năm\s+)?(\d{4})\b", re.IGNORECASE)
RE_YEAR = re.compile(r"\b(?:vào\s+|trong\s+|hồi\s+|từ\s+|đầu\s+|cuối\s+|giữa\s+)?năm\s+(\d{4})\b", re.IGNORECASE)
# "Bộ luật Lao động năm 2019" là tên văn bản, không phải mốc thời gian.
RE_DOC_NAME_TAIL = re.compile(_DOC_KIND + r"[^,.;:?!]{0,40}$", re.IGNORECASE)
# Tiếng Anh: "before 2021", "in 2020", "during 2019", "as of 2018" ("Labour Code 2019" là tên văn bản).
RE_EN_BEFORE_YEAR = re.compile(r"\bbefore\s+(?:the\s+year\s+)?(\d{4})\b", re.IGNORECASE)
RE_EN_YEAR = re.compile(r"\b(?:in|during|as of|back in)\s+(?:the\s+year\s+)?(\d{4})\b", re.IGNORECASE)
RE_EN_DOC_NAME_TAIL = re.compile(r"\b(?:code|law|decree|circular|resolution)\b[^,.;:?!]{0,20}$", re.IGNORECASE)
# Người dùng hỏi về thời điểm hiện tại: chỉ khi đó ngày model trả về bằng hôm nay mới được đè ngày áp dụng đã chọn.
RE_NOW = re.compile(r"\b(?:hiện nay|hiện tại|hiện hành|bây giờ|hôm nay|năm nay|lúc này|now|nowadays|currently|current"
                    r"|today|this year|at present|presently)\b", re.IGNORECASE)


def build_understand_input(state: ConversationState, question: str, fields: list[str], today: date,
                           lang: str = "vi") -> str:
    parts = [
        f"Hôm nay: {today.isoformat()}",
        f"Ngôn ngữ trả lời: {LANG_NAMES[norm_lang(lang)]}",
        f"Các lĩnh vực có dữ liệu: {', '.join(fields) or 'chưa rõ'}",
    ]
    if selected := parse_as_of(state.as_of_date):
        parts.append(f"Ngày áp dụng đang chọn: {selected.isoformat()}")
    if state.user_facts:
        parts.append("Dữ kiện người dùng đã cho: " + "; ".join(state.user_facts))
    if state.active_provisions:
        parts.append("Điều khoản đã trích ở lượt trước: " + ", ".join(state.active_provisions))
    # Lịch sử và câu hỏi là dữ liệu không tin cậy: thoát chuỗi giống thẻ để không giả được </cau_hoi_moi>, <nguon>.
    if state.messages or state.summary:
        parts.append("<lich_su>\n" + escape_tags(state.history_text()) + "\n</lich_su>")
    parts.append(f"<cau_hoi_moi>\n{escape_tags(question)}\n</cau_hoi_moi>")
    return "\n\n".join(parts)


def detect_article_refs(question: str) -> list[str]:
    """"khoản 2 Điều 35 Bộ luật Lao động" -> nguyên cụm; tên văn bản dừng ở từ nối hoặc dấu câu."""
    refs: list[str] = []
    for m in RE_ARTICLE_REF.finditer(question):
        ref, pos = m.group(0), m.end()
        if m.group(1):  # có loại văn bản -> nối thêm tối đa 5 từ của tên
            for _ in range(5):
                w = _RE_WORD.match(question, pos)
                if not w or w.group(1).lower() in _STOP_WORDS or w.group(1).lower() == "điều":
                    break
                ref, pos = ref + " " + w.group(1), w.end()
        refs.append(ref.strip())
    refs += [m.group(0).strip() for m in RE_DIRECT_EN.finditer(question)]
    return list(dict.fromkeys(refs))


def detect_as_of(question: str, today: date | None = None) -> str:
    """Mốc thời gian người dùng nêu -> YYYY-MM-DD, hoặc "" nếu không có / là năm hiện tại trở đi."""
    today = today or date.today()
    m = RE_DATE_DMY.search(question)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    m = RE_BEFORE_YEAR.search(question)
    if m and 1945 < int(m.group(1)) <= today.year:
        return date(int(m.group(1)) - 1, 12, 31).isoformat()
    for m in RE_YEAR.finditer(question):
        if RE_DOC_NAME_TAIL.search(question[: m.start()]):
            continue
        year = int(m.group(1))
        if 1945 < year < today.year:
            return date(year, 12, 31).isoformat()
    m = RE_EN_BEFORE_YEAR.search(question)
    if m and 1945 < int(m.group(1)) <= today.year:
        return date(int(m.group(1)) - 1, 12, 31).isoformat()
    for m in RE_EN_YEAR.finditer(question):
        if RE_EN_DOC_NAME_TAIL.search(question[: m.start()]):
            continue
        year = int(m.group(1))
        if 1945 < year < today.year:
            return date(year, 12, 31).isoformat()
    return ""


def heuristic_understanding(question: str, today: date | None = None) -> QueryUnderstanding:
    """Phương án khi không có LLM: không viết lại, chỉ phân loại thô và bắt tham chiếu/mốc thời gian.

    Câu hỏi tiếng Anh: câu hỏi độc lập là chuỗi thuật ngữ tiếng Việt (translate_query) để reranker và cache
    làm việc trên tiếng Việt; câu gốc vẫn nằm trong search_queries.
    """
    lang = detect_lang(question)
    intent = "greeting" if RE_GREETING.match(question) else "legal"
    if intent == "greeting":
        return QueryUnderstanding(standalone_question=question, intent=intent, search_queries=[question],
                                  detected_lang=lang)
    standalone, queries = question, [question]
    if lang == "en" and (vi := translate_query(question)):
        # Thuật ngữ tiếng Việt + từ nội dung tiếng Anh: reranker thấy cả phần câu hỏi chưa dịch được (để từ chối
        # đúng khi kho văn bản không nói tới), còn BM25 tìm bằng truy vấn tiếng Việt.
        standalone = " ".join([vi, *english_content_words(question)])
        queries = [vi, question]
    return QueryUnderstanding(
        standalone_question=standalone, intent=intent, search_queries=queries, detected_lang=lang,
        article_refs=detect_article_refs(question),
        doc_refs=list(dict.fromkeys(RE_DOC_NUMBER.findall(question))),
        as_of_date=detect_as_of(question, today),
    )


async def understand(
    llm: LLM, state: ConversationState, question: str, fields: list[str], today: date, lang: str = "vi"
) -> tuple[QueryUnderstanding, UsageRecord | None]:
    if RE_GREETING.match(question):
        return heuristic_understanding(question, today), None
    try:
        u, rec = await llm.understand(SYSTEM_UNDERSTAND, build_understand_input(state, question, fields, today, lang))
    except Exception as exc:  # noqa: BLE001 - lỗi LLM (kể cả LLMRefused/LLMUnavailable) không làm hỏng luồng
        log.warning("understand failed, using heuristic: %s", exc)
        return heuristic_understanding(question, today), getattr(exc, "usage", None)
    # Ngày do model trả về có thể sai định dạng: chuẩn hóa hoặc bỏ qua.
    parsed = parse_as_of(u.as_of_date)
    u.as_of_date = parsed.isoformat() if parsed else ""
    # Model hay điền ngày hôm nay khi câu hỏi không nêu mốc thời gian (nó tự thêm "hiện hành" khi viết lại), làm mất
    # ngày áp dụng người dùng đã chọn. Hôm nay là mặc định: chỉ giữ khi người dùng thật sự hỏi về hiện tại.
    if parsed == today and not RE_NOW.search(question):
        u.as_of_date = ""
    # Câu hỏi tiếng Anh: bảo đảm luôn có một truy vấn tiếng Việt cho BM25 kể cả khi model quên dịch.
    if detect_lang(question) == "en":
        u.detected_lang = "en"
        if (vi := translate_query(question)) and vi not in u.search_queries:
            u.search_queries = [*u.search_queries, vi]
    return u, rec
