"""Trích cạnh của knowledge graph pháp luật bằng regex.

Cạnh có độ tin cậy thấp (câu khó, không xác định được văn bản đích) được trả
về trong `uncertain` để một LLM nhỏ xác nhận theo lô lúc nạp dữ liệu
(xem core/graph/llm_confirm.py). Không có lệnh gọi LLM nào lúc người dùng hỏi.

Các mẫu câu được nhận:
- SUA_DOI_BO_SUNG: "Sửa đổi, bổ sung điểm a và điểm b khoản 2 Điều 3 như sau:",
  "Sửa đổi, bổ sung khoản 1, khoản 2 và khoản 4 Điều 5", "Bổ sung khoản 3a vào sau khoản 3 Điều 10",
  "Bổ sung Điều 10a vào sau Điều 10"; thay cụm từ: "Thay thế cụm từ “A” bằng cụm từ “B” tại khoản 2 Điều 8"
  (cạnh có method="replace_phrase", evidence chứa câu gốc), "Bỏ cụm từ “A” tại ...".
- BAI_BO: "Bãi bỏ khoản 3 Điều 5 và Điều 7 của Thông tư số ...", "Bãi bỏ các Điều 3, 4 và 5",
  "Bãi bỏ Thông tư số X" (đích là cả văn bản), "khoản 2 Điều 5 Thông tư số X hết hiệu lực".
- THAY_THE: "Nghị định này thay thế Nghị định số X và Nghị định số Y", "Thông tư số X hết hiệu lực kể từ ...".
- HUONG_DAN: "hướng dẫn khoản 3 Điều 105 của Bộ luật Lao động" (cấp điều khoản),
  "quy định chi tiết một số điều của Bộ luật Lao động về ..." (cấp văn bản, không chắc chắn -> uncertain).
  Câu "Căn cứ ..." mô tả văn bản khác nên bị bỏ qua.
- DAN_CHIEU: "theo quy định tại khoản 1 Điều này" (Điều đang chứa câu), "điểm a khoản này",
  "quy định tại điểm a khoản 1 Điều 35 của Bộ luật này", "tại Điều 29 Luật Việc làm".
- DINH_NGHIA: khoản trong Điều "Giải thích từ ngữ", và câu “thuật ngữ” là ... ở bất kỳ đâu.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from core.ingest.parse_structure import OPEN_QUOTES, ParseResult
from core.models import Document, Edge, EdgeType, Node, NodeLevel
from core.text.normalize import fold_for_match

SO_HIEU = r"\d{1,4}/\d{4}/[A-ZĐ0-9]+(?:-[A-ZĐ0-9]+)*"
DOC_KIND = r"Bộ luật|Luật|Nghị định|Thông tư liên tịch|Thông tư|Nghị quyết|Quyết định|Pháp lệnh"
ID_NUM = r"\d+[a-z]?"
ID_DIEM = r"[a-zđ]\d{0,2}"

# Một cụm tham chiếu: "điểm a, b khoản 2, khoản 3 và khoản 4 Điều 5, 6 và 7" | "khoản 1 Điều này"
_LIST = r"(?:\s*(?:,|và|hoặc)\s*(?:(?:các\s+)?(?:điểm|khoản)\s+)?[\da-zđ]+\b)*"
REF_SPAN = (
    r"(?:(?:các\s+)?(?:điểm|khoản)\s+[\da-zđ]+\b" + _LIST + r"\s*,?\s*(?:của\s+)?)*"
    r"(?:các\s+)?Điều\s+(?:" + ID_NUM + r"\b|này\b)(?:\s*(?:,|và|hoặc)\s*(?:Điều\s+)?" + ID_NUM + r"\b(?!\s*(?:ngày|tháng|năm)))*"
)
# phần đuôi cho biết văn bản đích: "của Bộ luật này" | "của Luật Việc làm số 38/2013/QH13" | "Luật Việc làm"
DOC_TAIL = (
    r"(?:\s+(?:(?:của|tại|thuộc)\s+)?(?P<kind>" + DOC_KIND + r")"
    r"(?:\s+(?P<this>này)(?=[\s,;.()]|$)|(?P<name>[^,;.()]*?)(?:\s+số\s+(?P<so>" + SO_HIEU + r")|(?=[,;.()]|$))))?"
)
RE_DAN_CHIEU = re.compile(
    r"(?:quy định tại|theo quy định của|theo|tại|nêu tại|thuộc)\s+(?P<span>" + REF_SPAN + r")" + DOC_TAIL
)
RE_DAN_CHIEU_KHOAN_NAY = re.compile(
    r"(?:quy định tại|theo|tại|nêu tại|thuộc)\s+điểm\s+(?P<diems>" + ID_DIEM + r"(?:\s*(?:,|và|hoặc)\s*" + ID_DIEM
    + r")*)\s+(?:của\s+)?khoản\s+này\b"
)
RE_REF_TOKEN = re.compile(
    r"(?P<kw>điểm|khoản|Điều)\s+(?P<list>[\da-zđ]+\b(?:\s*(?:,|và|hoặc)\s*(?:(?:các\s+)?(?P=kw)\s+)?[\da-zđ]+\b)*)"
)
# "vào sau" / "vào trước" / "vào cuối"; "Bổ sung Điều 2a sau Điều 2" (NĐ 54/2026) thiếu "vào".
RE_INSERT = re.compile(r"\s+(?:vào\s+(?:sau|trước|cuối|đầu)\s+(?:của\s+)?|sau\s+(?=(?:các\s+)?(?:điểm|khoản|Điều)\s+[\da-zđ]))")
RE_SUA_DOI = re.compile(r"(?:[Ss]ửa đổi,?\s*bổ sung|[Ss]ửa đổi|[Bb]ổ sung)\s+(?:một số\s+)?(?P<body>[^:]*?)(?:\s+như sau)?\s*:")
# Câu dẫn của điểm/khoản con trong một khối "Sửa đổi, bổ sung một số điểm, khoản của Điều X như sau:"
# có thể không có dấu ":" ("1. Sửa đổi, bổ sung điểm c khoản 1 Điều 25" rồi nội dung ở dòng sau).
RE_SUA_DOI_CHILD = re.compile(
    r"(?:[Ss]ửa đổi,?\s*bổ sung|[Ss]ửa đổi|[Bb]ổ sung)\s+(?:một số\s+)?(?P<body>[^:]*?)(?:\s+như sau)?\s*(?::|\.?$)"
)
# Câu bị động (Luật 26/2012/QH13): "Khoản 2 và khoản 5 Điều 3 được sửa đổi, bổ sung như sau:".
_REF_START = r"(?:các\s+)?(?:[Đđ]iểm|[Kk]hoản|Điều)\s+\S"
RE_SUA_DOI_PASSIVE = re.compile(
    r"^(?P<body>" + _REF_START + r"[^:]*?)\s+(?:đã\s+)?được\s+(?:sửa đổi,?\s*bổ sung|sửa đổi|bổ sung)"
    r"(?:\s+như sau)?\s*(?::|\.?$)"
)
RE_BAI_BO_PASSIVE = re.compile(r"^(?P<body>" + _REF_START + r"[^.;:]*?)\s+(?:được|bị)\s+bãi bỏ")
# "Bộ luật Lao động số 49/2019/QH14" (lỗi đánh máy của bản gốc, đúng là 45/2019/QH14).
RE_NAMED_SO = re.compile(r"(?P<kind>" + DOC_KIND + r")(?P<name>[^,;.:()“”\"]*?)\s+số\s+(?P<so>" + SO_HIEU + r")")
RE_INSTRUCTION = re.compile(r"^(?:Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Thay|Bỏ)\b")
RE_ARTICLE_AMEND_TITLE = re.compile(r"^\s*(?:Sửa đổi,?\s*bổ sung|Sửa đổi|Bổ sung)\s+Điều\s+(\d+[a-z]?)\s*$")
RE_BAI_BO = re.compile(r"[Bb]ãi bỏ\s+(?P<body>[^.;:]*)")
_Q = r"[“\"](?P<{}>[^”\"]+)[”\"]"
RE_THAY_CUM_TU = re.compile(
    r"(?:[Tt]hay thế|[Tt]hay)\s+(?:cụm\s+)?từ\s+" + _Q.format("old") + r"\s+bằng\s+(?:cụm\s+)?từ\s+"
    + _Q.format("new") + r"\s+(?:tại|ở|trong)\s+(?P<body>[^.;:]*)"
)
RE_BO_CUM_TU = re.compile(r"[Bb]ỏ\s+(?:(?:các\s+)?(?:cụm\s+)?từ|đoạn)\s+" + _Q.format("old")
                          + r"\s+(?:tại|ở|trong)\s+(?P<body>[^.;:]*)")
# Các cụm từ tiếp theo trong cùng câu bỏ cụm từ: "Bãi bỏ cụm từ “A” tại khoản 1 Điều 16; cụm từ “B” tại khoản 5 Điều 17".
RE_BO_CUM_TU_MORE = re.compile(r"\s*[;,]\s*(?:và\s+)?(?:(?:bãi\s+)?bỏ\s+)?(?:cụm\s+)?từ\s+" + _Q.format("old")
                               + r"\s+(?:tại|ở|trong)\s+(?P<body>[^.;:]*)")
# "Bãi bỏ cụm từ / từ / đoạn “...” tại ...": bỏ chữ, không bãi bỏ cả điều khoản (cạnh replace_phrase lo phần này).
# "Bãi bỏ Mục 2 Chương IV của Luật Thương mại", "..., Chương VII": cạnh tới nút Mục / Chương (id như parse_structure:
# "<văn bản>:C<số Chương>[:M<số Mục>]"); apply_validity bãi bỏ mọi Điều thuộc nút đó.
RE_SECTION_REF = re.compile(r"(?<![\w/])(?:Mục\s+(?P<muc>\d+|[IVXLC]+)\s+(?:của\s+)?)?Chương\s+(?P<chuong>[IVXLC]+|\d+)\b")
RE_BAI_BO_PHRASE = re.compile(r"^\s*(?:các\s+)?(?:cụm\s+từ|từ|đoạn)\s")
RE_THAY_THE = re.compile(r"(?:" + DOC_KIND + r") này thay thế\s+(?P<body>[^.;]*)")
RE_HET_HIEU_LUC = re.compile(r"(?P<before>[^.;]*?)\bhết hiệu lực")
RE_HUONG_DAN = re.compile(
    r"(?:quy định chi tiết|hướng dẫn(?: thi hành)?|hướng dẫn chi tiết)\s+(?:và hướng dẫn thi hành\s+)?(?P<what>[^.;]*?)"
    r"\s+(?:của\s+)?(?P<kind>" + DOC_KIND + r")(?P<name>[^.;()]*?)(?:\s+số\s+(?P<so>" + SO_HIEU + r")|(?=[,;.()]|$))"
)
RE_SO_HIEU = re.compile(SO_HIEU)
# "X đã được sửa đổi, bổ sung một số điều theo Luật số A, Luật số B và Bộ luật số C": A, B, C là văn bản
# sửa đổi X, không phải văn bản bị thay thế/hết hiệu lực cùng X. Danh sách dừng ở "(" (… gọi chung là …).
RE_AMENDED_LIST = re.compile(
    r"đã\s+(?:được\s+)?sửa đổi(?:,?\s*bổ sung)?(?:\s+một số điều)?\s+(?:theo|bởi|tại)\s+"
    r"(?:(?:" + DOC_KIND + r")\s+(?:số\s+)?" + SO_HIEU + r"(?:\s+ngày\s+\d{1,2}(?:\s+tháng\s+\d{1,2}\s+năm\s+\d{4}|/\d{1,2}/\d{4}))?"
    r"\s*(?:,|và)?\s*)+"
)
RE_WHOLE_DOC = re.compile(r"^\s*(?:toàn bộ\s+)?(?:các\s+)?(?:" + DOC_KIND + r")\b")


def _drop_amended_lists(text: str) -> str:
    return RE_AMENDED_LIST.sub(" ", text)
RE_TERM = re.compile(r"^(?P<term>[^.:;]{2,80}?)\s+(?:là|được hiểu là|bao gồm)\s+")
RE_QUOTED_TERM = re.compile(
    r"^(?:Trong [^,]{3,80} này,\s*)?[“\"](?P<term>[^”\"]{2,80})[”\"]\s+(?:là|được hiểu là|bao gồm)\s+"
)

DocResolver = Callable[[str, str | None], str | None]
"""(tên văn bản, số hiệu?) -> doc_id hoặc None."""

Ref = tuple[str, str | None, str | None]   # (Điều, khoản, điểm); Điều có thể là "này"


@dataclass
class ExtractResult:
    edges: list[Edge] = field(default_factory=list)
    uncertain: list[Edge] = field(default_factory=list)  # cần LLM nhỏ xác nhận


def provision_id(doc_id: str, dieu: str, khoan: str | None = None, diem: str | None = None) -> str:
    """Id điều khoản. Điểm con "a1" nằm dưới điểm "a": ...:K1:a:a1."""
    pid = f"{doc_id}:D{dieu.lower()}"
    if khoan:
        pid += f":K{khoan.lower()}"
    if diem:
        diem = diem.lower()
        if len(diem) > 1 and diem[1:].isdigit():
            pid += f":{diem[0]}"
        pid += f":{diem}"
    return pid


def _ids(kw: str, lst: str) -> list[str]:
    pat = ID_DIEM if kw == "điểm" else ID_NUM
    return re.findall(r"(?<![\w])(" + pat + r")\b", re.sub(r"\b(?:các|điểm|khoản|Điều|và|hoặc)\b", " ", lst))


def scan_refs(body: str) -> list[Ref]:
    """Mọi tham chiếu trong một cụm liệt kê.

    "điểm a và điểm b khoản 2 Điều 3"      -> (3,2,a), (3,2,b)
    "khoản 1, khoản 2 và khoản 4 Điều 5"    -> (5,1), (5,2), (5,4)
    "khoản 3 Điều 5 và Điều 7"             -> (5,3), (7)
    "các Điều 3, 4 và 5"                    -> (3), (4), (5)
    """
    body = re.sub(r"\bcác điều\b", "các Điều", body)  # "bãi bỏ ... các điều 31, 33, 242" (Luật 05/2017/QH14)
    out: list[Ref] = []
    pending_diems: list[str] = []
    groups: list[tuple[str, list[str]]] = []
    for m in RE_REF_TOKEN.finditer(body):
        kw = m.group("kw")
        ids = _ids(kw, m.group("list"))
        if not ids:
            continue
        if kw == "điểm":
            pending_diems = ids
        elif kw == "khoản":
            groups.append((ids[0], pending_diems))
            groups += [(k, []) for k in ids[1:]]
            pending_diems = []
        else:
            first = ids[0]
            if groups:
                for k, ds in groups:
                    out += [(first, k, d) for d in ds] if ds else [(first, k, None)]
            elif pending_diems:
                out += [(first, None, d) for d in pending_diems]
            else:
                out.append((first, None, None))
            out += [(d, None, None) for d in ids[1:]]
            groups, pending_diems = [], []
    # "Điều này" không bắt được bởi RE_REF_TOKEN (không phải số)
    if not out and (m := re.search(r"(?:khoản\s+(" + ID_NUM + r")\s+)?Điều\s+này\b", body)):
        dm = re.search(r"điểm\s+(" + ID_DIEM + r")\s+(?:của\s+)?khoản", body)
        out.append(("này", m.group(1), dm.group(1) if dm and m.group(1) else None))
    return out


def _insertion_refs(body: str) -> list[Ref] | None:
    """"khoản 3a vào sau khoản 3 Điều 10" -> [(10, 3a)]; "điểm đ vào cuối khoản 2 Điều 5" -> [(5, 2, đ)]."""
    m = RE_INSERT.search(body)
    if not m:
        return None
    new, anchor = body[:m.start()], body[m.end():]
    if "Điều" in new:
        return scan_refs(new)
    anchors = scan_refs(anchor)
    if not anchors:
        return None
    a_dieu, a_khoan, _ = anchors[0]
    out: list[Ref] = []
    for t in RE_REF_TOKEN.finditer(new):
        for x in _ids(t.group("kw"), t.group("list")):
            out.append((a_dieu, x, None) if t.group("kw") == "khoản" else (a_dieu, a_khoan, x))
    return out


def _refs_in(body: str, this_doc: str, default_doc: str | None, resolve: DocResolver,
             enclosing_dieu: str | None = None) -> list[str]:
    """Mọi tham chiếu điều khoản trong một cụm, gồm dạng liệt kê và dạng chèn ("vào sau")."""
    tail_doc = default_doc
    # Văn bản đích chung của cả cụm (thường nằm ở cuối: "... của Thông tư số 111/2013/TT-BTC").
    if so := RE_SO_HIEU.search(body):
        tail_doc = resolve("", so.group(0)) or so.group(0)
    elif re.search(r"\b(?:" + DOC_KIND + r") này\b", body):
        tail_doc = this_doc
    if not tail_doc:
        return []
    refs = _insertion_refs(body)
    if refs is None:
        refs = scan_refs(body)
    out = []
    for dieu, khoan, diem in refs:
        if dieu == "này":
            if not enclosing_dieu:
                continue
            dieu, doc = enclosing_dieu, this_doc
        else:
            doc = tail_doc
        out.append(provision_id(doc, dieu, khoan, diem))
    return list(dict.fromkeys(out))


def _resolve_named(kind: str, name: str, so: str | None, resolve: DocResolver) -> str | None:
    if so:
        return resolve("", so) or so
    if s := RE_SO_HIEU.search(name or ""):
        return resolve("", s.group(0)) or s.group(0)
    return resolve(f"{kind}{name or ''}".strip(), None)


def _resolve_target_doc(m: re.Match, this_doc: str, default_doc: str | None, resolve: DocResolver) -> str | None:
    gd = m.groupdict()
    if gd.get("this"):
        return this_doc
    if gd.get("kind"):
        return _resolve_named(gd["kind"], gd.get("name") or "", gd.get("so"), resolve)
    return default_doc


def _first_line(text: str) -> str:
    return _strip_quotes((text or "").split("\n", 1)[0])


RE_OF_DOC = re.compile(r"của\s+(?P<kind>" + DOC_KIND + r")(?P<name>[^,;.:()“”\"]*)")
# Điều "Hiệu lực thi hành" / chuyển tiếp / tổ chức thực hiện: không bao giờ là câu dẫn sửa đổi điều khoản.
RE_EFFECT_ARTICLE = re.compile(
    r"^\s*(?:Hiệu lực|Điều khoản thi hành|(?:Quy định|Điều khoản)\s+chuyển tiếp|Tổ chức thực hiện"
    r"|Trách nhiệm thi hành)", re.IGNORECASE)
RE_NAME_TAIL = re.compile(r"\s+(?:như sau|số\s+\S|đã\s+(?:được\s+)?sửa đổi|được\s+sửa đổi|ngày\s+\d).*$")
RE_SCOPE_ARTICLE = re.compile(r"^\s*Phạm vi điều chỉnh", re.IGNORECASE)
RE_AMEND_ARTICLE = re.compile(r"^\s*(?:Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Thay|Bỏ)\b")
RE_AMENDING_TITLE = re.compile(r"\b(?:[Ss]ửa đổi|[Bb]ổ sung|[Bb]ãi bỏ|[Tt]hay thế)\b")
# Khoản liệt kê các quy định hết hiệu lực / bị bãi bỏ ở các điểm con:
# "3. Các quy định sau đây hết hiệu lực kể từ ...:" + "b) Khoản 3 Điều 18; ... của Nghị định số 101/2024/NĐ-CP;"
RE_LIST_REPEAL = re.compile(r"sau đây\s+(?:hết hiệu lực|bị bãi bỏ)|[Bb]ãi bỏ\s+(?:các|một số)\s+[^.;:]*sau đây")


def external_doc_id(kind: str, name: str) -> str:
    """Id giữ chỗ cho văn bản được nêu tên nhưng không có trong corpus (không có số hiệu): "ext/Luật Lưu trữ"."""
    return "ext/" + re.sub(r"\s+", " ", f"{kind} {name}").strip()


def _named_target(txt: str, doc: Document, resolve: DocResolver) -> str | None:
    """Văn bản (khác văn bản đang xét) mà một câu dẫn / tiêu đề sửa đổi nêu đích danh, None nếu không nêu.

    "... Điều 197 của Luật Nhà ở số 27/2023/QH15"            -> 27/2023/QH15 (theo số hiệu)
    "Sửa đổi, bổ sung một số điều của Luật Lưu trữ"           -> doc_id khớp tên, hoặc "ext/Luật Lưu trữ"
    "... của Luật Kế toán số 88/2015/QH13 đã được sửa đổi, bổ sung một số điều theo Luật số 38/2019/QH14"
                                                              -> 88/2015/QH13 (bỏ danh sách văn bản sửa đổi)
    """
    t = _drop_amended_lists(txt or "")
    for m in RE_SO_HIEU.finditer(t):
        if m.group(0) != doc.doc_id:
            return resolve("", m.group(0)) or m.group(0)
    for m in RE_OF_DOC.finditer(t):
        name = RE_NAME_TAIL.sub("", m.group("name")).strip()
        if not name or name.startswith("này"):
            continue
        r = resolve(f"{m.group('kind')} {name}", None)
        if r == doc.doc_id:
            continue
        return r or external_doc_id(m.group("kind"), name)
    return None


def _amend_target_doc(node: Node, parents: list[Node], doc: Document, preamble: str,
                      resolve: DocResolver) -> str | None:
    """Văn bản bị sửa đổi bởi một câu dẫn.

    Tìm từ trong ra ngoài: câu dẫn của chính nút, rồi các nút cha (tiêu đề Điều, câu dẫn khoản, tiêu đề
    Chương/Mục). Nút gần nhất nêu tên văn bản quyết định — kể cả khi văn bản đó không có trong corpus (trả về
    số hiệu hoặc id "ext/..."), để Điều 2 của một luật sửa nhiều luật không rơi về luật ở Điều 1 / tên văn bản.
    Không nút nào nêu tên: văn bản bị sửa duy nhất (trường `amends` chính thức hoặc tên văn bản sửa đổi), rồi
    phần căn cứ. Văn bản sửa nhiều văn bản mà câu dẫn không nêu tên: None (không đoán).
    """
    for n in (node, *parents):
        heads = [n.title] if n.level != NodeLevel.KHOAN and n.level != NodeLevel.DIEM else []
        heads.append(_first_line(n.text))
        for h in heads:
            if h and (t := _named_target(fix_so_hieu_typos(h, resolve, tuple(doc.extra.get("amends") or ())),
                                         doc, resolve)):
                return t
    amends = [a for a in doc.extra.get("amends") or () if a != doc.doc_id]
    # "(đã được sửa đổi bởi Nghị định số X)": văn bản sửa đổi văn bản bị sửa, không phải văn bản bị sửa thứ hai.
    title = _drop_amended_lists(re.sub(r"\([^)]*\)", " ", doc.title or ""))
    if not RE_AMENDING_TITLE.search(title):
        # "Nghị định quy định chi tiết ... Nghị quyết số 254/2025/QH15": văn bản được hướng dẫn, không phải bị sửa.
        title = ""
    title_named = []
    for m in RE_SO_HIEU.finditer(title):
        if m.group(0) != doc.doc_id:
            title_named.append(resolve("", m.group(0)) or m.group(0))
    if not title_named:
        for m in RE_OF_DOC.finditer(title):
            # "Luật sửa đổi ... của Bộ luật Lao động, Luật Lưu trữ và Luật Việc làm": tên văn bản đầu tiên +
            # số văn bản được liệt kê (dấu phẩy / "và" trước một loại văn bản).
            rest = title[m.start("kind"):]
            parts = re.split(r"\s*(?:,|\bvà\b)\s*(?=(?:" + DOC_KIND + r")\b)", rest)
            for part in parts:
                pm = re.match(r"(?P<kind>" + DOC_KIND + r")(?P<name>.*)", part)
                name = RE_NAME_TAIL.sub("", pm.group("name")).strip() if pm else ""
                if name and not name.startswith("này"):
                    r = resolve(f"{pm.group('kind')} {name}", None)
                    if r != doc.doc_id:
                        title_named.append(r or external_doc_id(pm.group("kind"), name))
            break
    title_named = list(dict.fromkeys(title_named))
    if len(title_named) > 1 or len(amends) > 1:
        return None
    if title_named:
        return title_named[0]
    if amends:
        return amends[0]
    # Phần căn cứ thường liệt kê nhiều văn bản: ưu tiên số hiệu có trong corpus.
    sos = [s for s in RE_SO_HIEU.findall(preamble or "") if s != doc.doc_id]
    for s in sos:
        if r := resolve("", s):
            return r
    return sos[0] if sos else None


def _lower_ref(body: str) -> str:
    """"Khoản 2 Điều 3" -> "khoản 2 Điều 3" (scan_refs nhận điểm/khoản viết thường)."""
    return re.sub(r"^(?:các\s+)?([ĐK])(iểm|hoản)\b", lambda m: m.group(0).lower(), body)


def fix_so_hieu_typos(text: str, resolve: DocResolver, confirmed: tuple[str, ...] | list[str]) -> str:
    """Sửa số hiệu sai trong bản gốc khi tên văn bản đi kèm + năm khớp một văn bản trong `confirmed`.

    "Bộ luật Lao động số 49/2019/QH14" -> "... số 45/2019/QH14" nếu 49/2019/QH14 không có trong corpus,
    "Bộ luật Lao động" trỏ tới 45/2019/QH14 (cùng năm 2019) và metadata chính thức (`amends` của văn bản
    đang xét) xác nhận 45/2019/QH14. Không đủ điều kiện thì giữ nguyên.
    """
    if not confirmed:
        return text

    def sub(m: re.Match) -> str:
        so = m.group("so")
        if resolve("", so):
            return m.group(0)
        cand = resolve(f"{m.group('kind')}{m.group('name')}".strip(), None)
        if cand and cand in confirmed and cand.split("/")[1:2] == so.split("/")[1:2]:
            return m.group(0)[: m.start("so") - m.start()] + cand
        return m.group(0)

    return RE_NAMED_SO.sub(sub, text)


def _preferring(resolve: DocResolver, prefer: tuple[str, ...], before) -> DocResolver:
    """Resolver ưu tiên văn bản bị sửa đổi chính thức (`amends`) và văn bản ban hành trước văn bản đang xét."""
    def r(name: str, so: str | None) -> str | None:
        try:
            return resolve(name, so, prefer=prefer, before=before)  # type: ignore[call-arg]
        except TypeError:  # resolver đơn giản (test) không nhận tham số phụ
            return resolve(name, so)
    return r


def extract_edges(parsed: ParseResult, doc: Document, resolve: DocResolver,
                  has_article: Callable[[str], bool] | None = None) -> ExtractResult:
    """`has_article(id Điều)`: Điều có trong corpus không (để gán dẫn chiếu không ghi tên văn bản của văn bản
    hướng dẫn về luật được hướng dẫn). Không truyền: coi như Điều của văn bản được hướng dẫn có tồn tại."""
    res = ExtractResult()
    by_id = parsed.by_id()
    this = doc.doc_id
    amends = tuple(doc.extra.get("amends") or ())
    resolve = _preferring(resolve, amends, doc.issued_date)

    def ancestors(n: Node) -> list[Node]:
        out = []
        while n.parent_id and (p := by_id.get(n.parent_id)) is not None:
            out.append(p)
            n = p
        return out

    def dieu_of(n: Node) -> Node | None:
        if n.level == NodeLevel.DIEU:
            return n
        return next((a for a in ancestors(n) if a.level == NodeLevel.DIEU), None)

    # --- Văn bản hướng dẫn: phần căn cứ + Điều 1 phạm vi điều chỉnh (bỏ câu "Căn cứ ...").
    guided: set[str] = set()
    scope_lines = parsed.preamble.splitlines()
    articles = parsed.articles()
    if articles:
        scope_lines += articles[0].full_text().splitlines()
    for line in scope_lines:
        if line.lstrip().startswith("Căn cứ"):
            continue
        for m in RE_HUONG_DAN.finditer(line):
            target_doc = _resolve_named(m.group("kind"), m.group("name") or "", m.group("so"), resolve)
            if not target_doc or target_doc == this:
                continue
            refs = _refs_in(m.group("what"), this, target_doc, resolve)
            refs = [r for r in refs if r.split(":")[0] == target_doc]
            targets = refs or [target_doc]
            for t in targets:
                e = Edge(this, t, EdgeType.HUONG_DAN, evidence=m.group(0)[:300], confidence=0.8 if refs else 0.6)
                (res.edges if refs else res.uncertain).append(e)
                guided.add(target_doc)
    guided.update(g for g in doc.extra.get("guides") or () if g != this)

    def implicit_target(dst: str, dieu_id: str | None, in_scope: bool) -> tuple[str | None, bool]:
        """Dẫn chiếu không ghi tên văn bản trong văn bản hướng dẫn: (đích, chắc chắn?).

        Trong Điều "Phạm vi điều chỉnh", hoặc khi Điều được dẫn không có trong văn bản này nhưng có trong luật
        được hướng dẫn, "khoản 5 Điều 118" là của luật được hướng dẫn (nếu chỉ có đúng một luật)."""
        art = ":".join(dst.split(":")[:2])
        if not guided or art == dieu_id or dst.split(":")[0] != this:
            return dst, True
        missing = art not in by_id
        if not (in_scope or missing):
            return dst, True
        if len(guided) != 1:
            return dst, not missing
        g = next(iter(guided))
        g_dst = g + dst[len(this):]
        if has_article is not None and not has_article(g + art[len(this):]):
            return dst, not missing
        return g_dst, True

    # Khối sửa đổi nhiều điểm/khoản của một Điều: node_id -> id Điều bị sửa (ngữ cảnh cho câu dẫn con).
    container_ctx: dict[str, str] = {}

    def head_of(n: Node) -> str:
        h = _first_line(n.text or "")
        if n.level == NodeLevel.DIEU and not h.strip(" .;,") and (
                n.title.rstrip().endswith(":") or RE_INSTRUCTION.match(n.title)):
            h = n.title  # "Điều 1. Sửa đổi, bổ sung khoản 1 Điều 7 của Luật X" + nội dung trích ở dòng sau
        return h

    def quoted_follows(n: Node, h: str) -> bool:
        txt = (n.text or "").lstrip()
        if h == n.title:
            return txt[:1] in OPEN_QUOTES
        rest = txt.split("\n", 1)[1].lstrip() if "\n" in txt else ""
        return rest[:1] in OPEN_QUOTES

    for node in parsed.iter_nodes():
        if node.level not in (NodeLevel.DIEU, NodeLevel.KHOAN, NodeLevel.DIEM):
            continue
        text = node.text or ""
        # chỉ xét câu dẫn, không xét nội dung trích trong ngoặc kép;
        # Điều không có câu dẫn: tiêu đề "Điều 2. Sửa đổi, bổ sung Điều 5 của Luật X như sau:"
        head = fix_so_hieu_typos(head_of(node), resolve, amends)
        dieu = dieu_of(node)
        enclosing = dieu.number if dieu is not None else None
        parents = ancestors(node)
        amending = False
        ctx = next((container_ctx[p.node_id] for p in parents if p.node_id in container_ctx), None)

        def amend_doc(node: Node = node, parents: list[Node] = parents) -> str | None:
            return _amend_target_doc(node, parents, doc, parsed.preamble, resolve)

        # --- Sửa đổi, bổ sung (chỉ ở văn bản sửa đổi; câu dẫn kết thúc bằng "như sau:").
        in_effect_article = dieu is not None and bool(RE_EFFECT_ARTICLE.match(dieu.title or ""))
        if (in_effect_article and node.level == NodeLevel.KHOAN and RE_SUA_DOI.match(head)
                and quoted_follows(node, head) and (nt := _named_target(head, doc, resolve))
                and not nt.startswith("ext/")):
            # Điều "Hiệu lực thi hành" có khoản sửa luật khác (khoản 4 Điều 102 Luật Đầu tư công 58/2024 sửa điểm a
            # khoản 4 Điều 67 Luật Đất đai): câu dẫn nêu đích danh văn bản bị sửa, nội dung mới trong ngoặc kép.
            in_effect_article = False
        m = None if in_effect_article else (RE_SUA_DOI.match(head) or RE_SUA_DOI_PASSIVE.match(head))
        if m is None and not in_effect_article and (ctx is not None or quoted_follows(node, head)):
            m = RE_SUA_DOI_CHILD.match(head)
        body = _lower_ref(m.group("body")) if m else ""
        if (m and ctx is None and "Điều" not in body and node.level == NodeLevel.DIEU
                and (tm := RE_ARTICLE_AMEND_TITLE.match(node.title or ""))):
            # "Điều 33. Sửa đổi, bổ sung Điều 30" + đoạn không đánh số "Sửa đổi, bổ sung khoản 2 như sau:" (NĐ 54/2026)
            body = f"{body} Điều {tm.group(1)}"
        if m and ctx is not None and "Điều" not in body:
            # "Bổ sung điểm g và điểm h vào sau điểm e khoản 1" trong khối sửa Điều 112 -> ... Điều 112
            body = f"{body} Điều {ctx.split(':D', 1)[1]}"
        if m and "Điều" in body:
            amending = True
            target_doc = ctx.split(":")[0] if ctx is not None and "Điều" not in m.group("body") else amend_doc()
            refs = _refs_in(body, this, target_doc, resolve) if target_doc else []
            refs = [r for r in refs if r.split(":")[0] != this]
            instr_children = [c for c in node.children if c.level in (NodeLevel.KHOAN, NodeLevel.DIEM)
                              and RE_INSTRUCTION.match(head_of(c))]
            dieu_refs = [r for r in refs if r.count(":") == 1]
            if instr_children and len(dieu_refs) == 1 and len(refs) == 1:
                # Khối chứa: không sửa cả Điều bằng các câu dẫn; từng điểm/khoản con mang cạnh riêng.
                container_ctx[node.node_id] = dieu_refs[0]
                refs = []
            elif re.search(r"\btiết\b", body):
                # "Sửa đổi tiết b.4 điểm b ...": tiết không phải nút riêng; không tự áp dụng lên cả điểm.
                for dst in refs:
                    res.uncertain.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=head[:300],
                                              confidence=0.4))
                refs = []
            else:
                for dst in refs:
                    res.edges.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=head[:300]))
            if not refs and node.node_id not in container_ctx and not re.search(r"\btiết\b", body):
                res.uncertain.append(Edge(node.node_id, f"?{m.group('body')[:80]}", EdgeType.SUA_DOI_BO_SUNG,
                                          evidence=head[:300], confidence=0.3))

        # --- Thay / bỏ cụm từ.
        raw_head = text.split("\n", 1)[0]
        for rx in (RE_THAY_CUM_TU, RE_BO_CUM_TU):
            for m in ([] if in_effect_article else rx.finditer(raw_head)):
                amending = True
                target_doc = amend_doc()
                segs = [m]
                while rx is RE_BO_CUM_TU and (nxt := RE_BO_CUM_TU_MORE.match(raw_head, segs[-1].end())):
                    segs.append(nxt)
                for sm in segs:
                    for dst in _refs_in(sm.group("body"), this, target_doc, resolve):
                        if dst.split(":")[0] != this:
                            res.edges.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG,
                                                  evidence=sm.group(0).lstrip(" ;,")[:300], method="replace_phrase"))
                if re.search(r"\bsau đây\b", m.group("body")) and not _refs_in(m.group("body"), this, target_doc, resolve):
                    # "Thay thế cụm từ “A” bằng cụm từ “B” tại các luật, nghị quyết sau đây:" + mỗi điểm con nêu
                    # điều khoản và văn bản đích ("a) Khoản 22 Điều 79 và khoản 1 Điều 202 của Luật Đất đai số ...").
                    for ch in node.children:
                        item = re.sub(r"^\s*[a-zđ]\d*\)\s*", "", _drop_amended_lists(_first_line(ch.text or "")))
                        for dst in _refs_in(_lower_ref(item), this, None, resolve):
                            if dst.split(":")[0] != this:
                                res.edges.append(Edge(ch.node_id, dst, EdgeType.SUA_DOI_BO_SUNG,
                                                      evidence=m.group(0)[:300], method="replace_phrase"))

        # --- Bãi bỏ.
        for m in [*RE_BAI_BO.finditer(head), *filter(None, [RE_BAI_BO_PASSIVE.match(head)])]:
            amending = True
            if "body" in m.re.groupindex and m.re is RE_BAI_BO and RE_BAI_BO_PHRASE.match(m.group("body")):
                continue
            body = _lower_ref(m.group("body"))
            target_doc = amend_doc() or this
            dsts = _refs_in(body, this, target_doc, resolve)
            if not dsts and not re.search(r"\b(?:Điều|khoản|điểm)\b", body) and RE_WHOLE_DOC.match(body):
                # "Bãi bỏ Thông tư số X": cả văn bản (không nhận "Bãi bỏ quy định về ... tại Phụ lục ... Luật X")
                dsts = [resolve("", so) or so for so in RE_SO_HIEU.findall(_drop_amended_lists(body))]
            sec_doc = _named_target(body, doc, resolve) or (target_doc if target_doc != this else None)
            if sec_doc and not sec_doc.startswith("ext/"):
                for sm in RE_SECTION_REF.finditer(_drop_amended_lists(body)):
                    sid = f"{sec_doc}:C{sm.group('chuong')}" + (f":M{sm.group('muc')}" if sm.group("muc") else "")
                    dsts.append(sid)
            for dst in dict.fromkeys(dsts):
                if dst.split(":")[0] != this:
                    res.edges.append(Edge(node.node_id, dst, EdgeType.BAI_BO, evidence=m.group(0)[:300]))

        # --- Thay thế / hết hiệu lực (điều khoản thi hành).
        for m in RE_THAY_THE.finditer(text):
            for so in RE_SO_HIEU.findall(_drop_amended_lists(m.group("body"))):
                dst = resolve("", so) or so
                if dst != this:
                    res.edges.append(Edge(this, dst, EdgeType.THAY_THE, evidence=m.group(0)[:300]))
        for m in RE_HET_HIEU_LUC.finditer(_strip_quotes(text)):
            before = _drop_amended_lists(m.group("before"))
            sos = [s for s in RE_SO_HIEU.findall(before) if s != this]
            if not sos:
                continue
            if re.search(r"\bĐiều\s+\d", before):  # điều khoản cụ thể hết hiệu lực = bãi bỏ
                for dst in _refs_in(before, this, None, resolve):
                    if dst.split(":")[0] != this:
                        res.edges.append(Edge(this, dst, EdgeType.BAI_BO, evidence=m.group(0)[:300], confidence=0.9))
                continue
            for so in sos:
                dst = resolve("", so) or so
                res.edges.append(Edge(this, dst, EdgeType.THAY_THE, evidence=m.group(0)[:300], confidence=0.9))

        # --- Điểm của khoản "Các quy định sau đây hết hiệu lực": mỗi điểm nêu điều khoản + văn bản bị bãi bỏ.
        par = by_id.get(node.parent_id) if node.level == NodeLevel.DIEM and node.parent_id else None
        if par is not None and RE_LIST_REPEAL.search(_first_line(par.text or "")):
            item = _drop_phrase_segments(_drop_amended_lists(re.sub(r"\([^)]*\)", " ", _first_line(text))))
            if RE_SO_HIEU.search(item) and re.search(r"\b(?:Điều|khoản|điểm)\b", item, re.IGNORECASE):
                amending = True
                for dst in _refs_in(_lower_ref(item), this, None, resolve):
                    if dst.split(":")[0] != this:
                        res.edges.append(Edge(node.node_id, dst, EdgeType.BAI_BO, evidence=item[:300], confidence=0.9))

        # --- Dẫn chiếu trong cùng văn bản hoặc sang văn bản khác (bỏ qua câu dẫn sửa đổi/bãi bỏ).
        if not amending:
            plain = _strip_quotes(text)
            in_scope = dieu is not None and bool(RE_SCOPE_ARTICLE.match(dieu.title or ""))
            # Trong Điều sửa đổi ("Điều 7. Thay thế ... cụm từ tại các nghị định ..."), dẫn chiếu không ghi tên văn bản
            # là của văn bản bị sửa mà Điều / khoản chứa nó nêu tên.
            in_amend_article = dieu is not None and bool(RE_AMEND_ARTICLE.match(dieu.title or ""))
            amended = amend_doc() if in_amend_article else None
            for m in RE_DAN_CHIEU.finditer(plain):
                tgt_doc = _resolve_target_doc(m, this, this, resolve)
                if not tgt_doc:
                    continue
                unqualified = not m.group("kind")
                for dst in _refs_in(m.group("span"), this, tgt_doc, resolve, enclosing):
                    sure = True
                    if unqualified and amended and amended != this and dst.split(":")[0] == this \
                            and ":".join(dst.split(":")[:2]) != (dieu.node_id if dieu is not None else None):
                        dst = amended + dst[len(this):]
                    elif unqualified:
                        dst, sure = implicit_target(dst, dieu.node_id if dieu is not None else None, in_scope)
                    if dst != node.node_id and not node.node_id.startswith(dst + ":"):
                        e = Edge(node.node_id, dst, EdgeType.DAN_CHIEU, evidence=m.group(0)[:300],
                                 confidence=1.0 if sure else 0.4)
                        (res.edges if sure else res.uncertain).append(e)
            khoan = node if node.level == NodeLevel.KHOAN else next(
                (a for a in parents if a.level == NodeLevel.KHOAN), None)
            if khoan is not None:
                for m in RE_DAN_CHIEU_KHOAN_NAY.finditer(plain):
                    for d in _ids("điểm", m.group("diems")):
                        dst = f"{khoan.node_id}:{d}"
                        if dst != node.node_id:
                            res.edges.append(Edge(node.node_id, dst, EdgeType.DAN_CHIEU, evidence=m.group(0)[:300]))

        # --- Định nghĩa: Điều "Giải thích từ ngữ", hoặc thuật ngữ trong ngoặc kép ở bất kỳ đâu.
        in_glossary = dieu is not None and "giải thích từ ngữ" in dieu.title.lower() and node.level == NodeLevel.KHOAN
        mt = RE_QUOTED_TERM.match(text) or (RE_TERM.match(text) if in_glossary else None)
        if term := (mt.group("term") if mt else None):
            term = fold_for_match(term.replace("*", "")).strip("\"' ")
            res.edges.append(Edge(node.node_id, f"term:{term}", EdgeType.DINH_NGHIA, evidence=text[:200]))

    res.edges = list(dict.fromkeys(res.edges))
    return res


RE_PHRASE_SEGMENT = re.compile(r"^\s*(?:[a-zđ]\d*\)\s*)?(?:(?:bãi\s+)?bỏ\s+)?(?:các\s+)?(?:cụm\s+từ|từ|đoạn)\b",
                               re.IGNORECASE)
RE_OF_DOC_TAIL = re.compile(r"\bcủa\s+(?:" + DOC_KIND + r")\b.*$")


def _drop_phrase_segments(item: str) -> str:
    """Bỏ các đoạn "bãi bỏ cụm từ ... tại khoản X Điều Y" (bỏ chữ, đã có cạnh replace_phrase) khỏi một mục liệt kê
    bãi bỏ, giữ phần "của Luật ..." để các đoạn bãi bỏ điều khoản thật còn lại vẫn biết văn bản đích."""
    out = []
    for seg in item.split(";"):
        if RE_PHRASE_SEGMENT.match(seg):
            m = RE_OF_DOC_TAIL.search(seg)
            seg = m.group(0) if m else ""
        out.append(seg)
    return ";".join(out)


def _strip_quotes(text: str) -> str:
    """Bỏ nội dung trong ngoặc kép (nội dung mới của văn bản sửa đổi) để không trích nhầm dẫn chiếu."""
    text = re.sub(r"“[^”]*(?:”|$)", " ", text, flags=re.DOTALL)
    return re.sub(r"\"[^\"]*(?:\"|$)", " ", text, flags=re.DOTALL)
