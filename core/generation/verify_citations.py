"""Kiểm chứng trích dẫn trước khi chốt câu trả lời (không tốn thêm lệnh gọi LLM).

Với mỗi câu:
  1. [n] phải trỏ tới nguồn có thật trong ngữ cảnh.
  2. Trích nguyên văn trong ngoặc kép phải khớp chuỗi trong nguồn được trích.
  3. Mức độ nguồn hỗ trợ câu, chấm bằng reranker (cross-encoder) >= ngưỡng.
  4. Câu có nội dung pháp lý mà không có [n] -> không đạt.
  5. (chống giả mạo trích dẫn) Câu có [n] nhắc tới "Điều N" / "Article N" mà N không có trong bất kỳ nguồn nào
     -> không đạt (unknown_article), kể cả khi [n] hợp lệ.

Câu trả lời tiếng Anh (lang="en"): tách câu, nhận dạng câu pháp lý / câu miễn kiểm chứng có thêm quy tắc tiếng Anh.
Trích nguyên văn vẫn phải là tiếng Việt và khớp nguồn như cũ; cụm trong ngoặc kép không có chữ tiếng Việt
(thuật ngữ tiếng Anh) không coi là trích nguyên văn. Điểm hỗ trợ được chấm trên câu kèm thuật ngữ tiếng Việt
tương ứng (bảng EN_VI) để reranker đơn ngữ vẫn so được với nguồn tiếng Việt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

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
    r"|if you (?:can )?(?:tell|share|let) me",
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


@dataclass
class SentenceCheck:
    text: str
    citations: list[int]
    ok: bool
    reasons: list[str] = field(default_factory=list)
    support: float | None = None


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
    def cited_indices(self) -> set[int]:
        return {n for s in self.sentences if s.ok for n in s.citations}


def article_numbers(texts: list[str]) -> set[str]:
    """Các số Điều xuất hiện trong nguồn (trích dẫn + nội dung, gồm cả Điều được dẫn chiếu)."""
    return {m.group(1).lower() for t in texts for m in RE_ARTICLE_MENTION.finditer(t or "")}


def _strip_markup(s: str) -> str:
    s = RE_CITE.sub("", s)
    # "- ", "• ", "1. ", "a) ", "- a) ", "(b) " ở đầu dòng
    return re.sub(r"^(?:[\-•*+]\s*)?(?:\(?(?:\d{1,2}|[a-zđ])[.)]\s+)?", "", s.strip()).strip()


def verify(
    answer: str,
    sources: list[str],
    reranker: Reranker | None,
    *,
    support_threshold: float = 0.2,
    lang: str = "vi",
    known_articles: set[str] | None = None,
) -> VerificationResult:
    """known_articles: số Điều có trong nguồn (article_numbers); None = không kiểm tra Điều bịa."""
    en = lang == "en"
    folded_sources = [fold_for_match(s) for s in sources]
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
        if valid and reranker is not None and body:
            query = body
            if en and (vi := translate_query(body)):
                query = f"{body} {vi}"
            scores = reranker.score(query, [sources[n - 1] for n in valid])
            chk.support = max(scores)
            if chk.support < support_threshold:
                chk.ok = False
                chk.reasons.append("low_support")
        results.append(chk)
    return VerificationResult(results)


def mark_unverified(answer: str, result: VerificationResult, marker: str = " ⚠️(chưa kiểm chứng)") -> str:
    out = answer
    for s in result.failed:
        out = out.replace(s.text, s.text + marker, 1)
    return out
