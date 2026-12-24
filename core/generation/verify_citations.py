"""Kiểm chứng trích dẫn trước khi chốt câu trả lời (không tốn thêm lệnh gọi LLM).

Với mỗi câu:
  1. [n] phải trỏ tới nguồn có thật trong ngữ cảnh.
  2. Trích nguyên văn trong ngoặc kép phải khớp chuỗi trong nguồn được trích.
  3. Mức độ nguồn hỗ trợ câu, chấm bằng reranker (cross-encoder) >= ngưỡng.
  4. Câu có nội dung pháp lý mà không có [n] -> không đạt.
  5. (chống giả mạo trích dẫn) Câu có [n] nhắc tới "Điều N" / "Article N" mà N không có trong bất kỳ nguồn nào
     -> không đạt (unknown_article), kể cả khi [n] hợp lệ.
  6. Chủ thể (vai trò nhắc đầu tiên: người lao động / người sử dụng lao động / lao động nữ / nam) phải có trong đoạn
     nguồn hỗ trợ tốt nhất khi đoạn đó chỉ nói tới vai trò đối lập -> nếu không: subject_mismatch.
  7. Số liệu trong câu (số ngày, tháng, tiền, tỷ lệ) phải có trong nguồn được trích -> nếu không: number_mismatch.
     So theo giá trị: "02" = "2", "15,5 triệu" = "15.5 million" = "15.500.000".

Điểm hỗ trợ: chấm câu với cả Điều; nếu dưới ngưỡng thì chấm lại với từng khoản / điểm (kèm tiêu đề Điều và câu dẫn
của khoản) rồi lấy điểm cao nhất. Lý do: một Điều gộp nhiều khoản (Điều 35, 139 BLLĐ...) làm loãng điểm của một ý chỉ
nằm ở một khoản, và Điều dài bị cắt ở giới hạn 512 token của cross-encoder.

Reranker không so được hai ngôn ngữ (LexicalReranker, cross_lingual=False) với câu trả lời tiếng Anh: không chấm điểm
hỗ trợ (support_unchecked, báo riêng trong kết quả), các kiểm tra 1, 2, 4, 5, 7 vẫn chạy.

Câu chỉ dẫn nguồn ("Mình tìm thấy căn cứ tại Khoản 1 Điều 1 ... [1]") không nêu nội dung pháp lý ngoài nhãn của
chính nguồn được trích: đạt nếu số Điều nhắc tới khớp nhãn nguồn (labels), không chấm điểm hỗ trợ.

Câu trả lời tiếng Anh (lang="en"): tách câu, nhận dạng câu pháp lý / câu miễn kiểm chứng có thêm quy tắc tiếng Anh.
Trích nguyên văn vẫn phải là tiếng Việt và khớp nguồn như cũ; cụm trong ngoặc kép không có chữ tiếng Việt
(thuật ngữ tiếng Anh) không coi là trích nguyên văn. Điểm hỗ trợ được chấm trên câu kèm thuật ngữ tiếng Việt
tương ứng (bảng EN_VI) để reranker đơn ngữ vẫn so được với nguồn tiếng Việt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from core.retrieval.rerank import Reranker
from core.retrieval.synonyms import translate_query
from core.text.normalize import fold_for_match

# [1]  [1, 3]  [1;3]  [1-3]  [1–3]
_CITE_BODY = r"\d+(?:\s*[,;\-–]\s*\d+)*"
RE_CITE = re.compile(r"\[(" + _CITE_BODY + r")\]")
RE_CITE_RUN = re.compile(r"(?:\s*\[" + _CITE_BODY + r"\])+")
# Trích nguyên văn: ngoặc kép cong “...”, «...» hoặc thẳng "...".
RE_QUOTE = re.compile(r"“([^”]{8,})”|«([^»]{8,})»|\"([^\"“”]{8,})\"")
# Dấu hiệu câu có nội dung pháp lý cần căn cứ.
RE_LEGAL = re.compile(
    r"\d|phải|được|không được|có quyền|nghĩa vụ|bị phạt|mức|thời hạn|trường hợp|quy định|chịu|hưởng|báo trước"
    r"|\b(?:must|shall|may|may not|cannot|entitled|required|obliged|obligations?|rights?|allowed|prohibited"
    r"|fined?|penalt(?:y|ies)|notice|deadline|time limit|exempt(?:ed|ion)?|taxable|deduct(?:ed|ion)?"
    r"|provides?|stipulates?|according to)\b",
    re.IGNORECASE,
)
# Câu không cần căn cứ: câu hỏi (hỏi lại), lưu ý/miễn trừ, chào hỏi, câu báo chưa tìm thấy căn cứ.
RE_EXEMPT = re.compile(
    r"\?\s*$"
    r"|^(lưu ý|thông tin tham khảo|chào|xin chào|cảm ơn|cám ơn|chúc bạn|hy vọng|hi vọng)"
    r"|chưa tìm thấy căn cứ|không tìm thấy căn cứ|không thay thế tư vấn|chưa đề cập"
    r"|(nếu bạn|bạn có thể) (cho|nói|chia sẻ) (mình|thêm)"
    r"|^(note|please note|for reference|hello|hi|thank|i hope|hope this)\b"
    r"|no (?:legal )?basis|(?:could not|couldn't|did not|didn't) find|not (?:a substitute for )?legal advice"
    r"|unofficial|(?:do|does) not (?:cover|mention|address)|offline demo"
    r"|if you (?:can )?(?:tell|share|let) me"
    r"|^(?:nếu bạn muốn|nếu cần|if you (?:want|would like|wish|need)),? (?:mình|tôi|i) (?:có thể|can|could)\b",
    re.IGNORECASE,
)
# Câu miễn trừ trách nhiệm cố định (prompt yêu cầu model viết). Model hay gắn [n] vào câu này; nó không nêu
# nội dung pháp lý nên luôn được miễn kiểm chứng, kể cả khi có [n]. Cố ý hẹp hơn RE_EXEMPT: câu "không tìm thấy
# căn cứ ... trừ trường hợp ... [2]" vẫn có nội dung pháp lý và vẫn phải kiểm.
RE_DISCLAIMER = re.compile(
    r"unofficial (?:explanation|translation|rendering|wording)"
    r"|based on vietnamese legal texts"
    r"|not (?:a substitute for )?(?:professional )?legal advice"
    r"|thông tin tham khảo|không thay thế (?:cho )?(?:việc )?tư vấn",
    re.IGNORECASE,
)
# "Điều 35", "điều 35a", "Article 35", "Art. 35" (bỏ qua "Điều 35" trong ngoặc kép trích nguyên văn).
RE_ARTICLE_MENTION = re.compile(r"\b(?:Điều|Article|Art\.)\s+(\d{1,4}[a-zđ]?)\b", re.IGNORECASE)
# Tham chiếu điều khoản trong câu ("Article 139.1", "khoản 2 Điều 30", "Article 139 (1-4)"): không phải số liệu.
RE_PROVISION_REF = re.compile(
    r"\b(?:Điều|Articles?|Arts?\.|Khoản|Clauses?|Điểm|Points?|Chương|Chapter|Mục|Sections?)\s+\d{1,4}[a-zđ]?"
    r"(?:\.\d{1,3}[a-zđ]?)*(?:\s*\((?:\d{1,3}[a-zđ]?(?:\s*[,;\-–]\s*)?)+\))?"
    r"(?:\s*(?:,|;|and|và|&)\s*\d{1,4}(?:\.\d{1,3}[a-zđ]?)+)*",
    re.IGNORECASE)
# Số hiệu văn bản: 45/2019/QH14, 145/2020/NĐ-CP, 01/2090/QH99.
RE_DOC_NUMBER = re.compile(r"\b\d+/\d{4}(?:/[\wĐđ\-]+)?")
# Số liệu: 06, 45, 15,5 / 15.5, 150.000 / 150,000, kèm đơn vị triệu/tỷ/million/billion.
RE_NUMBER = re.compile(
    r"(?<![\w/.,])(\d{1,3}(?:([.,])\d{3})(?:\2\d{3})*|\d+(?:[.,]\d+)?)(?![\w/]|[.,]\d)"
    r"(?:\s*(million|billion|thousand|triệu|tỷ|tỉ|nghìn|ngàn)\b)?",
    re.IGNORECASE)
_SCALE = {"thousand": 3, "nghìn": 3, "ngàn": 3, "million": 6, "triệu": 6, "billion": 9, "tỷ": 9, "tỉ": 9}
_RE_VI_CHAR = re.compile(r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]",
                         re.IGNORECASE)

# Từ viết tắt kết thúc bằng dấu chấm: không phải hết câu.
ABBREVIATIONS = {
    "tp", "tt", "tx", "q", "p", "h", "x", "ts", "ths", "pgs", "gs", "bs", "ks", "ls", "nxb", "tr", "st",
    "v.v", "vv", "v/v", "đ", "vnđ", "ông", "bà", "sđd", "tw", "ubnd", "hđnd", "no", "mr", "mrs", "dr",
    # tiếng Anh
    "e.g", "i.e", "etc", "vs", "approx", "art", "arts", "cl", "para", "nos", "ms", "inc", "ltd", "co", "cf",
}
# "Điều 3." / "khoản 2." / "Chương IV." giữa câu: không tách.
_RE_UNIT_NUMBER = re.compile(r"(?:điều|khoản|điểm|chương|mục|phần|tiểu mục|article|clause|point|chapter|section)"
                             r"\s+[\dIVXLCivxlc]+[a-zđ]?$", re.IGNORECASE)
_OPEN_Q, _CLOSE_Q = "“«", "”»"
_TERMINAL = ".!?…"
_CLOSERS = "”»\"')]"


def _is_abbreviation(before: str) -> bool:
    """`before` là phần câu ngay trước dấu chấm."""
    if _RE_UNIT_NUMBER.search(before):
        return True
    m = re.search(r"([\w./]+)$", before)
    if not m:
        return False
    tok = m.group(1).lower().rstrip(".")
    if tok in ABBREVIATIONS:
        return True
    return len(tok) == 1 and tok.isalpha()  # chữ cái đầu tên viết tắt: "Nguyễn V. A"


def _split_line(line: str) -> list[str]:
    out: list[str] = []
    start, i, n = 0, 0, len(line)
    depth, straight_open = 0, False
    while i < n:
        ch = line[i]
        if ch in _OPEN_Q:
            depth += 1
        elif ch in _CLOSE_Q:
            depth = max(0, depth - 1)
        elif ch == '"':
            straight_open = not straight_open
        if ch not in _TERMINAL or depth or straight_open:
            i += 1
            continue
        if ch == "." and _is_abbreviation(line[start:i]):
            i += 1
            continue
        j = i + 1
        while j < n and line[j] in _TERMINAL:  # "?!" , "..."
            j += 1
        while j < n and line[j] in _CLOSERS:
            if line[j] == '"':
                straight_open = False
            j += 1
        m = RE_CITE_RUN.match(line, j)  # "[1]" đứng sau dấu chấm thuộc về câu trước
        if m and m.end() > j:
            j = m.end()
            while j < n and line[j] in _TERMINAL:
                j += 1
        if j >= n:
            break
        if not line[j].isspace():  # "1.000.000", "3.5", "v.v." đã xử lý
            i = j
            continue
        k = j
        while k < n and line[k].isspace():
            k += 1
        nxt = line[k] if k < n else ""
        if nxt and (nxt.isupper() or nxt.isdigit() or nxt in "-•*+“«\"([" ):
            out.append(line[start:j].strip())
            start = k
            i = k
            continue
        i = j
    tail = line[start:].strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


def split_sentences(text: str) -> list[str]:
    """Tách câu tiếng Việt / tiếng Anh, giữ [n] với câu đứng trước, không tách tại viết tắt, số, "Điều 3." hay trong ngoặc kép."""
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.extend(_split_line(line))
    return out


def parse_citations(sentence: str) -> list[int]:
    """[1][3] -> [1, 3]; [1, 3] -> [1, 3]; [2-4] -> [2, 3, 4]. Giữ thứ tự, bỏ trùng."""
    nums: list[int] = []
    for m in RE_CITE.finditer(sentence):
        for part in re.split(r"\s*[,;]\s*", m.group(1)):
            rng = re.split(r"\s*[\-–]\s*", part)
            if len(rng) == 2 and rng[0].isdigit() and rng[1].isdigit() and 0 <= int(rng[1]) - int(rng[0]) <= 20:
                nums.extend(range(int(rng[0]), int(rng[1]) + 1))
            else:
                nums.extend(int(x) for x in rng if x.isdigit())
    return list(dict.fromkeys(nums))


def quotes_in(sentence: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in RE_QUOTE.finditer(sentence)]


def _num_key(d: Decimal) -> str:
    return format(d.normalize(), "f")


def number_values(text: str, *, with_scaled: bool = True) -> list[set[str]]:
    """Mỗi số trong `text` -> tập giá trị chấp nhận được (giá trị viết ra và, nếu có đơn vị triệu/tỷ, giá trị đã nhân)."""
    out: list[set[str]] = []
    for m in RE_NUMBER.finditer(text):
        raw, sep, unit = m.group(1), m.group(2), m.group(3)
        try:
            val = Decimal(raw.replace(sep, "")) if sep else Decimal(raw.replace(",", "."))
        except InvalidOperation:
            continue
        keys = {_num_key(val)}
        if unit and with_scaled:
            keys.add(_num_key(val.scaleb(_SCALE[unit.lower()])))
        out.append(keys)
    return out


_RE_ENUMERATOR = re.compile(r"(?m)^\s*(?:(?:Điều|Article)\s+\d{1,4}[a-zđ]?\.|\d{1,3}[a-zđ]?\.(?=\s)|[a-zđ]\))")


_VI_UNITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _vi_number_words() -> dict[str, int]:
    """Cách viết bằng chữ 1..100 trong văn bản luật ("mười tám tuổi", "ba mươi ngày", "bốn mươi lăm ngày")."""
    out: dict[str, int] = {}
    for n in range(1, 100):
        t, u = divmod(n, 10)
        if t == 0:
            forms = [_VI_UNITS[u]]
        else:
            head = "mười" if t == 1 else f"{_VI_UNITS[t]} mươi"
            tails = {0: [""], 1: [" một"] if t == 1 else [" mốt", " một"], 4: [" bốn"] if t == 1 else [" tư", " bốn"],
                     5: [" lăm"]}.get(u, [f" {_VI_UNITS[u]}"])
            forms = [head + x for x in tails]
        for f in forms:
            out[f] = n
    out["một trăm"] = 100
    return out


_VI_WORDS = _vi_number_words()
_RE_VI_NUMBER = re.compile(r"(?<![\wÀ-ỹ])(" + "|".join(sorted(map(re.escape, _VI_WORDS), key=len, reverse=True))
                           + r")(?=\s+(?:ngày|tháng|năm|tuổi|giờ|tuần|phút|lần|phần trăm|người|thành viên)\b)")


def source_numbers(texts: list[str], labels: list[str] = ()) -> set[str]:
    """Giá trị số có trong nguồn. Bỏ số thứ tự khoản ("3. ...") và tham chiếu "khoản 1 Điều 138" trong nội dung: một
    câu nói "3 tháng" không được coi là có căn cứ chỉ vì Điều có khoản 3. Số hiệu văn bản (45/2019/QH14) và nhãn
    nguồn góp mọi dãy chữ số (năm ban hành...)."""
    vals: set[str] = set()
    for t in texts:
        t = t or ""
        for doc_no in RE_DOC_NUMBER.findall(t):
            vals |= {_num_key(Decimal(x)) for x in re.findall(r"\d+", doc_no)}
        body = RE_PROVISION_REF.sub(" ", RE_DOC_NUMBER.sub(" ", _RE_ENUMERATOR.sub(" ", t)))
        for keys in number_values(body):
            vals |= keys
        vals |= {str(_VI_WORDS[m.group(1)]) for m in _RE_VI_NUMBER.finditer(body.lower())}
    for lb in labels:
        vals |= {_num_key(Decimal(x)) for x in re.findall(r"\d+", lb or "")}
    return vals


def claim_numbers(sentence: str) -> list[set[str]]:
    """Số liệu câu khẳng định: bỏ [n], tham chiếu Điều/khoản, số hiệu văn bản và trích nguyên văn (đã kiểm riêng)."""
    s = RE_QUOTE.sub(" ", RE_CITE.sub(" ", sentence))
    s = RE_DOC_NUMBER.sub(" ", RE_PROVISION_REF.sub(" ", s))
    return number_values(s)


_MAX_SEGMENT_CHARS = 1200
_RE_KHOAN_LINE = re.compile(r"^\d{1,3}[a-zđ]?\.\s")
_RE_ARTICLE_HEADER = re.compile(r"^(?:Điều|Article)\s+\d", re.IGNORECASE)


def _windows(line: str, limit: int = _MAX_SEGMENT_CHARS) -> list[str]:
    """Cắt dòng dài theo ranh giới câu thành các đoạn <= limit ký tự (không bỏ chữ nào)."""
    if len(line) <= limit:
        return [line]
    parts = re.split(r"(?<=[.;:])\s+", line)
    out, cur = [], ""
    for p in parts:
        while len(p) > limit:  # một câu quá dài: cắt cứng, có chồng lấn để không mất ý ở chỗ cắt
            out.append((cur + " " + p[:limit]).strip()) if cur else out.append(p[:limit])
            cur, p = "", p[limit - 200:]
        if cur and len(cur) + len(p) + 1 > limit:
            out.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        out.append(cur)
    return out


def support_segments(text: str) -> list[str]:
    """Chia toàn văn Điều thành đoạn chấm điểm: tiêu đề Điều + (câu dẫn của khoản) + một khoản / điểm."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    header = lines[0] if lines and _RE_ARTICLE_HEADER.match(lines[0]) else ""
    body = lines[1:] if header else lines
    if len(body) <= 1:
        return [w if not header else f"{header}\n{w}" for b in body for w in _windows(b)] or [text]
    segs: list[str] = []
    lead = ""
    for ln in body:
        if _RE_KHOAN_LINE.match(ln):
            lead, prefix = ln, header
        else:  # điểm a), b)... hoặc đoạn tiếp theo của khoản: kèm câu dẫn của khoản
            prefix = "\n".join(x for x in (header, lead[:300]) if x)
        parts = _windows(ln)
        sents = [x for x in re.split(r"(?<=[^\d\s)][.;])\s+(?=[A-ZĐÀ-Ỹ])", ln) if x.strip()]
        if len(sents) > 1:  # khoản nhiều câu: thêm từng câu, để ý ở câu cuối không bị câu đầu dài làm loãng
            parts += [x for x in sents if x not in parts]
        segs.extend(f"{prefix}\n{w}" if prefix else w for w in parts)
    return segs


@dataclass
class SentenceCheck:
    text: str
    citations: list[int]
    ok: bool
    reasons: list[str] = field(default_factory=list)
    support: float | None = None
    support_unchecked: bool = False  # reranker không chấm được (câu tiếng Anh + reranker đơn ngữ)


@dataclass
class VerificationResult:
    sentences: list[SentenceCheck]

    @property
    def checked(self) -> list[SentenceCheck]:
        return [s for s in self.sentences if s.citations or "uncited" in s.reasons]

    @property
    def fail_ratio(self) -> float:
        c = self.checked
        return sum(not s.ok for s in c) / len(c) if c else 0.0

    @property
    def failed(self) -> list[SentenceCheck]:
        return [s for s in self.sentences if not s.ok]

    @property
    def support_unchecked(self) -> int:
        return sum(s.support_unchecked for s in self.sentences)

    @property
    def cited_indices(self) -> set[int]:
        return {n for s in self.sentences if s.ok for n in s.citations}


def article_numbers(texts: list[str]) -> set[str]:
    """Các số Điều xuất hiện trong nguồn (trích dẫn + nội dung, gồm cả Điều được dẫn chiếu)."""
    return {m.group(1).lower() for t in texts for m in RE_ARTICLE_MENTION.finditer(t or "")}


def _strip_markup(s: str) -> str:
    s = RE_CITE.sub("", s)
    # "- ", "• ", "1. ", "a) ", "- a) ", "(b) " ở đầu dòng
    return re.sub(r"^(?:[\-•*+]\s*)?(?:\(?(?:\d{1,2}|[a-zđ])[.)]\s+)?", "", s.strip()).strip()


def _is_pointer(body: str, cited_labels: list[str]) -> bool:
    """Câu chỉ nêu nhãn nguồn ("căn cứ tại Khoản 1 Điều 1 ..."): bỏ nhãn, tham chiếu, số hiệu thì không còn nội dung
    pháp lý, và mọi Điều được nhắc đều thuộc nhãn của nguồn được trích."""
    mentioned = {m.group(1).lower() for m in RE_ARTICLE_MENTION.finditer(body)}
    if not mentioned or not mentioned <= article_numbers(cited_labels):
        return False
    rest = fold_for_match(body)
    for label in cited_labels:
        for part in label.split("\n"):
            if part.strip():
                rest = rest.replace(fold_for_match(part), " ")
    rest = re.sub(r"\([^()]*\)", " ", RE_DOC_NUMBER.sub(" ", RE_PROVISION_REF.sub(" ", rest)))
    return not RE_LEGAL.search(rest)


# Chủ thể của câu (vai trò đầu tiên được nhắc) phải khớp đoạn nguồn hỗ trợ tốt nhất. Cross-encoder chấm mức liên quan,
# không phân biệt "người lao động" với "người sử dụng lao động" hay lao động nữ / nam, nên đổi chủ thể vẫn được điểm cao.
_ROLES: dict[str, tuple[re.Pattern, str]] = {
    "employer": (re.compile(r"\bemployers?\b|người sử dụng lao động", re.IGNORECASE), "người sử dụng lao động"),
    "female": (re.compile(r"\b(?:female (?:employee|worker)s?|women (?:employee|worker)s?)\b|lao động nữ",
                          re.IGNORECASE), "lao động nữ"),
    "male": (re.compile(r"\bmale (?:employee|worker)s?\b|lao động nam", re.IGNORECASE), "lao động nam"),
    "employee": (re.compile(r"\b(?:employees?|workers?)\b|người lao động", re.IGNORECASE), "người lao động"),
}
# Vai trò -> các vai trò mà nếu đoạn nguồn chỉ nói tới chúng (không nhắc vai trò của câu) thì là đổi chủ thể.
_ROLE_CONFLICTS = {"employer": {"employee", "female", "male"}, "female": {"male"}, "male": {"female"},
                   "employee": {"employer"}}


def claim_subject(body: str) -> str | None:
    """Vai trò được nhắc đầu tiên trong câu ("female employee" đi trước "employee" cùng vị trí)."""
    best: tuple[int, int, str] | None = None
    for i, (role, (rx, _)) in enumerate(_ROLES.items()):
        m = rx.search(body)
        if m and (best is None or (m.start(), i) < best[:2]):
            best = (m.start(), i, role)
    return best[2] if best else None


def _roles_in(text: str) -> set[str]:
    t = fold_for_match(text)
    return {role for role, (_, vi) in _ROLES.items() if vi in t}


# "The employer must pay at least 85% of the salary" với nguồn "Tiền lương của người lao động ... ít nhất phải bằng 85%":
# người lao động chỉ là người được hưởng khoản tiền, người trả là người sử dụng lao động dù nguồn không nhắc tên.
_RE_CLAIM_PAYS = re.compile(r"\b(?:pays?|paid|paying)\b|\btrả\b(?!\s+lại)", re.IGNORECASE)
_RE_EMPLOYEE_RECEIVES = re.compile(
    r"(?:tiền lương|lương|tiền công|trợ cấp|phụ cấp|tiền thưởng)(?:\s+\S+){0,3}?\s+(?:của|cho)\s+người lao động")
_RE_EMPLOYEE_PAYS = re.compile(r"người lao động(?:\s+\S+){0,3}?\s+(?:trả|bồi thường|hoàn trả|nộp|đóng)\b")


def subject_mismatch(subject: str | None, segment: str, claim: str = "") -> bool:
    if subject is None:
        return False
    roles = _roles_in(segment)
    if subject == "employee" and roles & {"female", "male"}:
        roles.add("employee")
    if subject == "employer" and roles == {"employee"} and _RE_CLAIM_PAYS.search(claim):
        seg = fold_for_match(segment)
        if _RE_EMPLOYEE_RECEIVES.search(seg) and not _RE_EMPLOYEE_PAYS.search(seg):
            return False  # người sử dụng lao động trả khoản tiền mà nguồn quy định người lao động được hưởng
    return subject not in roles and bool(roles & _ROLE_CONFLICTS[subject])


def _support(reranker: Reranker, query: str, texts: list[str], threshold: float,
             *, need_segment: bool = False) -> tuple[float, str]:
    """(điểm cao nhất, đoạn đạt điểm đó). Chỉ chấm theo khoản khi cả Điều chưa đạt ngưỡng, hoặc khi cần biết đúng
    đoạn hỗ trợ (kiểm tra chủ thể)."""
    scores = reranker.score(query, texts)
    best, best_text = max(zip(scores, texts), key=lambda x: x[0])
    if best >= threshold and not need_segment:
        return best, best_text
    segs = [seg for t in texts for seg in support_segments(t) if seg != t]
    if not segs:
        return best, best_text
    seg_best, seg_text = max(zip(reranker.score(query, segs), segs), key=lambda x: x[0])
    if need_segment and seg_best >= threshold:
        return max(best, seg_best), seg_text
    return (seg_best, seg_text) if seg_best > best else (best, best_text)


def verify(
    answer: str,
    sources: list[str],
    reranker: Reranker | None,
    *,
    support_threshold: float = 0.2,
    lang: str = "vi",
    known_articles: set[str] | None = None,
    labels: list[str] | None = None,
) -> VerificationResult:
    """known_articles: số Điều có trong nguồn (article_numbers); None = không kiểm tra Điều bịa.
    labels: nhãn trích dẫn của từng nguồn (cùng thứ tự `sources`, có thể nhiều dòng: bản Việt + bản Anh)."""
    en = lang == "en"
    labels = labels if labels is not None and len(labels) == len(sources) else [""] * len(sources)
    folded_sources = [fold_for_match(s) for s in sources]
    src_numbers = [source_numbers([s], [lb]) for s, lb in zip(sources, labels)]
    can_score = reranker is not None and (not en or getattr(reranker, "cross_lingual", True))
    results: list[SentenceCheck] = []
    for sent in split_sentences(answer):
        body = _strip_markup(sent)
        cites = [] if RE_DISCLAIMER.search(body) else parse_citations(sent)
        chk = SentenceCheck(text=sent, citations=cites, ok=True)
        if not cites:
            if RE_LEGAL.search(body) and not RE_EXEMPT.search(body) and len(body) > 25:
                chk.ok, chk.reasons = False, ["uncited"]
            results.append(chk)
            continue
        bad = [n for n in cites if n < 1 or n > len(sources)]
        if bad:
            chk.ok = False
            chk.reasons.append(f"invalid_ref:{bad}")
        valid = [n for n in cites if 1 <= n <= len(sources)]
        if known_articles is not None:
            unquoted = RE_QUOTE.sub(" ", sent)
            unknown = sorted({m.group(1).lower() for m in RE_ARTICLE_MENTION.finditer(unquoted)} - known_articles)
            if unknown:
                chk.ok = False
                chk.reasons.append(f"unknown_article:{unknown}")
        for q in quotes_in(sent):
            if en and not _RE_VI_CHAR.search(q):
                continue  # cụm tiếng Anh trong ngoặc kép, không phải trích nguyên văn nguồn tiếng Việt
            fq = fold_for_match(q)
            if not any(fq in folded_sources[n - 1] for n in valid):
                chk.ok = False
                chk.reasons.append("quote_mismatch")
        if valid:
            have = set().union(*(src_numbers[n - 1] for n in valid))
            missing = sorted({min(keys) for keys in claim_numbers(sent) if not keys & have})
            if missing:
                chk.ok = False
                chk.reasons.append(f"number_mismatch:{missing}")
        lead_in = body.endswith(":") and not RE_LEGAL.search(body)  # "Those cases are: [1]" mở đầu danh sách
        if valid and body and (lead_in or _is_pointer(body, [labels[n - 1] for n in valid])):
            results.append(chk)
            continue
        if valid and body and reranker is not None and not can_score:
            chk.support_unchecked = True
        elif valid and body and reranker is not None:
            query = body
            if en and (vi := translate_query(body)):
                query = f"{body} {vi}"
            subject = claim_subject(body)
            chk.support, seg = _support(reranker, query, [sources[n - 1] for n in valid], support_threshold,
                                        need_segment=subject is not None)
            if chk.support < support_threshold:
                chk.ok = False
                chk.reasons.append("low_support")
            elif subject_mismatch(subject, seg, body):
                chk.ok = False
                chk.reasons.append(f"subject_mismatch:{subject}")
        results.append(chk)
    return VerificationResult(results)


def cited_in_order(answer: str, n_sources: int) -> list[int]:
    """Số nguồn có [n] trong câu trả lời, không trùng, theo thứ tự xuất hiện (bỏ số ngoài danh sách nguồn)."""
    seen: list[int] = []
    for m in RE_CITE.finditer(answer):
        for n in parse_citations(m.group(0)):
            if 1 <= n <= n_sources and n not in seen:
                seen.append(n)
    return seen


def renumber_citations(answer: str, n_sources: int) -> tuple[str, list[int]]:
    """Đánh số lại [n] theo thứ tự xuất hiện đầu tiên trong câu trả lời.

    Trả về (văn bản mới, order) với order[i] = số cũ của nguồn mang số mới i + 1: trước là các nguồn được trích
    (theo thứ tự xuất hiện), sau là các nguồn còn lại (giữ thứ tự cũ). [n] trỏ ra ngoài danh sách nguồn giữ nguyên.
    Dấu dạng khoảng ([2-4]) được viết lại thành danh sách ([1, 2, 3]) vì số mới có thể không liền nhau."""
    seen = cited_in_order(answer, n_sources)
    order = seen + [n for n in range(1, n_sources + 1) if n not in seen]
    new_of = {old: i + 1 for i, old in enumerate(order)}
    if all(new_of[n] == n for n in seen) and not re.search(r"\[\d+\s*[\-–]\s*\d+\]", answer):
        return answer, order

    def sub(m: re.Match) -> str:
        nums = parse_citations(m.group(0))
        if any(not 1 <= n <= n_sources for n in nums):
            return m.group(0)
        return "[" + ", ".join(str(new_of[n]) for n in nums) + "]"

    return RE_CITE.sub(sub, answer), order


def mark_unverified(answer: str, result: VerificationResult, marker: str = " ⚠️(chưa kiểm chứng)") -> str:
    out = answer
    for s in result.failed:
        out = out.replace(s.text, s.text + marker, 1)
    return out
