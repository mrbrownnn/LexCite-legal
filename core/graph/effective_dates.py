"""Đọc ngày hiệu lực riêng của từng phần văn bản trong Điều "Hiệu lực thi hành" / "Quy định chuyển tiếp".

Mỗi câu "<phần> của <văn bản> này có hiệu lực / áp dụng / thực hiện <mốc>" cho một PartEffect:
  - kind="start": bắt đầu từ ngày `when`; kind="end": `when` là ngày đầu tiên không còn áp dụng;
  - sure=True: chủ ngữ chỉ gồm điều khoản và mốc là một ngày xác định -> đổi khoảng hiệu lực của điều khoản;
  - sure=False: câu giới hạn theo nội dung ("Quy định về mức doanh thu ... tại khoản 25 Điều 5") hoặc mốc phụ thuộc một sự
    kiện chưa biết ngày ("kể từ ngày Nghị định sửa đổi ... có hiệu lực"). Không đoán ngày: validity.py gắn nguyên văn câu
    vào điều khoản liên quan.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from core.graph.extract_edges import DOC_KIND, SO_HIEU, provision_id, scan_refs

_DATE = r"(?:\d{1,2})\s*(?:tháng|/)\s*(?:\d{1,2})\s*(?:năm|/)\s*(?:\d{4})"
RE_DATE = re.compile(r"(\d{1,2})\s*(?:tháng|/)\s*(\d{1,2})\s*(?:năm|/)\s*(\d{4})")
RE_DATED_ARTICLE = re.compile(
    r"^\s*(?:Hiệu lực|Điều khoản thi hành|(?:Quy định|Điều khoản)\s+chuyển tiếp|Chuyển tiếp)", re.IGNORECASE)
# Vị ngữ. Tên văn bản đứng ngay trước ("của Luật này", "Thông tư này", "ban hành kèm theo Luật này").
RE_PREDICATE = re.compile(
    r"\s*(?:(?:của|tại|thuộc|(?:ban hành\s+)?kèm theo)\s+)?(?:" + DOC_KIND + r")\s+này\s+(?:được\s+)?"
    r"(?P<verb>có hiệu lực(?:\s+thi hành)?|áp dụng|thực hiện)\s+(?:thống nhất\s+)?"
    r"(?:(?:kể\s+)?từ\s+ngày\s+(?P<start>" + _DATE + r")(?P<also>\s+và\s+theo\s+[^.;\n]+)?"
    r"|(?P<end>đến\s+(?:hết|trước)\s+ngày\s+" + _DATE + r")"
    r"|(?:kể\s+)?từ\s+ngày\s+(?P<event>(?:[^.;\n]|\.(?=\d))+)"
    r"|(?P<rule>theo\s+[^.;\n]+))")
_REF_WORD = (r"(?:các|điểm|khoản|điều|này|và|hoặc|quy định|nội dung|tại|(?:của|thuộc)(?=\s+(?:khoản|điều))|[,;]"
             r"|(?:mục\s+(?:\d+|[ivxlc]+)|chương\s+(?:\d+|[ivxlc]+)|phụ lục\s+(?:\d+|[ivxlc]+))\b"
             r"|\d+[a-zđ]?\b|[a-zđ]\d{0,2}\b)")
RE_PURE_PREFIX = re.compile(r"^(?:\s*" + _REF_WORD + r"(?![\w]))*\s*", re.IGNORECASE)
# "Danh mục ngành, nghề ... quy định tại Phụ lục IV [ban hành kèm theo]": chính là phụ lục đó.
RE_APPENDIX_NAME = re.compile(r"\b(?:Danh mục|Bảng|Biểu)\s[^.;]*?(?=Phụ lục\s+(?:[IVXLC]+|\d+)\b)")
RE_SECTION = re.compile(r"(?P<mucs>(?:Mục\s+(?:\d+|[IVXLC]+)(?:\s*(?:,|và)\s*)?)+)?\s*Chương\s+(?P<c>[IVXLC]+|\d+)\b")
RE_APPENDIX = re.compile(r"\bPhụ lục\s+([IVXLC]+|\d+)\b")
RE_REPEAL_ONLY = re.compile(r"^\s*Nội dung bãi bỏ\s+(?P<only>[^.;:]*?)\s+(?=quy định tại\s)")
# "Luật Đầu tư số 61/2020/QH14 ... hết hiệu lực ..., trừ Điều 7 và Danh mục ... Phụ lục IV ... hết hiệu lực kể từ ngày D".
RE_EXPIRY_EXCEPTION = re.compile(
    r"(?P<doc>" + SO_HIEU + r")[^\n]*?\bhết hiệu lực[^\n]*?[,;]\s*(?:trừ|riêng)\s+(?P<what>[^\n;]*?)\s+hết hiệu lực"
    r"(?:\s+thi hành)?\s+(?:kể\s+)?từ\s+ngày\s+(?P<d>" + _DATE + r")")
# "Chương V của Nghị định này hết hiệu lực theo quy định của Nghị định số A, Nghị định số B" (khoản 1 Điều 41 NĐ 54/2026):
# ngày hết hiệu lực của các văn bản được dẫn, nếu trùng nhau.
RE_ENDS_WITH_DOCS = re.compile(
    r"(?:^|(?<=[.;]\s))(?P<what>[^.;:\n]*?)\s+của\s+(?:" + DOC_KIND + r")\s+này\s+hết hiệu lực(?:\s+thi hành)?\s+theo\s+"
    r"(?:quy định\s+(?:của|tại)\s+)?(?P<docs>[^.;\n]*)")
RE_OWN_CLAUSE = re.compile(
    r"^\s*(?:\d+[a-zđ]?\.\s*)?(?:" + DOC_KIND + r")\s+này\s+có hiệu lực(?:\s+thi hành)?\s+(?:kể\s+)?từ\s+ngày\s+(" + _DATE + ")")

EventDate = Callable[[str], "date | None"]


@dataclass(frozen=True)
class PartEffect:
    """Một phần văn bản có ngày hiệu lực riêng. only: chỉ các đích sửa đổi / bãi bỏ này (None = toàn bộ phần đó)."""
    node_id: str
    when: date | None
    only: tuple[str, ...] | None = None
    kind: str = "start"
    sure: bool = True
    sentence: str = ""


def parse_date(text: str) -> date | None:
    m = RE_DATE.search(text or "")
    try:
        return date(int(m[3]), int(m[2]), int(m[1])) if m else None
    except ValueError:
        return None


def own_effective_date(text: str) -> date | None:
    """Ngày trong câu "Luật này có hiệu lực thi hành từ ngày ..."."""
    m = RE_OWN_CLAUSE.match(text or "")
    return parse_date(m.group(1)) if m else None


def _lower(text: str) -> str:
    return re.sub(r"\b(Điểm|Khoản|Các)\b", lambda m: m.group(0).lower(), text)


def _node_ids(doc_id: str, text: str, enclosing: str | None) -> list[tuple[str, bool]]:
    """(id, có phải chỉ một tiết của điểm đó không) của mọi điều khoản / Mục / Chương / phụ lục nêu trong text."""
    text = re.sub(r"\b([a-zđ])\.(\d)\b", r"\g<1>9\2", _lower(text))   # "điểm c.4": tiết, không có nút riêng
    out: list[tuple[str, bool]] = []
    for dieu, khoan, diem in scan_refs(text):
        if dieu == "này":
            if enclosing is None:
                continue
            dieu = enclosing
        part = bool(diem and re.fullmatch(r"[a-zđ]9\d", diem))
        out.append((provision_id(doc_id, dieu, khoan, diem[0] if part else diem), part))
    for m in RE_SECTION.finditer(text):
        mucs = re.findall(r"Mục\s+(\d+|[IVXLC]+)", m.group("mucs") or "")
        out += [(f"{doc_id}:C{m.group('c')}:M{x}", False) for x in mucs] or [(f"{doc_id}:C{m.group('c')}", False)]
    out += [(f"{doc_id}:PL{x}", False) for x in RE_APPENDIX.findall(text)]
    return list(dict.fromkeys(out))


def subject_parts(doc_id: str, subject: str, enclosing: str | None = None) -> list[tuple[str, bool]]:
    """(id, chắc chắn?) các điều khoản trong chủ ngữ. Không chắc chắn: câu chỉ nói về một phần nội dung của điều khoản."""
    out: list[tuple[str, bool]] = []
    # "... khoản 25 Điều 5 của Luật này và Điều 17": "của Luật này" khép phạm vi của "Quy định về mức doanh thu".
    for seg in re.split(r"\s+của\s+(?:" + DOC_KIND + r")\s+này\s*(?:,|và)\s*", subject):
        seg = RE_APPENDIX_NAME.sub("", re.sub(r"\([^()]*\)", " # ", seg))
        bare = re.sub(r"\b([a-zđ])\.(\d)\b", r"\1\2", seg)
        end = RE_PURE_PREFIX.match(bare).end()
        rest = bare[end:]
        cut = len(seg)
        if rest.strip():
            # phần đầu chỉ chắc chắn khi nội dung giới hạn thuộc vế sau ("Điều 13 và | việc sử dụng ... tại Điều 26")
            joined = re.search(r"(?:,|;|\bvà)\s*$", bare[:end])
            cut = len(seg) - len(rest) if joined else 0
        firm = _node_ids(doc_id, seg[:cut], enclosing)
        out += [(n, not part) for n, part in firm]
        out += [(n, False) for n, _ in _node_ids(doc_id, seg[cut:], enclosing)]
    return list(dict.fromkeys(out))


def part_effects(doc_id: str, text: str, enclosing: str | None = None, *, event_date: EventDate | None = None,
                 sections: dict[str, str] | None = None) -> list[PartEffect]:
    """Mọi mốc hiệu lực riêng trong một đoạn. event_date: ngày của một sự kiện ("Luật này được thông qua"), None nếu chưa
    biết. sections: id Chương -> tiêu đề, để nối câu chỉ nêu nội dung ("Các quy định về <tiêu đề Chương>")."""
    out: list[PartEffect] = []
    for line in (text or "").splitlines():
        pos = 0
        for m in RE_PREDICATE.finditer(line):
            subject = line[pos:m.start()]
            # chủ ngữ bắt đầu sau câu trước (". " / ": "); ";" chỉ ngăn hai câu khi vế trước đã có vị ngữ (pos > 0)
            subject = re.split(r"(?<!\d)[.:]\s+(?=\S)", subject)[-1]
            subject = re.sub(r"^[\s;,.]*(?:[“\"])?(?:\d+[a-zđ]?\.\s+|[a-zđ]\d*\)\s+)?", "", subject)
            pos = m.end()
            sentence = (subject + line[m.start():m.end()]).strip()
            only = None
            if r := RE_REPEAL_ONLY.match(subject):
                only = tuple(n[len(doc_id):] for n, _ in _node_ids(doc_id, r.group("only"), None))
                subject = subject[r.end():]
            kind, sure = "start", not m.group("also")
            # "thực hiện theo quy định của Chính phủ" không phải mốc hiệu lực; "có hiệu lực theo ...", "theo lộ trình ..." thì có
            if m.group("rule") and not (m.group("verb").startswith("có") or m.group("rule").startswith("theo lộ trình")):
                continue
            if m.group("end"):
                kind, when = "end", parse_date(m.group("end"))
                if when and re.match(r"đến\s+hết", m.group("end")):
                    when += timedelta(days=1)
            elif m.group("start"):
                when = parse_date(m.group("start"))
            else:
                when = event_date(m.group("event")) if m.group("event") and event_date else None
            if when is None and (m.group("start") or m.group("end")):
                continue   # ngày sai dạng trong bản nguồn
            parts = subject_parts(doc_id, subject, enclosing)
            if not parts and sections and kind == "end":
                low = subject.lower()
                parts = [(n, False) for n, title in sections.items() if _same_topic(title, low)]
            out += [PartEffect(n, when, only, kind, sure and ok and when is not None, sentence) for n, ok in parts]
        for m in RE_ENDS_WITH_DOCS.finditer(line):
            ends = {event_date(f"văn bản số {so} hết hiệu lực") if event_date else None
                    for so in re.findall(SO_HIEU, m.group("docs"))}
            when = ends.pop() if len(ends) == 1 else None
            if when:  # văn bản được dẫn có thể nêu ngoại lệ, nên chỉ gắn lưu ý
                out += [PartEffect(n, when, None, "end", False, m.group(0).strip())
                        for n, _ in subject_parts(doc_id, m.group("what"), enclosing)]
    return list(dict.fromkeys(out))


def _same_topic(title: str, subject: str) -> bool:
    """Chủ ngữ nhắc lại tiêu đề Chương, hoặc ít nhất 10 chữ đầu của nó."""
    words = title.lower().split()
    return len(words) >= 5 and " ".join(words[:10]) in subject


def expiry_exceptions(text: str) -> list[tuple[str, str, date]]:
    """(số hiệu văn bản bị thay thế, hậu tố id điều khoản, ngày hết hiệu lực riêng): phần của văn bản cũ còn áp dụng tới
    ngày khác ngày văn bản hết hiệu lực."""
    out = []
    for m in RE_EXPIRY_EXCEPTION.finditer(text or ""):
        what = re.sub(r"\s+(?:của|(?:ban hành\s+)?kèm theo)\s+(?:" + DOC_KIND + r")\b.*$", "", m.group("what"))
        when = parse_date(m.group("d"))
        if when:
            out += [(m.group("doc"), n, when) for n, sure in subject_parts("", re.sub(r"^quy định\s+", "", what)) if sure]
    return out


# ---------------------------------------------------------------- lưu ý gắn vào điều khoản
NOTE = "[Lưu ý hiệu lực:"
PART = "toàn bộ hoặc một phần nội dung trên"
RE_NOTE = re.compile(re.escape(NOTE) + r" (?:(?P<open>chưa xác định)|(?P<early>trước ngày)|" + PART
                     + r"[^.\]]*?(?P<side>từ ngày|đến hết ngày) (?P<d>\d{2}/\d{2}/\d{4}))")


def effect_note(pe: PartEffect, where: str, base_date: date | None = None) -> str:
    """Lưu ý kèm nguyên văn câu quy định, để người đọc và model không coi điều khoản là "còn hiệu lực" không điều kiện."""
    quote = f"{where}: “{pe.sentence}”.]"
    if pe.when is None:
        return f"{NOTE} chưa xác định được ngày bắt đầu áp dụng của {PART}. {quote}"
    if pe.kind == "end":
        return f"{NOTE} {PART} chỉ được thực hiện đến hết ngày {pe.when - timedelta(days=1):%d/%m/%Y}. {quote}"
    if base_date and pe.when < base_date:
        return f"{NOTE} trước ngày {base_date:%d/%m/%Y} chỉ một phần nội dung trên có hiệu lực. {quote}"
    return f"{NOTE} {PART} có hiệu lực từ ngày {pe.when:%d/%m/%Y}. {quote}"


def conditional_at(text: str, as_of: date) -> bool:
    """Điều khoản có lưu ý khiến nó không chắc chắn có hiệu lực toàn bộ tại as_of."""
    for m in RE_NOTE.finditer(text or ""):
        if m.group("open") or m.group("early"):
            return True
        when = parse_date(m.group("d"))
        if when and (as_of < when if m.group("side") == "từ ngày" else as_of > when):
            return True
    return False
