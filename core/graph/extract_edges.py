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
ID_NUM = r"\d+[a-zđ]?"
ID_DIEM = r"[a-zđ]\d{0,2}"

# Một cụm tham chiếu: "điểm a, b khoản 2, khoản 3 và khoản 4 Điều 5, 6 và 7" | "khoản 1 Điều này"
_LIST = r"(?:\s*(?:,|và|hoặc)\s*(?:(?:các\s+)?(?:điểm|khoản)\s+)?[\da-zđ]+\b)*"
REF_SPAN = (
    r"(?:(?:các\s+)?(?:điểm|khoản)\s+[\da-zđ]+\b" + _LIST + r"\s*,?\s*(?:của\s+)?)*"
    r"(?:các\s+)?Điều\s+(?:" + ID_NUM + r"\b|này\b)(?:\s*(?:,|và|hoặc)\s*(?:Điều\s+)?" + ID_NUM + r"\b(?!\s*(?:ngày|tháng|năm)))*"
)
# Nhiều cụm tham chiếu chung một văn bản ở cuối: "khoản 1 Điều 35 và điểm d khoản 2 Điều 36 của Bộ luật Lao động".
REF_SPANS = REF_SPAN + r"(?:\s*(?:[,;]|[,;]?\s*(?:và|hoặc))\s*(?:(?:quy định\s+)?tại\s+)?" + REF_SPAN + r")*"
# phần đuôi cho biết văn bản đích: "của Bộ luật này" | "của Luật Việc làm số 38/2013/QH13" | "Luật Việc làm".
# Tên văn bản dừng trước cụm tham chiếu / văn bản kế tiếp ("Luật Đất đai năm 2024 và khoản 8 Điều 3 Nghị quyết số ...").
_NAME = (r"(?:(?!\s+(?:và\s+|hoặc\s+)?(?:các\s+|tại\s+)?(?:điểm\s+[a-zđ]\d*\b|khoản\s+\d|Điều\s+\d|quy định\s+tại|(?:"
         + DOC_KIND + r")\s+(?:số\s+)?\d))[^,;.()])*?")
DOC_TAIL = (
    r"(?:\s+(?:(?:của|tại|thuộc)\s+)?(?P<kind>" + DOC_KIND + r")"
    r"(?:\s+(?P<this>này)(?=[\s,;.()]|$)|(?P<name>" + _NAME + r")(?:\s+số\s+(?P<so>" + SO_HIEU + r")"
    r"|(?=[,;.()]|$|\s+(?:và\s+|hoặc\s+)?(?:các\s+|tại\s+)?(?:điểm\s|khoản\s|Điều\s|quy định\s|(?:" + DOC_KIND + r")\s)))))?"
)
RE_DAN_CHIEU = re.compile(
    r"(?:quy định tại|theo quy định của|theo|tại|nêu tại|thuộc)\s+(?P<span>" + REF_SPANS + r")" + DOC_TAIL
)
# Phần tiếp theo của cùng một danh sách, sang văn bản khác: "..., khoản 1 Điều 77 Nghị định số 175/2024/NĐ-CP".
RE_DAN_CHIEU_MORE = re.compile(
    r"\s*(?:[,;]|[,;]?\s*(?:và|hoặc))\s*(?:(?:quy định\s+)?tại\s+)?(?P<span>" + REF_SPANS + r")" + DOC_TAIL
)
RE_DAN_CHIEU_KHOAN_NAY = re.compile(
    r"(?:quy định tại|theo|tại|nêu tại|thuộc)\s+điểm\s+(?P<diems>" + ID_DIEM + r"(?:\s*(?:,|và|hoặc)\s*" + ID_DIEM
    + r")*)\s+(?:của\s+)?khoản\s+này\b"
)
RE_REF_TOKEN = re.compile(
    r"(?P<kw>điểm|khoản|Điều)\s+(?P<list>[\da-zđ]+\b(?:\s*(?:,|và|hoặc)\s*(?:(?:các\s+)?(?P=kw)\s+)?[\da-zđ]+\b)*)"
    r"|(?P<nay>Điều\s+này)\b"
)
# "vào sau" / "vào trước" / "vào cuối"; "Bổ sung Điều 2a sau Điều 2" (NĐ 54/2026) thiếu "vào".
RE_INSERT = re.compile(r"\s+(?:vào\s+(?:sau|trước|cuối|đầu)\s+(?:của\s+)?|sau\s+(?=(?:các\s+)?(?:điểm|khoản|Điều)\s+[\da-zđ]))")
RE_SUA_DOI = re.compile(r"(?:[Ss]ửa đổi,?\s*bổ sung(?:,\s*bãi bỏ)?|[Ss]ửa đổi|[Bb]ổ sung)\s+(?:một số\s+)?(?P<body>[^:]*?)(?:\s+như sau)?\s*:")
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
RE_ARTICLE_AMEND_TITLE = re.compile(r"^\s*(?:Sửa đổi\s*,?\s*bổ sung|Sửa đổi|Bổ sung)\s+Điều\s+(\d+[a-zđ]?)\s*$")
# "Nội dung bãi bỏ Điều 24 ... quy định tại khoản 11 Điều 1 của Luật này có hiệu lực từ ..." chỉ định ngày hiệu lực.
RE_BAI_BO = re.compile(r"(?<!Nội dung )[Bb]ãi bỏ\s+(?P<body>(?:(?!;\s*(?:và\s+)?bãi bỏ\b)[^.:])*)")
_Q = r"[“\"](?P<{}>[^”\"]+)[”\"]"
# Một thao tác trên cụm từ. Các dạng gặp trong văn bản thật:
#   Thay thế / Sửa đổi cụm từ “A” bằng / thành [cụm từ] “B” tại <vị trí>
#   Thay thế cụm từ “A” tại <vị trí> thành cụm từ “B”
#   Bổ sung cụm từ “A” vào sau / vào trước cụm từ “B” tại <vị trí>
#   Bổ sung cụm từ “A” vào cuối <vị trí>
#   Bãi bỏ / Bỏ cụm từ / từ / đoạn “A” [tại <vị trí>]
# Vị trí là danh sách phân cách bằng ";" và dừng trước thao tác kế tiếp trong cùng câu ("...; cụm từ “C” tại ...").
_QUOTE = r"[“\"](?P<{}>[^”\"]+)[”\"]"
_PHRASE_VERB = r"[Tt]hay thế|[Tt]hay|[Ss]ửa đổi|[Bb]ổ sung|[Bb]ãi bỏ|[Bb]ỏ"
_PHRASE_LOC = (r"(?:(?!\s*[;,]?\s*(?:và\s+)?(?:(?:thay thế|thay|sửa đổi|bổ sung|bãi bỏ|bỏ)\s|(?:cụm\s+)?từ\s*[“\"])"
               r"|\.(?:\s|$))[^“”\":])*")
RE_PHRASE_OP = re.compile(
    r"(?:(?P<verb>" + _PHRASE_VERB + r")\s+)?(?:các\s+)?(?:cụm\s+từ|từ|đoạn)\s*" + _QUOTE.format("a")
    + r"(?:\s+(?:tại|ở|trong)\s+(?P<loc0>[^“”\";:]*?)(?=\s+(?:bằng|thành)\s))?"
    + r"(?:\s*(?P<rel>bằng|thành|(?:vào\s+)?(?:ngay\s+)?(?:sau|trước))\s*(?:(?:cụm\s+)?từ\s*)?" + _QUOTE.format("b") + r")?"
    + r"(?:\s*(?:,?\s*(?:tại|ở|trong)|(?P<end>vào\s+cuối))\s+(?P<loc>" + _PHRASE_LOC + r"))?")
RE_PHRASE_START = re.compile(r"^\s*(?:\d+[a-zđ]?\.\s*|[a-zđ]\d*\)\s*)?(?:" + _PHRASE_VERB + r")\s+(?:các\s+)?(?:cụm\s+)?từ\s*[“\"]")
MAX_APPENDIX_EVIDENCE = 1200  # validity đọc "... bằng Phụ lục II ban hành kèm theo Nghị định này" ở cuối câu
MAX_PHRASE_EVIDENCE = 4000  # validity đọc cụm từ cũ / mới từ evidence: không được cắt giữa cụm từ
# "Bãi bỏ Mục 2 Chương IV của Luật Thương mại", "..., Chương VII": cạnh tới nút Mục / Chương (id như parse_structure:
# "<văn bản>:C<số Chương>[:M<số Mục>]"); apply_validity bãi bỏ mọi Điều thuộc nút đó.
RE_SECTION_REF = re.compile(r"(?<![\w/])(?:Mục\s+(?P<muc>\d+|[IVXLC]+)\s+(?:của\s+)?)?Chương\s+(?P<chuong>[IVXLC]+|\d+)\b")
RE_BAI_BO_PHRASE = re.compile(r"^\s*(?:các\s+)?(?:cụm\s+từ|từ|đoạn)\s")
# "Thay thế Phụ lục II ban hành kèm theo Nghị định số X [bằng Phụ lục I ban hành kèm theo Nghị định này]": phụ lục cũ hết
# hiệu lực, phụ lục mới là phần của văn bản nguồn.
# Các thao tác khác trên phụ lục (xem _appendix_refs): "Bãi bỏ khoản 7 Điều 15 và Phụ lục I kèm theo Nghị định số X" là bãi bỏ
# cả phụ lục; "Bãi bỏ mục 4 Phụ lục XVIII", "Mẫu số 05, 06, 07 của Phụ lục I" chỉ đụng một phần (method="amend_appendix").
_APP_NUM = r"(?:[IVXLC]+|\d+)\b"
RE_APPENDIX = re.compile(
    r"\bPhụ lục\b(?:\s+(?:số\s+)?(?P<list>" + _APP_NUM + r"(?:\s*(?:,|và)\s*(?:(?:các\s+)?Phụ lục\s+(?:số\s+)?)?" + _APP_NUM + r")*))?")
RE_MARKER = re.compile(r"^\s*(?:\d+[a-zđ]?\.|[a-zđ]\d*\)|[-–])\s*")
# Vị trí bên trong phụ lục, không phải Điều / khoản của văn bản: "điểm a khoản 6 Mục III Phần IV Phụ lục I", "Điều 9 của Phụ lục XI".
RE_IN_APPENDIX = re.compile(
    r"(?:các\s+)?(?:(?:[Đđ]iểm|[Kk]hoản|Điều|[Mm]ục|[Pp]hần|[Nn]ội dung|[Ss]ố thứ tự|[Mm]ẫu(?:\s+số)?|[Tt]iểu mục|ghi chú)\s+[^\s,;]+"
    r"(?:\s*(?:,|và)\s*[\da-zđIVX]+\b)*\s+(?:của\s+|tại\s+|thuộc\s+)?)+(?=Phụ lục\b)")
RE_NEW_CONTENT = re.compile(r"\s+(?:bằng|thành)(?:\s|$)|\s+như sau\b")
# "Bãi bỏ các nội dung liên quan đến thuế thu nhập cá nhân đối với cá nhân kinh doanh hướng dẫn tại Điều 7, Điều 8, Điều 9 Thông
# tư số 111/2013/TT-BTC": điều khoản còn nguyên với các đối tượng khác, chỉ ghi chú (method="repeal_content").
RE_CONTENT_ONLY = re.compile(r"^\s*(?:các\s+)?(?:nội dung|quy định|hướng dẫn)\s+(?:có\s+)?liên quan\s+đến\b", re.IGNORECASE)
# "gạch đầu dòng thứ 1, gạch đầu dòng thứ 7 điểm a khoản 2, điểm a khoản 4 Điều 7": chỉ hai dòng của điểm a khoản 2.
RE_DASH_REF = re.compile(
    r"(?P<lead>(?:các\s+)?gạch đầu dòng\s+thứ\s+(?P<nums>\d+(?:\s*(?:,|và)\s*(?:gạch đầu dòng\s+)?(?:thứ\s+)?\d+)*)\s+"
    r"(?:của\s+|tại\s+)?)(?P<ref>(?:điểm\s+[a-zđ]\d*\s+)?khoản\s+\d+[a-zđ]?|điểm\s+[a-zđ]\d*)", re.IGNORECASE)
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
# Câu dẫn chỉ sửa một phần của điều khoản: nội dung trích không phải toàn văn điều khoản mới.
RE_PART_LEAD = re.compile(r"\b(?:đoạn mở đầu|đoạn đầu|khổ đầu|dẫn đề|câu dẫn|lời dẫn)\b")
RE_PART_TITLE = re.compile(r"^\s*(?:và\s+)?(?:tên|tiêu đề)\s+(?:của\s+)?[Đđ]iều\b")
RE_KHOAN_TITLE = re.compile(r"\b(?:tên|tiêu đề)\s+(?:của\s+)?khoản\s+(\d+[a-zđ]?)\b")
RE_TITLE_NOUN = re.compile(r"\btên\s+[Đđ]iều\b(?!\s+\d)")
RE_PART_APPEND = re.compile(r"^\s*(?:đoạn\s+)?vào cuối\b")
RE_PART_FRAGMENT = re.compile(r"\b(?:đoạn|khổ|gạch đầu dòng|công thức|nội dung giải thích)\b|\bđiểm\s+[a-zđ]\.\d")
RE_TIET = re.compile(r"(?<!chi )\btiết\b")  # "tiết b.4 điểm b", không phải "quy định chi tiết"
RE_LIST_LEAD = re.compile(r"^\s*(Thay thế|Bổ sung|Bãi bỏ|Bỏ)\s+(?:các|một số|điều)\b[^“\":]*(?:như sau|sau đây)\s*:\s*$")
# "Thay thế một số cụm từ tại Điều 8 như sau:": câu dẫn của các điểm con, chỉ nêu Điều / khoản bị sửa.
RE_PHRASE_CONTAINER = re.compile(
    r"^\s*(?:Thay thế|Bổ sung|Bãi bỏ|Bỏ)\s+(?:các|một số)\s+(?:cụm\s+)?từ\s+tại\s+(?P<body>[^“\":;]*?)(?:\s+như sau)?\s*:?\s*$")
RE_PHRASE_BODY = re.compile(r"^\s*(?:các\s+|một số\s+)*(?:cụm\s+)?từ\b")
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
    "điểm h khoản 1 và điểm đ khoản 2 Điều này" -> (này,1,h), (này,2,đ)
    """
    body = re.sub(r"\bcác điều\b", "các Điều", body)  # "bãi bỏ ... các điều 31, 33, 242" (Luật 05/2017/QH14)
    out: list[Ref] = []
    pending_diems: list[str] = []
    groups: list[tuple[str, list[str]]] = []
    for m in RE_REF_TOKEN.finditer(body):
        kw = m.group("kw")
        # "điểm h khoản 1 và điểm đ khoản 2 Điều này, Điều 24": "Điều này" khép nhóm điểm/khoản như một số Điều.
        ids = ["này"] if m.group("nay") else _ids(kw, m.group("list"))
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
        if t.group("nay"):
            continue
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


def _is_own_kind(kind: str, doc: Document) -> bool:
    """"Luật này" trong một Nghị định không phải là chính Nghị định đó."""
    own = str(doc.doc_type)
    if own in ("Bộ luật", "Luật"):
        return kind in ("Bộ luật", "Luật")
    return own not in _KINDS or kind.startswith(own)


def _resolve_target_doc(m: re.Match, doc: Document, default_doc: str | None, resolve: DocResolver,
                        guided: set[str]) -> str | None:
    gd = m.groupdict()
    if gd.get("this"):
        if _is_own_kind(gd["kind"], doc):
            return doc.doc_id
        # Nghị định chép lại câu chữ của luật ("theo quy định tại khoản 5 Điều 16 của Luật này", NĐ 252/2026): là luật
        # được hướng dẫn, nếu chỉ có một.
        laws = [g for g in guided if RE_LAW_ID.search(g)]
        return laws[0] if gd["kind"] in ("Bộ luật", "Luật") and len(laws) == 1 else None
    if gd.get("kind"):
        return _resolve_named(gd["kind"], gd.get("name") or "", gd.get("so"), resolve)
    return default_doc


_KINDS = tuple(DOC_KIND.split("|"))
RE_LAW_ID = re.compile(r"/QH\d+$")


def _complete(body: str, ctx: str | None) -> str:
    """Bổ sung phần còn thiếu của tham chiếu trong câu dẫn con từ khối chứa nó.

    ctx ...:D112 + "điểm g vào sau điểm e khoản 1" -> "... khoản 1 Điều 112"; ctx ...:D9:K1 + "điểm b" -> "điểm b khoản 1
    Điều 9"."""
    if ctx is None or "Điều" in RE_TITLE_NOUN.sub(" ", body):
        return body
    parts = ctx.split(":")
    if len(parts) > 2 and not re.search(r"\bkhoản\s+\d", body):
        body = f"{body} khoản {parts[2][1:]}"
    return f"{body} Điều {parts[1][1:]}"


def _part_method(body: str, dst: str = "") -> str:
    """method của cạnh sửa đổi: "regex" = nội dung trích là toàn văn mới của điều khoản; các giá trị khác xem Edge."""
    if (m := RE_KHOAN_TITLE.search(body)) and dst.endswith(f":K{m.group(1)}"):
        return "amend_lead"     # "tên của khoản 6 và điểm a khoản 6": khoản 6 chỉ đổi câu dẫn, giữ các điểm khác
    if RE_PART_LEAD.search(body):
        return "amend_lead"
    if RE_PART_TITLE.match(body) and not re.search(r"\bkhoản\s+\d", RE_PART_TITLE.sub("", body, count=1)):
        return "amend_title"    # "tên điều, khoản 1; bổ sung khoản 1a" sửa cả nội dung, không chỉ tên Điều
    if RE_PART_APPEND.match(body):
        return "amend_append"
    return "amend_fragment" if RE_PART_FRAGMENT.search(body) else "regex"


def _repeal_segments(body: str) -> list[str]:
    """Tách danh sách bãi bỏ theo ";": mỗi đoạn có thể nêu một văn bản; đoạn không nêu văn bản dùng văn bản của đoạn sau
    ("khoản 1 Điều 5; khoản 3 Điều 6 của Nghị định X"). Dừng ở thao tác khác ("; thay thế ...")."""
    out: list[str] = []
    for seg in body.split(";"):
        if re.match(r"\s*(?:và\s+)?(?:thay thế|sửa đổi|bổ sung)\b", seg):
            break
        out.append(seg)
    # "khoản 1; điểm c khoản 2; điểm a khoản 8 Điều 12": các đoạn trước là của Điều 12 nêu ở đoạn sau.
    dieu = khoan = ""
    for i in range(len(out) - 1, -1, -1):
        if RE_PHRASE_SEGMENT.match(out[i]):
            continue
        if d := re.search(r"\bĐiều\s+(?:" + ID_NUM + r"\b|này\b)", out[i]):
            dieu, khoan = d.group(0), ""
        elif dieu and not RE_APPENDIX.search(out[i]) and re.match(r"\s*(?:và\s+)?(?:các\s+)?(?:khoản|điểm)\s", out[i], re.IGNORECASE):
            if not re.search(r"\bkhoản\s", out[i], re.IGNORECASE):
                if not khoan:
                    continue
                out[i] = f"{out[i]} {khoan}"
            out[i] = f"{out[i]} {dieu}"
        else:
            continue
        khoan = k.group(0) if (k := re.search(r"\bkhoản\s+" + ID_NUM + r"\b", out[i])) else ""
    tail = ""
    for i in range(len(out) - 1, -1, -1):
        if m := RE_OF_DOC_TAIL.search(out[i]):
            tail = m.group(0)
        elif tail and not RE_SO_HIEU.search(out[i]):
            out[i] = f"{out[i]} {tail}"
    return out


def _section_ids(body: str, doc_id: str | None) -> list[str]:
    """"Chương III của Thông tư số X" -> ["X:CIII"]; expand_sections trải ra từng Điều."""
    if not doc_id or doc_id.startswith("ext/"):
        return []
    return [f"{doc_id}:C{m.group('chuong')}" + (f":M{m.group('muc')}" if m.group("muc") else "")
            for m in RE_SECTION_REF.finditer(_drop_amended_lists(body))]


@dataclass(frozen=True)
class AppendixRef:
    dst: str      # "<văn bản>:PL<n>"
    whole: bool   # cả phụ lục; False: một mục / dòng / mẫu trong phụ lục


def _appendix_refs(text: str, this: str, default_doc: str | None, resolve: DocResolver) -> list[AppendixRef]:
    """Các phụ lục (của văn bản khác) mà một câu dẫn bãi bỏ / thay thế / sửa đổi nêu.

    Cả phụ lục khi "Phụ lục ..." là một mục của danh sách ("khoản 7 Điều 15 và Phụ lục I"); một phần khi đứng sau vị trí
    bên trong nó ("Mẫu số 02 tại Phụ lục II", "mục 4 Phụ lục XX"). "Phụ lục" không đánh số có id như parse_structure: PL1."""
    text = re.sub(r"\bDanh mục\s*\((?=(?:các\s+)?Phụ lục\b)([^()]*)\)", r"\1", _drop_amended_lists(text))
    segs = re.sub(r"\([^()]*\)", " ", text).split(";")
    out: list[AppendixRef] = []
    doc = default_doc
    for seg in reversed(segs):
        found = list(RE_APPENDIX.finditer(seg))
        after = seg[found[-1].end():] if found else seg
        if so := RE_SO_HIEU.search(after):
            doc = resolve("", so.group(0)) or so.group(0)
        elif re.match(r"\s*(?:(?:ban hành\s+)?kèm theo\s+|của\s+)?(?:" + DOC_KIND + r") này\b", after):
            doc = this
        if not doc or doc == this or doc.startswith("ext/"):
            continue
        here: list[AppendixRef] = []
        in_locator = {m.end() for m in RE_IN_APPENDIX.finditer(seg)}
        for m in found:
            before = RE_MARKER.sub("", seg[:m.start()])
            whole = bool(re.search(r"(?:^\s*|,\s*|\bvà\s+|^\s*(?:Bãi bỏ|Bỏ|Thay thế|Sửa đổi(?:,?\s*bổ sung)?)\s+)(?:các\s+|toàn bộ\s+)?$",
                                   before, re.IGNORECASE)) and m.start() not in in_locator
            if not whole and m.start() not in in_locator and re.search(r"\bĐiều\s+\d", before):
                continue  # "... khoản 1 Điều 5 về mẫu biểu quy định tại Phụ lục II": chỉ mô tả
            for n in re.findall(_APP_NUM, m.group("list") or "") or ["1"]:
                here.append(AppendixRef(f"{doc}:PL{int(n) if n.isdigit() else n}", whole))
        out = here + out
    return list(dict.fromkeys(out))


def appendix_successors(evidence: str, src_doc: str) -> dict[str, str]:
    """Phụ lục mới của văn bản nguồn thay cho từng phụ lục cũ: "Thay thế Phụ lục I, Phụ lục II ban hành kèm theo Nghị định số X
    thành Phụ lục I, Phụ lục II ban hành kèm theo Nghị định này" -> {"I": "<nguồn>:PLI", "II": "<nguồn>:PLII"}."""
    parts = re.split(r"\s(?:bằng|thành|theo)\s+(?=(?:Danh mục\s*\(\s*)?(?:các\s+)?Phụ lục\b)", evidence, maxsplit=1)
    if len(parts) != 2 or not re.search(r"\b(?:" + DOC_KIND + r") này\b", parts[1]):
        return {}
    old, new = ([n for n in re.findall(_APP_NUM, m.group("list") or "") or ["1"]] if (m := RE_APPENDIX.search(p)) else []
                for p in (_flat_appendix_list(parts[0]), _flat_appendix_list(parts[1])))
    return {o: f"{src_doc}:PL{n}" for o, n in zip(old, new)} if len(old) == len(new) else {}


def _flat_appendix_list(text: str) -> str:
    return re.sub(r"\bDanh mục\s*\((?=(?:các\s+)?Phụ lục\b)([^()]*)\)", r"\1", text)


def _dash_repeals(item: str) -> tuple[str, list[tuple[str, Ref]]]:
    """Tách "gạch đầu dòng thứ N điểm X khoản Y" khỏi danh sách bãi bỏ: (danh sách giữ nguyên các điều khoản, [(câu, tham
    chiếu của điểm / khoản chứa các dòng đó)]). Người gọi loại các tham chiếu này khỏi phần bãi bỏ cả điểm / khoản."""
    found = []
    for m in RE_DASH_REF.finditer(item):
        if d := re.search(r"\bĐiều\s+" + ID_NUM + r"\b", item[m.end():]):
            refs = scan_refs(f"{m.group('ref').lower()} {d.group(0)}")
            found += [(f"Bãi bỏ {m.group(0)} {d.group(0)}", r) for r in refs[:1]]
    return RE_DASH_REF.sub(lambda m: m.group("ref"), item), found


def _first_line(text: str) -> str:
    return strip_quotes((text or "").split("\n", 1)[0])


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
# "3. Bãi bỏ quy định tại:", "3. Thông tư này bãi bỏ:", "4. Thông tư này bãi bỏ nội dung tại các Thông tư sau:".
RE_LIST_REPEAL = re.compile(
    r"sau đây\s+(?:sẽ\s+)?(?:hết hiệu lực|bị bãi bỏ)|[Bb]ãi bỏ\s+(?:các|một số)\s+[^.;:]*sau đây"
    r"|^\s*(?:\d+[a-zđ]?\.\s*)?(?:(?:(?:" + DOC_KIND + r") này\s+)?bãi bỏ|Bãi bỏ)(?P<what>\s+(?:các\s+|toàn bộ\s+)?(?:quy định|nội dung)"
    r"(?:\s+liên quan[^.;:]*?)?\s+tại(?:\s+các\s+(?:" + DOC_KIND + r")\s+sau(?:\s+đây)?)?)?\s*:\s*$")
RE_LIST_REPLACE = re.compile(r"(?:" + DOC_KIND + r") này thay thế(?:\s+các\s+(?:" + DOC_KIND + r"|văn bản)\s+sau(?:\s+đây)?)?\s*:\s*$")
# "Thông tư số 328/2016/TT-BTC được sửa đổi, bổ sung bởi khoản 10 Điều 1 Thông tư số 72/2021/TT-BTC"
RE_AMENDED_BY = re.compile(r"(?:đã\s+)?được\s+sửa đổi(?:,?\s*bổ sung)?\s+(?:theo|bởi|tại)\s+[^;]*?" + SO_HIEU)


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


@dataclass(frozen=True)
class PhraseOp:
    evidence: str   # nguyên văn thao tác (validity đọc lại cụm từ từ đây)
    loc: str        # vị trí áp dụng, "" = điều khoản của khối chứa


def _phrase_verb(text: str) -> bool:
    m = RE_PHRASE_OP.match(text.lstrip())
    return bool(m and m.group("verb"))


def phrase_ops(line: str) -> list[PhraseOp]:
    """Các thao tác cụm từ trong một câu dẫn. Thao tác không ghi vị trí dùng vị trí của thao tác liền sau
    ("Bổ sung cụm từ “A” vào trước cụm từ “B”, cụm từ “C” vào sau cụm từ “D” tại điểm h khoản 3 Điều 47")."""
    found: list[re.Match] = []
    for m in RE_PHRASE_OP.finditer(line):
        linked = found and re.fullmatch(r"\s*[,;]?\s*(?:và\s+)?(?:tại\s+)?", line[found[-1].end():m.start()])
        if m.group("verb") or linked:
            found.append(m)
    out: list[PhraseOp] = []
    verb = loc = ""
    verbs = []
    for m in found:
        verb = (m.group("verb") or verb).lower()
        verbs.append(verb)
    following: re.Match | None = None
    for m, verb in zip(reversed(found), reversed(verbs)):
        rel = m.group("rel") or ""
        own = (m.group("loc") or m.group("loc0") or "").strip(" ,;.")
        if (own and "Điều" not in own and following and ";" not in line[m.end():following.start()]
                and (dm := re.search(r"Điều\s+" + ID_NUM + r"\b", loc))):
            own = f"{own} {dm.group(0)}"  # "... tại điểm đ khoản 3, cụm từ “B” tại điểm g khoản 4 Điều 74"
        loc, following = own or loc, m
        if verb in ("thay thế", "thay", "sửa đổi") and rel not in ("bằng", "thành"):
            continue
        if verb == "bổ sung" and not (rel.endswith(("sau", "trước")) or m.group("end")):
            continue
        out.append(PhraseOp(m.group(0).strip(" ;,")[:MAX_PHRASE_EVIDENCE], loc))
    return out[::-1]


def instruction_lines(text: str) -> list[str]:
    """"Thay thế các cụm từ như sau:" + mỗi dòng "- Cụm từ “A” bằng cụm từ “B” tại ..." -> mỗi dòng thành một câu dẫn đủ
    động từ (NĐ 226/2025 Điều 7). Rỗng nếu không phải dạng liệt kê gạch đầu dòng."""
    first, _, rest = (text or "").partition("\n")
    m = RE_LIST_LEAD.match(first)
    items = [re.sub(r"^\s*[-–]\s*", "", ln) for ln in rest.split("\n") if re.match(r"\s*[-–]\s*\S", ln)] if m else []
    return [it if RE_INSTRUCTION.match(it) else f"{m.group(1)} {it[0].lower()}{it[1:]}" for it in items]


def _reference_groups(plain: str, doc: Document, resolve: DocResolver,
                      guided: set[str]) -> list[tuple[re.Match, str]]:
    """(cụm dẫn chiếu, văn bản đích) trong một đoạn. Phần trong ngoặc đơn được xét riêng, để "khoản 1 Điều 56 (đối với
    xe ô tô), khoản 2 Điều 56 (đối với xe máy) của Luật Trật tự ..." vẫn là một danh sách của cùng một luật."""
    inner = re.findall(r"\(([^()]*)\)", plain)
    out: list[tuple[re.Match, str]] = []
    for text in (re.sub(r"\s*\([^()]*\)", " ", plain) if inner else plain, *inner):
        pos = 0
        while m := RE_DAN_CHIEU.search(text, pos):
            prev = doc.doc_id
            while m:
                pos = m.end()
                if not m.group("kind") and prev != doc.doc_id:
                    break  # "..., Điều 5" ngay sau dẫn chiếu tới văn bản khác: không rõ của văn bản nào
                tgt = _resolve_target_doc(m, doc, doc.doc_id, resolve, guided)
                if tgt:
                    out.append((m, tgt))
                prev = tgt or ""
                m = RE_DAN_CHIEU_MORE.match(text, pos)
    return out


def _doc_level(so: str) -> int:
    """Cấp hiệu lực theo ký hiệu: Quốc hội / UBTVQH, Chính phủ, Thủ tướng, bộ."""
    kind = so.rsplit("/", 1)[-1]
    return 1 if "QH" in kind else 3 if kind.startswith(("NĐ", "NQ")) else 4 if kind.startswith("QĐ") else 5


RE_DOC_LIST_SEP = re.compile(
    r"\s*(?:ngày\s+\d{1,2}(?:\s+tháng\s+\d{1,2}\s+năm\s+\d{4}|/\d{1,2}/\d{4}))?\s*(?:,\s*(?:và\s+)?|và\s+)(?:" + DOC_KIND + r")\s+(?:số\s+)?")


def ended_docs(text: str, this: str, resolve: DocResolver) -> tuple[list[str], list[str]]:
    """(văn bản bị thay thế cả, điều khoản bị bãi bỏ) trong một danh sách "... hết hiệu lực" / "thay thế ...".

    Mỗi đoạn kết thúc bằng một số hiệu: "Nghị định số 58/2020/NĐ-CP ... và khoản 2 Điều 43 Nghị định số 158/2025/NĐ-CP" là
    thay thế cả văn bản thứ nhất, bãi bỏ một khoản của văn bản thứ hai. Bỏ qua số hiệu chỉ để mô tả văn bản khác: "... sửa
    đổi một số điều của Nghị định số X", "mẫu số 01 kèm theo Thông tư số X", "có hiệu lực từ ngày Nghị quyết số X hết hiệu
    lực", và văn bản cấp cao hơn văn bản đang xét (thông tư không thể thay thế nghị định)."""
    text = _drop_amended_lists(text)
    whole: list[str] = []
    parts: list[str] = []
    start = 0
    described = False
    for m in RE_SO_HIEU.finditer(text):
        # "... sửa đổi một số điều của Thông tư số A ngày ..., Thông tư số B ngày ... và Thông tư số C": B, C cũng chỉ mô tả
        described = described and bool(RE_DOC_LIST_SEP.fullmatch(text[start:m.start()]))
        seg, start, so = text[start:m.end()], m.end(), m.group(0)
        # phần đứng trước tên văn bản: "... kèm theo [Thông tư số]", "... từ ngày [Nghị quyết số]"
        lead = re.sub(r"(?s)^(.*)\b(?:" + DOC_KIND + r")\b.*$", r"\1", text[max(0, m.start() - 160):m.start()]).rstrip()
        if so == this or _doc_level(this) > _doc_level(so) or re.search(r"(?:kèm theo|\btừ ngày)$", lead):
            continue
        if re.search(r"\bĐiều\s+\d", seg):
            parts += [d for d in _refs_in(seg, this, None, resolve) if d.split(":")[0] != this]
        elif described or re.search(r"(?:sửa đổi|bổ sung|hướng dẫn|quy định chi tiết)[^;]*\bcủa$", lead):
            described = True
        else:
            whole.append(resolve("", so) or so)
    return list(dict.fromkeys(whole)), list(dict.fromkeys(parts))


def _list_repeal_edges(node: Node, parents: list[Node], this: str, resolve: DocResolver) -> tuple[list[Edge], list[Edge]] | None:
    """Cạnh của một mục trong danh sách bãi bỏ / thay thế: (chắc chắn, chờ duyệt). None nếu nút không thuộc danh sách nào.

    Mục con ("g) Các điều, khoản, điểm và Phụ lục của Nghị định số 226/2025/NĐ-CP, bao gồm:" + "g1) Khoản 12 Điều 1; ...")
    lấy văn bản đích từ điểm cha. Mục có ngoại lệ ("Điều 5, trừ các điểm i khoản 1") không được áp dụng tự động."""
    above: list[Node] = []
    head = None
    for p in parents if node.level == NodeLevel.DIEM else ():
        if p.level == NodeLevel.DIEM:
            above.append(p)
            continue
        head = _first_line(p.text or "")
        break
    if head is None or not ((lm := RE_LIST_REPEAL.search(head)) or RE_LIST_REPLACE.search(head)):
        return None
    limited = bool(lm and RE_CONTENT_ONLY.match(lm.groupdict().get("what") or ""))
    default_doc = None
    for p in above:
        lead = _first_line(p.text or "")
        if RE_EXCEPT.search(lead):
            return [], []
        if default_doc is None and lead.rstrip().endswith(":") and (so := RE_SO_HIEU.search(lead)):
            default_doc = resolve("", so.group(0)) or so.group(0)
    certain: list[Edge] = []
    unsure: list[Edge] = []
    for i, line in enumerate(strip_quotes(node.text or "").split("\n")):
        raw = RE_MARKER.sub("", line).strip()
        if i and not (RE_SO_HIEU.search(raw) and re.match(r"(?:các\s+)?(?:điểm|khoản|Điều|Phụ lục|Chương|Mục)\s", raw, re.IGNORECASE)):
            continue
        item = RE_AMENDED_BY.sub(" ", _drop_amended_lists(re.sub(r"\([^)]*\)", " ", raw)))
        item = _drop_phrase_segments(item)
        evidence = item[:300]

        def add(dst: str, content: bool, evidence: str = evidence) -> None:
            if dst.split(":")[0] != this:
                certain.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=f"{head.strip()} {evidence}"[:600],
                                    method="repeal_content") if content else
                               Edge(node.node_id, dst, EdgeType.BAI_BO, evidence=evidence, confidence=0.9))

        if RE_EXCEPT.search(raw) and not limited and (default_doc or RE_SO_HIEU.search(item)):
            unsure.append(Edge(node.node_id, f"?{raw[:80]}", EdgeType.BAI_BO, evidence=raw[:300], confidence=0.3))
            continue
        if RE_WHOLE_DOC.match(item):
            # "d) Nghị định số 149/2018/NĐ-CP ... quy định chi tiết khoản 3 Điều 63 của Bộ luật Lao động ...;": bãi bỏ cả
            # nghị định; "khoản 3 Điều 63" thuộc tên của nó.
            for dst in ended_docs(item, this, resolve)[0]:
                if lm:
                    add(dst, limited)
                else:
                    certain.append(Edge(this, dst, EdgeType.THAY_THE, evidence=evidence))
            continue
        if not (default_doc or RE_SO_HIEU.search(item)) or item.rstrip().endswith(":"):
            continue  # không rõ văn bản, hoặc chỉ là câu dẫn của các mục con ("g) Các điều, khoản ... bao gồm:")
        # "c) Quy định việc xác định ... tại điểm a khoản 1 Điều 11": chỉ phần nội dung đó.
        content = limited or bool(re.match(r"(?:các\s+)?(?:quy định|nội dung)\s+(?!tại\b)", item, re.IGNORECASE))
        item, dashes = _dash_repeals(item)
        doc_id = default_doc
        if so := RE_SO_HIEU.search(item):
            doc_id = resolve("", so.group(0)) or so.group(0)
        apps = _appendix_refs(item, this, doc_id, resolve)
        plain = re.sub(RE_IN_APPENDIX.pattern + r"Phụ lục\b", " ", item)
        dsts = _refs_in(_lower_ref(plain), this, default_doc, resolve)
        if re.search(r"\b(?:Điều|[Kk]hoản|[Đđ]iểm)\b", plain) is None or not dsts:
            dsts = _section_ids(plain[:so.end()] if so else plain, doc_id)
        partial = {provision_id(doc_id or "", *ref): ev for ev, ref in dashes}
        for dst in dsts:
            if dst in partial:
                certain.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=partial[dst], method="repeal_lines"))
            else:
                add(dst, content)
        for a in apps:
            if a.whole:
                add(a.dst, content)
            else:
                certain.append(Edge(node.node_id, a.dst, EdgeType.SUA_DOI_BO_SUNG, evidence=f"Bãi bỏ {evidence}",
                                    method="amend_appendix"))
    return certain, unsure


RE_EXCEPT = re.compile(r"[,(]\s*trừ\s")  # không phải "giảm trừ gia cảnh" trong tên văn bản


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

    # Khối sửa đổi nhiều điểm/khoản của một Điều hoặc một khoản: node_id -> id Điều / khoản bị sửa (ngữ cảnh cho câu
    # dẫn con: "Sửa đổi, bổ sung một số điểm của khoản 3 Điều 3" + "1. Sửa đổi, bổ sung điểm i như sau:").
    container_ctx: dict[str, str] = {}
    container_app: dict[str, str] = {}  # "Sửa đổi, bổ sung Phụ lục IV như sau:" + các điểm con: node_id -> id phụ lục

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

        if (ctx is None and node.level == NodeLevel.DIEU and (tm := RE_ARTICLE_AMEND_TITLE.match(node.title or ""))
                and (td := amend_doc()) and td != this):
            # "Điều 33. Sửa đổi, bổ sung Điều 30" + "Sửa đổi, bổ sung khoản 2 như sau:" / "Bãi bỏ khoản 6." (NĐ 54/2026)
            ctx = container_ctx[node.node_id] = f"{td}:D{tm.group(1).lower()}"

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
        if m and RE_PHRASE_BODY.match(body) and not any(RE_INSTRUCTION.match(head_of(c)) for c in node.children):
            m = None  # "Bổ sung cụm từ “A” vào sau cụm từ “B” tại ...": thao tác cụm từ, xử lý bên dưới
        raw_lines = text.split("\n")
        # "Sửa đổi, bổ sung khoản 5 như sau:" rồi "Bãi bỏ đoạn “...”": nội dung là một thao tác, không phải câu chữ mới.
        phrase_text = raw_lines[0] or (node.title if node.level == NodeLevel.DIEU else "")
        phrase_ctx = ctx
        if m:
            body = _complete(body, ctx)
        if m and "Điều" in body:
            amending = True
            target_doc = ctx.split(":")[0] if ctx is not None and "Điều" not in m.group("body") else amend_doc()
            refs = _refs_in(body, this, target_doc, resolve) if target_doc else []
            refs = [r for r in refs if r.split(":")[0] != this]
            instr_children = [c for c in node.children if c.level in (NodeLevel.KHOAN, NodeLevel.DIEM)
                              and RE_INSTRUCTION.match(head_of(c))]
            articles_hit = {":".join(r.split(":")[:2]) for r in refs}
            nested = raw_lines[1] if len(raw_lines) > 1 and RE_PHRASE_OP.match(raw_lines[1]) else ""
            if instr_children and len(articles_hit) == 1:
                # Khối chứa: câu dẫn chỉ tóm tắt, từng điểm/khoản con mang cạnh riêng.
                one_khoan = len(refs) == 1 and refs[0].count(":") == 2
                container_ctx[node.node_id] = refs[0] if one_khoan else articles_hit.pop()
                refs = []
            elif len(refs) == 1 and nested and _phrase_verb(nested):
                phrase_text, phrase_ctx, refs = nested, refs[0], []
                container_ctx[node.node_id] = phrase_ctx
            elif RE_TIET.search(body):
                # "Sửa đổi tiết b.4 điểm b ...": tiết không phải nút riêng; không tự áp dụng lên cả điểm.
                for dst in refs:
                    res.uncertain.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=head[:300],
                                              confidence=0.4))
                refs = []
            else:
                for dst in refs:
                    res.edges.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=head[:300],
                                          method=_part_method(body, dst)))
            if not refs and node.node_id not in container_ctx and not RE_TIET.search(body):
                res.uncertain.append(Edge(node.node_id, f"?{m.group('body')[:80]}", EdgeType.SUA_DOI_BO_SUNG,
                                          evidence=head[:300], confidence=0.3))

        # --- Thay / bổ sung / bỏ cụm từ.
        listed = [] if in_effect_article else instruction_lines(text)
        ops = [] if in_effect_article else [op for ln in listed or [phrase_text] for op in phrase_ops(ln)]
        if (not ops and (pm := RE_PHRASE_CONTAINER.match(head)) and (td := amend_doc()) and td != this
                and len(refs := _refs_in(pm.group("body"), this, td, resolve)) == 1):
            container_ctx[node.node_id] = refs[0]
            amending = True
        if listed:
            amending = True
        for ln in [] if in_effect_article else listed or [phrase_text]:
            if RE_PHRASE_START.match(ln) and not phrase_ops(ln):
                # Câu sửa cụm từ viết theo dạng chưa hỗ trợ: để người xem xét, không bỏ qua trong im lặng.
                res.uncertain.append(Edge(node.node_id, f"?{ln.strip()[:80]}", EdgeType.SUA_DOI_BO_SUNG,
                                          evidence=ln.strip()[:300], confidence=0.3))
        if ops:
            amending = True
            target_doc = phrase_ctx.split(":")[0] if phrase_ctx is not None else amend_doc()
        for op in ops:
            if re.search(r"\bsau đây\b", op.loc):
                # "Thay thế cụm từ “A” bằng cụm từ “B” tại các luật, nghị quyết sau đây:" + mỗi điểm con nêu
                # điều khoản và văn bản đích ("a) Khoản 22 Điều 79 và khoản 1 Điều 202 của Luật Đất đai số ...").
                for ch in node.children:
                    item = re.sub(r"^\s*[a-zđ]\d*\)\s*", "", _drop_amended_lists(_first_line(ch.text or "")))
                    for dst in _refs_in(_lower_ref(item), this, None, resolve):
                        if dst.split(":")[0] != this:
                            res.edges.append(Edge(ch.node_id, dst, EdgeType.SUA_DOI_BO_SUNG,
                                                  evidence=op.evidence, method="replace_phrase"))
                continue
            # "... Điều 8 Nghị định này" (khoản 3 Điều 19 NĐ 238/2026): vị trí luôn thuộc văn bản bị sửa.
            loc = re.sub(r"\b(?:" + DOC_KIND + r") này\b", "", op.loc)
            if apps := _appendix_refs(loc, this, target_doc, resolve):
                res.edges += [Edge(node.node_id, a.dst, EdgeType.SUA_DOI_BO_SUNG, evidence=op.evidence,
                                   method="amend_appendix") for a in apps]
                loc = RE_IN_APPENDIX.sub("", loc)
                if not re.search(r"\bĐiều\s+\d", loc):
                    continue
            if not re.search(r"\bĐiều\s+\d", loc):
                if phrase_ctx is None:
                    if re.search(r"\b(?:điểm|khoản)\s", loc):
                        res.uncertain.append(Edge(node.node_id, f"?{loc[:80]}", EdgeType.SUA_DOI_BO_SUNG,
                                                  evidence=op.evidence[:300], confidence=0.3))
                    continue
                loc = _complete(loc, phrase_ctx)
            for seg in re.split(r";|\s+(?:và\s+)?tại\s+", loc):
                method = "amend_title" if RE_PART_TITLE.match(seg) else "replace_phrase"
                for dst in _refs_in(RE_TITLE_NOUN.sub(" ", seg), this, target_doc, resolve) if target_doc else []:
                    if dst.split(":")[0] != this:
                        # "tại tên Điều 13 và khoản 1 Điều 13": chỉ đích cấp Điều là sửa tên.
                        m_dst = "replace_phrase" if dst.count(":") > 1 else method
                        res.edges.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG, evidence=op.evidence,
                                              method=m_dst))

        # --- Bãi bỏ.
        repeal_heads = listed or ([] if node.node_id in container_ctx and node.children else [head])
        for m in [x for h in repeal_heads for x in (*RE_BAI_BO.finditer(h), RE_BAI_BO_PASSIVE.match(h)) if x]:
            amending = True
            if "body" in m.re.groupindex and m.re is RE_BAI_BO and RE_BAI_BO_PHRASE.match(m.group("body")):
                continue
            body = _lower_ref(RE_IN_APPENDIX.sub("", m.group("body")))
            in_ctx = ctx is not None and "Điều" not in body
            target_doc = ctx.split(":")[0] if in_ctx else amend_doc() or this
            content_only = bool(RE_CONTENT_ONLY.match(body))
            dsts = []
            for seg in _repeal_segments(body):
                if RE_PHRASE_SEGMENT.match(seg):
                    break  # phần sau là vị trí của thao tác bỏ cụm từ
                if not re.search(r"\b(?:Điều|khoản|điểm)\b", seg, re.IGNORECASE):
                    if RE_WHOLE_DOC.match(seg):
                        # "Bãi bỏ Thông tư số X": cả văn bản (không nhận "Bãi bỏ quy định về ... tại Phụ lục ... Luật X")
                        dsts += [resolve("", so) or so for so in RE_SO_HIEU.findall(_drop_amended_lists(seg))]
                    continue
                seg = _lower_ref(seg.strip())
                dsts += _refs_in(_complete(seg, ctx) if in_ctx else seg, this, target_doc, resolve)
            dsts += _section_ids(body, _named_target(body, doc, resolve) or (target_doc if target_doc != this else None))
            for dst in dict.fromkeys(dsts):
                if dst.split(":")[0] != this:
                    res.edges.append(Edge(node.node_id, dst, EdgeType.SUA_DOI_BO_SUNG,
                                          evidence=m.group(0)[:MAX_APPENDIX_EVIDENCE], method="repeal_content") if content_only else
                                     Edge(node.node_id, dst, EdgeType.BAI_BO, evidence=m.group(0)[:300]))
            if not dsts and not in_effect_article and re.match(r"(?:các\s+)?(?:điểm|khoản)\s+[\da-zđ]+\b", body):
                res.uncertain.append(Edge(node.node_id, f"?{body[:80]}", EdgeType.BAI_BO, evidence=m.group(0)[:300],
                                          confidence=0.3))

        # --- Phụ lục: bãi bỏ / thay cả phụ lục, sửa một phần (mẫu, mục, dòng của bảng). Thao tác cụm từ đã xử lý ở trên.
        app_line = head if RE_INSTRUCTION.match(RE_MARKER.sub("", head)) else (
            node.title if node.level == NodeLevel.DIEU else "")
        app_parent = next((container_app[p.node_id] for p in parents if p.node_id in container_app), None)
        for ln in listed or [app_line or ""]:
            bare = RE_MARKER.sub("", strip_quotes(ln))
            if not (im := RE_INSTRUCTION.match(bare)) or RE_PHRASE_START.match(ln):
                continue
            old = RE_NEW_CONTENT.split(bare, maxsplit=1)[0]
            if in_effect_article and not RE_SO_HIEU.search(old):
                continue
            verb = im.group(0)
            apps = _appendix_refs(old, this, amend_doc(), resolve) if "Phụ lục" in old else []
            if not apps and app_parent and "Phụ lục" not in old and "Điều" not in old:
                apps = [AppendixRef(app_parent, False)]  # "b) Bổ sung số thứ tự 138 vào sau số thứ tự 137 như sau:"
            successors = appendix_successors(bare, this)
            for a in apps:
                amending = True
                evidence = ln.strip()[:MAX_APPENDIX_EVIDENCE]
                if a.whole and verb in ("Bãi bỏ", "Bỏ"):
                    e = Edge(node.node_id, a.dst, EdgeType.BAI_BO, evidence=evidence)
                elif a.whole and (verb.startswith("Thay") or successors):
                    e = Edge(node.node_id, a.dst, EdgeType.BAI_BO, evidence=evidence, method="replace_appendix")
                elif a.whole and any(RE_INSTRUCTION.match(RE_MARKER.sub("", head_of(c))) for c in node.children):
                    container_app[node.node_id] = a.dst
                    continue
                else:
                    e = Edge(node.node_id, a.dst, EdgeType.SUA_DOI_BO_SUNG, evidence=evidence, method="amend_appendix")
                res.edges.append(e)

        # --- Thay thế / hết hiệu lực (điều khoản thi hành).
        for m in RE_THAY_THE.finditer(text):
            whole, refs = ended_docs(m.group("body"), this, resolve)
            res.edges += [Edge(this, d, EdgeType.THAY_THE, evidence=m.group(0)[:300]) for d in whole]
            res.edges += [Edge(this, d, EdgeType.BAI_BO, evidence=m.group(0)[:300], confidence=0.9) for d in refs]
        for m in RE_HET_HIEU_LUC.finditer(strip_quotes(text)):
            whole, refs = ended_docs(m.group("before"), this, resolve)
            res.edges += [Edge(this, d, EdgeType.THAY_THE, evidence=m.group(0)[:300], confidence=0.9) for d in whole]
            res.edges += [Edge(this, d, EdgeType.BAI_BO, evidence=m.group(0)[:300], confidence=0.9) for d in refs]

        # --- Điểm của khoản "Các quy định sau đây hết hiệu lực": mỗi điểm nêu điều khoản + văn bản bị bãi bỏ.
        if item_edges := _list_repeal_edges(node, parents, this, resolve):
            certain, unsure = item_edges
            res.edges += certain
            res.uncertain += unsure
            amending = amending or bool(certain or unsure)

        # --- Dẫn chiếu trong cùng văn bản hoặc sang văn bản khác (bỏ qua câu dẫn sửa đổi/bãi bỏ).
        if not amending:
            plain = strip_quotes(text)
            in_scope = dieu is not None and bool(RE_SCOPE_ARTICLE.match(dieu.title or ""))
            # Trong Điều sửa đổi ("Điều 7. Thay thế ... cụm từ tại các nghị định ..."), dẫn chiếu không ghi tên văn bản
            # là của văn bản bị sửa mà Điều / khoản chứa nó nêu tên.
            in_amend_article = dieu is not None and bool(RE_AMEND_ARTICLE.match(dieu.title or ""))
            amended = amend_doc() if in_amend_article else None
            for m, tgt_doc in _reference_groups(plain, doc, resolve, guided):
                unqualified = not m.group("kind")
                for dst in _refs_in(m.group("span"), this, tgt_doc, resolve, enclosing):
                    sure = True
                    if unqualified and amended and amended != this and dst.split(":")[0] == this \
                            and ":".join(dst.split(":")[:2]) != (dieu.node_id if dieu is not None else None):
                        dst = amended + dst[len(this):]
                    elif unqualified:
                        dst, sure = implicit_target(dst, dieu.node_id if dieu is not None else None, in_scope)
                    if dst != node.node_id and not node.node_id.startswith(dst + ":"):
                        e = Edge(node.node_id, dst, EdgeType.DAN_CHIEU, evidence=m.group(0).strip(" ,;")[:300],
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


def strip_quotes(text: str) -> str:
    """Bỏ nội dung trong ngoặc kép (nội dung mới của văn bản sửa đổi) để không trích nhầm dẫn chiếu."""
    text = re.sub(r"“[^”]*(?:”|$)", " ", text, flags=re.DOTALL)
    return re.sub(r"\"[^\"]*(?:\"|$)", " ", text, flags=re.DOTALL)
