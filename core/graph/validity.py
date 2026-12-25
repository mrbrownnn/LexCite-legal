"""Áp dụng hiệu lực từ graph: sửa đổi, bãi bỏ, thay thế.

Mô hình phiên bản: mỗi chunk có [valid_from, valid_to). Khi một điều khoản bị
sửa đổi bởi văn bản A có hiệu lực từ ngày X:
  - các chunk đang hiệu lực tại X của điều khoản đó nhận valid_to = X và amended_by += A
  - chunk mới (cùng provision_id, nguồn là A, chunk_id = provision_id@A) chứa nội dung
    sau sửa đổi, valid_from = X
Truy vấn tại ngày D chỉ thấy chunk có valid_from <= D < valid_to, nên luôn trả
về đúng phiên bản đang áp dụng — kể cả khi người dùng hỏi về một mốc trong quá khứ.

Mọi sự kiện (thay thế văn bản, sửa đổi, bãi bỏ) được áp dụng theo thứ tự ngày hiệu lực
của văn bản nguồn, nên chuỗi phiên bản luôn khép đúng: hai lần sửa cùng một khoản bởi hai
văn bản khác nhau, sửa đổi có hiệu lực trước một lần bãi bỏ, văn bản bị thay thế cả
(kể cả các phiên bản đã sửa đổi của nó) đều cho kết quả đúng tại mọi ngày.

Các dạng sửa đổi:
  - sửa/bổ sung khoản, điểm: nội dung mới thay chunk của điều khoản; nếu điểm không có chunk riêng
    (khoản ngắn được chunk nguyên khoản) thì tạo phiên bản mới của chunk khoản với điểm được thay;
  - sửa cả Điều (“Điều 5. … 1. … 2. …”): nội dung mới được parse lại bằng parse_text để giữ chunk
    cấp khoản; khoản cũ không còn trong nội dung mới bị đóng;
  - bổ sung khoản/điểm/Điều mới (3a, 10a): tạo chunk mới gắn vào Điều tương ứng;
  - thay/bổ sung/bỏ cụm từ (cạnh method="replace_phrase"): phiên bản mới = nội dung hiện hành với cụm từ đã thay;
  - sửa một phần điều khoản (cạnh method="amend_lead" | "amend_append" | "amend_fragment"): nội dung trích chỉ là đoạn mở
    đầu / đoạn thêm vào cuối / một đoạn, nên phần còn lại của điều khoản được giữ. "amend_title" (tên Điều) không đổi nội
    dung khoản nào.
  - phụ lục: thay cả phụ lục (method="replace_appendix") đóng phụ lục cũ và ghi nhận phụ lục kế nhiệm của văn bản nguồn,
    để lần sửa sau áp lên bản đang dùng; sửa một phần (method="amend_appendix") áp vào đúng dòng "số thứ tự N" / cụm từ
    khi định vị được, nếu không thì ghi chú vào chunk của mẫu hoặc của phụ lục;
  - bãi bỏ vài dòng của một điểm ("repeal_lines") hoặc chỉ một phần nội dung, cho một nhóm đối tượng ("repeal_content").
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import TYPE_CHECKING

from core.graph.effective_dates import (
    RE_DATED_ARTICLE,
    PartEffect,
    conditional_at,
    effect_note,
    expiry_exceptions,
    own_effective_date,
    part_effects,
)
from core.graph.extract_edges import (
    DOC_KIND,
    RE_APPENDIX,
    RE_PHRASE_OP,
    SO_HIEU,
    appendix_successors,
    strip_quotes,
)
from core.models import Chunk, Edge, EdgeType, ValidityStatus

if TYPE_CHECKING:
    from core.corpus import Corpus
    from core.graph.view import EdgeView

RE_AFTER_NHU_SAU = re.compile(r"như sau\s*:\s*(.*)", re.DOTALL)
RE_DIEU_HEAD = re.compile(r"^(?:Điều|ĐIỀU)\s+(\d+[a-zA-ZđĐ]?)\b")
# Cạnh không lấy nội dung mới từ đoạn trích của câu dẫn.
_OWN_TEXT = {"replace_phrase", "amend_appendix", "repeal_lines", "repeal_content"}
_ORDER = {EdgeType.THAY_THE: 0, EdgeType.SUA_DOI_BO_SUNG: 1, EdgeType.BAI_BO: 2}
# Nội dung là điều khoản hiệu lực ("Luật này có hiệu lực thi hành từ ngày ..."): chỉ hợp lệ khi điều khoản bị sửa
# cũng là điều khoản hiệu lực (Điều "Hiệu lực thi hành"); nếu không, đó là dấu hiệu trích nhầm đích / nhầm đoạn.
RE_EFFECT_CLAUSE = re.compile(
    r"^(?:\d+[a-zđ]?\.\s*|[a-zđ]\)\s*)?(?:Bộ luật|Luật|Nghị định|Thông tư(?: liên tịch)?|Nghị quyết|Pháp lệnh|Quyết định)"
    r"\s+này\s+có hiệu lực(?:\s+thi hành)?\b", re.IGNORECASE)
RE_EFFECT_HEADING = re.compile(
    r"^(?:Điều|ĐIỀU)\s+\S+\s+(?:.*hiệu lực thi hành|.*điều khoản thi hành|hiệu lực(?:\s+và\s+.*thi hành)?\s*$)",
    re.IGNORECASE)


def _min_date(a: date | None, b: date | None) -> date | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def _strip_quote_marks(body: str) -> str:
    lines = [ln.strip() for ln in body.strip().splitlines()]
    lines = [ln for ln in lines if ln and not re.fullmatch(r"[”\"]\s*[.;,]?", ln)]
    body = "\n".join(lines).strip()
    body = re.sub(r"^[“\"]\s*", "", body)
    body = re.sub(r"\s*[”\"]\s*[.;,]?\s*$", "", body)
    # ngoặc mở / đóng ở đầu, cuối từng dòng (mỗi đoạn trích một cặp ngoặc)
    body = "\n".join(re.sub(r"^[“\"]", "", re.sub(r"[”\"]\s*[.;,]?$", "", ln)) for ln in body.splitlines())
    return body.strip()


def amended_content(amending_text: str) -> str:
    """Nội dung mới nằm sau 'như sau:' trong ngoặc kép (cong hoặc thẳng, ngoặc đóng có thể ở dòng riêng)."""
    first, _, rest = amending_text.partition("\n")
    if m := RE_AFTER_NHU_SAU.search(first):  # "như sau:" ở câu dẫn (không tìm trong nội dung trích)
        body = m.group(1) + ("\n" + rest if rest else "")
    elif rest and first.lstrip()[:1] not in "“\"" and rest.lstrip()[:1] in "“\"":
        body = rest  # câu dẫn không có "như sau:" ("Sửa đổi, bổ sung điểm c khoản 1 Điều 25"), nội dung ở dòng sau
    else:
        m = RE_AFTER_NHU_SAU.search(amending_text)
        body = m.group(1) if m else amending_text
    return _strip_quote_marks(body)


def _marker_re(component: str) -> re.Pattern[str]:
    """Dòng mở đầu của một điều khoản trong nội dung trích: 'Điều 5.', '2.', '3a)', 'a)'."""
    if component.startswith("D"):
        return re.compile(r"^(?:Điều|ĐIỀU)\s+" + re.escape(component[1:]) + r"\b", re.IGNORECASE)
    if component.startswith("K"):
        return re.compile(r"^" + re.escape(component[1:]) + r"(?:\.(?!\d)|\)|\s*[-–])")
    return re.compile(r"^" + re.escape(component) + r"\)")


def _sibling_re(component: str) -> re.Pattern[str]:
    if component.startswith("D"):
        return re.compile(r"^(?:Điều|ĐIỀU)\s+\d")
    if component.startswith("K"):
        return re.compile(r"^\d{1,3}[a-zđ]?(?:\.(?!\d)|\)|\s*[-–])\s*\S")
    if len(component) > 1:  # điểm con a1)
        return re.compile(r"^[a-zđ]\d*\)")
    return re.compile(r"^[a-zđ]\)")


def segment_for(body: str, component: str) -> str | None:
    """Đoạn của một điều khoản (theo dòng mở đầu) trong nội dung trích nhiều điều khoản."""
    mk, sib = _marker_re(component), _sibling_re(component)
    out: list[str] | None = None
    for ln in body.splitlines():
        if out is None:
            if mk.match(ln):
                out = [ln]
        elif sib.match(ln) and not mk.match(ln):
            break
        else:
            out.append(ln)
    return "\n".join(out) if out else None


def _replace_segment(text: str, component: str, new: str | None) -> str | None:
    """Thay (new) / xóa (new=None) đoạn của điểm/khoản trong một chunk lớn hơn. None nếu không thấy."""
    lines = text.splitlines()
    mk, sib = _marker_re(component), _sibling_re(component)
    start = next((i for i, ln in enumerate(lines) if mk.match(ln)), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and not sib.match(lines[end]):
        end += 1
    repl = new.splitlines() if new else []
    return "\n".join(lines[:start] + repl + lines[end:])


def _insert_segment(text: str, component: str, new: str) -> str:
    """Chèn điểm/khoản mới theo thứ tự (sau đoạn của điểm/khoản đứng trước nó), mặc định ở cuối."""
    lines = text.splitlines()
    sib = _sibling_re(component)
    key = _sort_key(component)
    pos = len(lines)
    for i, ln in enumerate(lines):
        m = re.match(r"^([a-zđ]\d*|\d{1,3}[a-zđ]?)[.)\-]", ln)
        if m and sib.match(ln) and _sort_key(("K" if component.startswith("K") else "") + m.group(1)) > key:
            pos = i
            break
    return "\n".join(lines[:pos] + new.splitlines() + lines[pos:])


def _only_segments(text: str, segs: list[str]) -> str:
    """Câu dẫn + riêng các đoạn này: nội dung đã có hiệu lực khi phần còn lại của khoản chưa có."""
    lead = []
    for ln in text.splitlines():
        if RE_DIEM_LINE.match(ln):
            break
        lead.append(ln)
    return "\n".join([*lead, *segs])


RE_DIEM_LINE = re.compile(r"^[a-zđ]\d*\)\s")


def _replace_lead(text: str, lead: str) -> str:
    """Thay câu dẫn (các dòng trước điểm đầu tiên) của một khoản, giữ các điểm."""
    lines = text.splitlines()
    first = next((i for i, ln in enumerate(lines) if RE_DIEM_LINE.match(ln)), None)
    return "\n".join([lead, *(lines[first:] if first is not None else [])])


def _phrase_re(phrase: str) -> re.Pattern[str]:
    """Khớp cụm từ trọn từ, bỏ qua khác biệt chính tả của bản nguồn: khoảng trắng ("Điều 35của") và "hàng năm" / "hằng năm"."""
    words = [re.escape(w) if w.lower() not in ("hàng", "hằng") else f"{re.escape(w[0])}[àằ]ng" for w in phrase.split()]
    body = r"\s*".join(words)
    return re.compile((r"(?<!\w)" if phrase.strip()[:1].isalnum() else "") + body
                      + (r"(?!\w)" if phrase.strip()[-1:].isalpha() else ""))


def apply_phrase(text: str, evidence: str) -> str | None:
    """Áp một thao tác cụm từ ("Thay thế cụm từ “A” bằng cụm từ “B”", "Bổ sung cụm từ “A” vào sau cụm từ “B”", "Bỏ cụm
    từ “A”") lên một đoạn văn. None nếu đoạn không chứa cụm từ cần tìm."""
    m = RE_PHRASE_OP.search(evidence)
    if m is None:
        return None
    a, b, rel = m.group("a"), m.group("b"), m.group("rel") or ""
    if m.group("end"):  # bổ sung a vào cuối đoạn, trước dấu kết câu
        t = text.rstrip()
        body = t.rstrip(".;,")
        return body + ("" if a[:1] in ",;.) " else " ") + a + t[len(body):]
    if rel.endswith(("sau", "trước")):  # bổ sung a cạnh b
        old = b
        if rel.endswith("sau"):
            new = b + ("" if a[:1] in ",;.) " else " ") + a
        else:
            new = a + ("" if a[-1:] in "( " else " ") + b
    else:
        old, new = a, b if rel in ("bằng", "thành") else ""
    found, n = _phrase_re(old).subn(lambda x: new.replace(old, x.group(0)) if rel.endswith(("sau", "trước")) else new, text)
    return re.sub(r"[ \t]{2,}", " ", found) if n else None


def _list_rows(lines: list[str]) -> dict[int, int]:
    """Dòng bắt đầu của từng số thứ tự trong bảng đã trải thành dòng ("1", "Sản xuất con dấu", "2", ...): {số: dòng}."""
    rows: dict[int, int] = {}
    for i, ln in enumerate(lines):
        if ln.strip() == str(len(rows) + 1):
            rows[len(rows) + 1] = i
    return rows


def edit_row(text: str, evidence: str, body: str) -> str | None:
    """Áp "Sửa đổi, bổ sung số thứ tự 29" / "Bổ sung số thứ tự 138 vào sau số thứ tự 137" lên bảng số thứ tự - tên. None nếu
    không xác định chắc chắn được dòng: số không liên tục, dòng bổ sung đã có, nội dung mới không phải đúng một dòng."""
    m = re.search(r"(?P<verb>Sửa đổi|Bổ sung)(?:,?\s*bổ sung)?\s+số thứ tự\s+(?P<n>\d+)(?:\s+vào\s+sau\s+số thứ tự\s+(?P<after>\d+))?"
                  r"\s*(?:như sau|:|$)", evidence)
    new = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in body.splitlines()
           if ln.strip().startswith("|") and not set(ln) <= set("|-: ")]
    if m is None or len(new) != 1 or len(new[0]) != 2 or new[0][0] != m.group("n"):
        return None
    lines, n = text.splitlines(), int(m.group("n"))
    rows = _list_rows(lines)
    if m.group("verb") == "Sửa đổi" and n in rows and n + 1 in rows:
        return "\n".join([*lines[:rows[n]], *new[0], *lines[rows[n + 1]:]])
    if m.group("after") and int(m.group("after")) == n - 1 == len(rows):  # sau dòng cuối cùng của bảng
        return "\n".join([*lines, *new[0]])
    return None


def repeal_lines(text: str, numbers: list[int]) -> str | None:
    """Bỏ các gạch đầu dòng thứ N; None nếu đoạn không có đủ số gạch đầu dòng đó."""
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if re.match(r"\s*[-–]\s*\S", ln)]
    if not numbers or max(numbers) > len(starts):
        return None
    drop: set[int] = set()
    for n in numbers:
        end = starts[n] if n < len(starts) else len(lines)
        drop.update(range(starts[n - 1], end))
    return "\n".join(ln for i, ln in enumerate(lines) if i not in drop)


def _sort_key(component: str) -> tuple:
    c = component[1:] if component[:1] in "DK" and component[1:2].isdigit() else component
    m = re.match(r"(\d*)(\D*)(\d*)", c)
    order = "abcdđefghijklmnopqrstuvwxyz"
    letters = tuple(order.index(ch) if ch in order else 99 for ch in m.group(2))
    return (int(m.group(1) or 0), letters, int(m.group(3) or 0))


def section_articles(parsed: dict, node_id: str) -> list[str] | None:
    """Các Điều thuộc nút Chương / Mục (id "<văn bản>:C<n>[:M<n>]"); None nếu không phải nút Chương / Mục đã parse."""
    if not re.search(r":C[^:]+(?::M[^:]+)?$", node_id):
        return None
    tree = parsed.get(node_id.split(":")[0])
    node = tree.by_id().get(node_id) if tree is not None else None
    if node is None:
        return None
    out, stack = [], list(node.children)
    while stack:
        n = stack.pop(0)
        if n.level.name == "DIEU":
            out.append(n.node_id)
        else:
            stack = list(n.children) + stack
    return out


def expand_sections(edges: list[Edge], parsed: dict) -> list[Edge]:
    """"Bãi bỏ Mục 2 Chương II" -> một cạnh tới từng Điều của Mục. Không trải ra thì tra lịch sử của Điều 27 không thấy
    việc bãi bỏ (Điều không nằm dưới id của Mục), và đích là một nút treo trong graph."""
    out: list[Edge] = []
    for e in edges:
        arts = section_articles(parsed, e.dst)
        out += [e] if arts is None else [replace(e, dst=a) for a in arts]
    return list(dict.fromkeys(out))


class _Applier:
    def __init__(self, corpus: Corpus):
        self.corpus = corpus
        self.docs = corpus.docs
        self.successors: dict[str, str] = {}  # phụ lục bị thay -> phụ lục đang dùng thay nó
        self.part_effects: dict[str, list[PartEffect]] = {}
        self.exceptions: list[tuple[str, date]] = []        # phần của văn bản bị thay thế hết hiệu lực vào ngày riêng
        self.shift_effective_dates()
        for doc_id, parsed in corpus._parsed.items():
            if doc_id not in self.docs:
                continue
            for art in parsed.articles():
                if not RE_DATED_ARTICLE.match(art.title or ""):
                    continue
                for n in art.walk():
                    for pe in self.effects_in(doc_id, n.text or "", art.number):
                        if pe.sure and pe.when != self.docs[doc_id].effective_date:
                            for node in self.section_articles(pe.node_id) or [pe.node_id]:
                                self.part_effects.setdefault(node, []).append(replace(pe, node_id=node))
                    for old, part, when in expiry_exceptions(n.text or ""):
                        if old in self.docs:
                            self.exceptions.append((old + part, when))

    def effects_in(self, doc_id: str, text: str, enclosing: str) -> list[PartEffect]:
        parsed = self.corpus._parsed.get(doc_id)
        sections = {n.node_id: n.title for n in parsed.iter_nodes() if n.level.name == "CHUONG"} if parsed else {}
        return part_effects(doc_id, text, enclosing, event_date=lambda ev: self.event_day(doc_id, ev), sections=sections)

    def event_day(self, doc_id: str, event: str) -> date | None:
        """Ngày của sự kiện trong "có hiệu lực từ ngày <sự kiện>"; None nếu chưa biết (không đoán)."""
        d = self.docs[doc_id]
        if re.match(r"(?:" + DOC_KIND + r") này được\s+(?:thông qua|ký)", event):
            return d.issued_date
        if re.match(r"(?:" + DOC_KIND + r") này có hiệu lực", event):
            return d.effective_date
        m = re.match(r"(?:văn bản|" + DOC_KIND + r")\s+(?:[^,;]*?\s)?số\s+(" + SO_HIEU + r")\s+(có|hết) hiệu lực", event)
        if m and (other := self.docs.get(m.group(1))):
            return other.effective_date if m.group(2) == "có" else other.expiry_date
        return None

    def shift_effective_dates(self) -> None:
        """Luật sửa chính câu "Luật này có hiệu lực thi hành từ ngày ..." của luật khác (Luật 43/2024 đưa Luật Đất đai từ
        01/01/2025 lên 01/8/2024): cả văn bản đổi ngày hiệu lực, không chỉ câu đó."""
        for e in dict.fromkeys(self.corpus.edges):
            d = self.docs.get(e.dst.split(":")[0])
            if e.type != EdgeType.SUA_DOI_BO_SUNG or d is None or not self.is_effect_provision(e.dst):
                continue
            new, by = own_effective_date(amended_content(self.parsed_text(e.src))), self.doc_effective(e.src)
            old = d.effective_date
            if new is None or old is None or new == old or by is None or by > min(old, new):
                continue   # câu sửa đổi có hiệu lực sau khi văn bản đã áp dụng thì không đổi được quá khứ
            d.effective_date = new
            for c in self.corpus.chunks_for_provision(d.doc_id):
                if c.valid_from == old:
                    c.valid_from = new

    def doc_effective(self, node_id: str) -> date | None:
        d = self.docs.get(node_id.split(":")[0])
        return d.effective_date if d else None

    def issued(self, node_id: str) -> date:
        d = self.docs.get(node_id.split(":")[0])
        return (d.issued_date if d else None) or date.min

    def source_effective(self, e: Edge) -> date | None:
        """Ngày hiệu lực của câu sửa đổi / bãi bỏ: ngày riêng của điều khoản nguồn (Điều "Hiệu lực thi hành"), nếu không có
        thì ngày hiệu lực của văn bản nguồn."""
        parts = e.src.split(":")
        for n in range(len(parts), 1, -1):
            for pe in self.part_effects.get(":".join(parts[:n]), ()):
                if pe.kind == "start" and (pe.only is None or self._listed(e.dst, pe.only)):
                    return pe.when
        return self.doc_effective(e.src)

    def start_of(self, node_id: str) -> date | None:
        """Ngày điều khoản gốc bắt đầu áp dụng (ngày riêng nếu có, không thì ngày của văn bản)."""
        parts = node_id.split(":")
        for n in range(len(parts), 1, -1):
            for pe in self.part_effects.get(":".join(parts[:n]), ()):
                if pe.kind == "start" and pe.only is None:
                    return pe.when
        return self.doc_effective(node_id)

    # ---------------------------------------------------------------- mốc riêng, áp dụng sau mọi sửa đổi
    def _split(self, c: Chunk, when: date, before: str | None, after: str | None) -> Chunk:
        """Tách một phiên bản tại `when`; None = không có nội dung trong giai đoạn đó. Phần sau mang chunk_id mới "...@<văn bản>"."""
        if after is None:
            c.valid_to = when
            return c
        if before is None:
            c.valid_from = when
            return c
        cid = base = f"{c.provision_id}@{c.source_doc_id or c.doc_id}"
        n = 2
        while cid in self.corpus.chunks:
            cid, n = f"{base}#{n}", n + 1
        later = replace(c, chunk_id=cid, text=after, valid_from=when, amended_by=list(c.amended_by))
        self.corpus._put_chunk(later)
        c.text, c.valid_to, c.amended_by = before, when, []
        return later

    def _covering_all(self, node_id: str) -> tuple[str, list[Chunk]]:
        """Mọi phiên bản (mọi thời điểm) của chunk tổ tiên gần nhất chứa node_id."""
        parts = node_id.split(":")
        for n in range(len(parts) - 1, 1, -1):
            anc = ":".join(parts[:n])
            if found := [c for c in self.corpus.chunks_for_provision(anc) if c.provision_id == anc]:
                return anc, found
        return "", []

    def cut_parts(self) -> None:
        """Điểm / khoản có ngày riêng nhưng nằm trong chunk lớn hơn: chunk đó có hai phiên bản, có và không có đoạn này.
        Phần hết áp dụng sớm hơn văn bản: đóng tại ngày đó."""
        early: dict[str, list[tuple[date, str]]] = {}
        for node_id, effects in self.part_effects.items():
            own = self.corpus.chunks_for_provision(node_id)
            comp = node_id.split(":")[-1]
            for pe in effects:
                if pe.only is not None or pe.when is None:
                    continue
                if own:
                    for c in own if pe.kind == "end" else ():
                        c.valid_to = max(_min_date(c.valid_to, pe.when), c.valid_from or date.min)
                    continue
                for c in self._covering_all(node_id)[1]:
                    seg = segment_for(c.text, comp)
                    if seg is None or c.valid_from == c.valid_to:
                        continue
                    without = _replace_segment(c.text, comp, None)
                    lo, hi = c.valid_from or date.min, c.valid_to or date.max
                    if pe.kind == "start" and pe.when < lo:
                        if lo == self.doc_effective(node_id):
                            early.setdefault(c.chunk_id, []).append((pe.when, seg))
                        continue
                    if lo < pe.when < hi:
                        self._split(c, pe.when, *((without, c.text) if pe.kind == "start" else (c.text, without)))
                    elif (pe.when >= hi) == (pe.kind == "start"):
                        c.text = without

        for chunk_id, segs in early.items():
            self._start_early(self.corpus.chunks[chunk_id], segs)

    def _start_early(self, c: Chunk, segs: list[tuple[date, str]]) -> None:
        """Vài điểm của khoản có hiệu lực trước văn bản: trước ngày đó chỉ có câu dẫn và các điểm này."""
        full = c.text
        segs = sorted(((when, s) for when, s in segs), key=lambda x: full.find(x[1]))
        whens = sorted({when for when, _ in segs})
        texts = [_only_segments(full, [s for w, s in segs if w <= when]) for when in whens] + [full]
        starts = [*whens, c.valid_from]
        c.valid_from = whens[0]
        for text, when in zip(texts[1:], starts[1:], strict=True):
            before = texts[starts.index(when) - 1]
            c = self._split(c, when, before, text)

    def extend_exceptions(self) -> None:
        """"Luật X hết hiệu lực kể từ ngày A, trừ Điều 7 ... hết hiệu lực kể từ ngày B": Điều 7 đóng ở B, không ở A."""
        for node_id, when in self.exceptions:
            d = self.docs[node_id.split(":")[0]]
            for c in self.corpus.chunks_for_provision(node_id):
                if d.expiry_date and c.valid_to == d.expiry_date and (c.valid_from or date.min) < when:
                    c.valid_to = when

    def add_notes(self) -> None:
        """Mốc giới hạn theo nội dung hoặc chưa biết ngày: gắn nguyên văn câu vào các phiên bản mà nó áp dụng.
        Đọc câu từ các phiên bản của Điều "Hiệu lực thi hành", nên câu do văn bản sửa đổi thêm vào cũng được xét
        (khoản 3, 4 Điều 53 NĐ 168/2024, bổ sung bởi NĐ 238/2026)."""
        for c in list(self.corpus.chunks.values()):
            art = c.dieu_id
            title = (self.corpus.articles.get(art) or "").split("\n", 1)[0].split(".", 1)[-1]
            if ":D" not in art or not RE_DATED_ARTICLE.match(title) or c.valid_from == c.valid_to:
                continue
            for pe in self.effects_in(c.doc_id, c.text, art.split(":D", 1)[1]):
                if pe.sure and pe.only is None and any(x.when == pe.when for x in self.part_effects.get(pe.node_id, ())):
                    continue
                if pe.when is None or pe.when != self.doc_effective(c.doc_id):
                    m = re.match(r"(?:(?:Điểm|Khoản)\s.*?)?Điều\s+\S+", c.citation)
                    where = f"{m.group(0) if m else c.citation}, văn bản số {c.source_doc_id or c.doc_id}"
                    for node in self.section_articles(pe.node_id) or [pe.node_id]:
                        self._note(node, pe, where, c)

    def _note(self, node_id: str, pe: PartEffect, where: str, clause: Chunk) -> None:
        targets = self.corpus.chunks_for_provision(node_id)
        if not targets:
            comp = node_id.split(":")[-1]
            targets = [c for c in self._covering_all(node_id)[1] if segment_for(c.text, comp)]
        if not targets:
            return
        # Nội dung sửa đổi lấy từ điều khoản này mang cùng giới hạn.
        by = clause.doc_id
        for c in list(self.corpus.edges):
            if c.type == EdgeType.SUA_DOI_BO_SUNG and (c.src == node_id or c.src.startswith(node_id + ":")):
                targets = targets + [x for x in self.corpus.chunks_for_provision(c.dst) if x.source_doc_id == by]
        eff = self.doc_effective(node_id)
        early = pe.kind == "start" and pe.when is not None and eff is not None and pe.when < eff
        note = effect_note(pe, where, eff)
        for c in {x.chunk_id: x for x in targets}.values():
            lo, hi = c.valid_from or date.min, c.valid_to or date.max
            if note in c.text or lo >= hi or lo >= (clause.valid_to or date.max) or hi <= (clause.valid_from or date.min):
                continue
            if early:
                if lo == eff and c.source_doc_id == c.doc_id:
                    c.valid_from = pe.when
                    self._split(c, eff, f"{c.text}\n{note}", c.text)
            elif pe.when is None or (lo < pe.when if pe.kind == "start" else hi > pe.when):
                c.text = f"{c.text}\n{note}"

    def _listed(self, dst: str, only: tuple[str, ...]) -> bool:
        doc = dst.split(":")[0]
        return any(dst == doc + x or dst in (self.section_articles(doc + x) or ()) for x in only)

    def date_original_parts(self) -> None:
        """Điều khoản gốc có hiệu lực từ ngày riêng: mọi chunk nằm trọn trong điều khoản đó nhận valid_from tương ứng.
        Điều khoản là một đoạn của chunk lớn hơn: xem cut_parts."""
        for node_id, effects in self.part_effects.items():
            for pe in effects:
                if pe.only is None and pe.kind == "start":
                    for c in self.corpus.chunks_for_provision(node_id):
                        c.valid_from = pe.when

    # ---------------------------------------------------------------- helpers
    def parsed_text(self, node_id: str) -> str:
        """Toàn văn nút từ cây đã parse ("" nếu nút không có trong cây)."""
        parsed = self.corpus._parsed.get(node_id.split(":")[0])
        node = parsed.by_id().get(node_id) if parsed is not None else None
        return node.full_text() if node is not None else ""

    def current(self, pid: str, when: date | None, *, exact: bool = False) -> list[Chunk]:
        """Phiên bản đang hiệu lực tại `when` (when=None: phiên bản chưa đóng) của pid và con của nó."""
        out = []
        for c in self.corpus.chunks_for_provision(pid):
            if exact and c.provision_id != pid:
                continue
            if when is None:
                ok = c.valid_to is None
            else:
                ok = (c.valid_from is None or c.valid_from <= when) and (c.valid_to is None or c.valid_to > when)
            if ok:
                out.append(c)
        return out

    def close(self, chunks: list[Chunk], when: date | None, by: str) -> None:
        for c in chunks:
            c.valid_to = _min_date(c.valid_to, when) if when else c.valid_to
            if when is None:
                # văn bản sửa đổi chưa rõ ngày hiệu lực: coi như đã thay (giữ hành vi cũ: đóng không thời hạn)
                c.valid_to = c.valid_to or c.valid_from or date.min
            if by not in c.amended_by:
                c.amended_by = [*c.amended_by, by]

    def covering(self, pid: str, when: date | None) -> tuple[str, list[Chunk]]:
        """Chunk tổ tiên gần nhất (đang hiệu lực) chứa pid, khi pid không có chunk riêng."""
        parts = pid.split(":")
        for n in range(len(parts) - 1, 1, -1):
            anc = ":".join(parts[:n])
            chunks = self.current(anc, when, exact=True)
            if chunks:
                return anc, chunks
        return "", []

    def mark_partial(self, doc_id: str) -> None:
        if (d := self.docs.get(doc_id)) and d.status == ValidityStatus.CON_HIEU_LUC and not d.is_official("status"):
            d.status = ValidityStatus.HET_HIEU_LUC_MOT_PHAN

    def new_version(self, pid: str, text: str, when: date | None, amend_doc_id: str, template: Chunk | None,
                    *, dieu_id: str | None = None, breadcrumb: str | None = None, kind: str = "provision") -> Chunk | None:
        base_id = pid.split(":")[0]
        base_doc = self.docs.get(base_id)
        amending_doc = self.docs.get(amend_doc_id)
        valid_to = base_doc.expiry_date if base_doc else None
        if when and valid_to and valid_to <= when:
            return None  # văn bản gốc đã hết hiệu lực trước khi sửa đổi có hiệu lực
        chunk_id = f"{pid}@{amend_doc_id}"
        n = 2
        while chunk_id in self.corpus.chunks:
            chunk_id = f"{pid}@{amend_doc_id}#{n}"
            n += 1
        dieu = dieu_id or (template.dieu_id if template else ":".join(pid.split(":")[:2]))
        c = Chunk(
            chunk_id=chunk_id, provision_id=pid, doc_id=base_id, dieu_id=dieu, text=text,
            breadcrumb=breadcrumb or (template.breadcrumb if template else (base_doc.title if base_doc else pid)),
            citation=_citation_for(pid, base_doc, amending_doc),
            valid_from=when, valid_to=valid_to, source_doc_id=amending_doc.doc_id if amending_doc else amend_doc_id,
            kind=kind, legal_field=(base_doc.legal_field if base_doc else ""), rank=(base_doc.rank if base_doc else 9),
            ocr=template.ocr if template else False,
        )
        self.corpus._put_chunk(c)
        return c

    def revise(self, c: Chunk, text: str, when: date | None, by: str) -> None:
        """Phiên bản kế tiếp của c với nội dung `text`. Văn bản sửa cùng một điều khoản nhiều lần (nhiều cụm từ) chỉ tạo một
        phiên bản: sửa tiếp trên phiên bản của chính nó, không sinh phiên bản trung gian có hiệu lực 0 ngày."""
        if when is not None and c.source_doc_id == by and c.valid_from == when and c.valid_to in (None, self._expiry(c)):
            c.text = text
            return
        self.close([c], when, by)
        self.new_version(c.provision_id, text, when, by, c, kind=c.kind)

    def _expiry(self, c: Chunk) -> date | None:
        d = self.docs.get(c.doc_id)
        return d.expiry_date if d else None

    # ---------------------------------------------------------------- events
    def replace_doc(self, e: Edge) -> None:
        dst = e.dst.split(":")[0] if e.type == EdgeType.BAI_BO else e.dst
        if dst not in self.docs:
            return
        when = self.doc_effective(e.src)
        old = self.docs[dst]
        if old.is_official("expiry_date") and old.expiry_date:
            when = old.expiry_date  # ngày hết hiệu lực chính thức quyết định chunk nào bị đóng
        # Metadata chính thức (manifest) thắng heuristic: không ghi đè ngày hết hiệu lực / trạng thái.
        # Trạng thái chính thức "còn hiệu lực (một phần)" không đi kèm ngày hết hiệu lực -> cũng không đặt ngày.
        if not (old.is_official("expiry_date")
                or old.is_official("status") and old.status != ValidityStatus.HET_HIEU_LUC):
            old.expiry_date = _min_date(old.expiry_date, when)
        if when and when <= date.today() and not old.is_official("status"):
            old.status = ValidityStatus.HET_HIEU_LUC
        src_doc = e.src.split(":")[0]
        # Mọi chunk của văn bản (cả phiên bản đã sửa đổi) còn hiệu lực sau ngày thay thế bị đóng.
        for c in self.corpus.chunks_for_provision(dst):
            if c.valid_to is None or (when and c.valid_to > when):
                if when is None or c.valid_from is None or c.valid_from < when:
                    c.valid_to = _min_date(c.valid_to, when)
                elif c.valid_from >= when:
                    c.valid_to = c.valid_from  # phiên bản dự kiến sau ngày thay thế: không bao giờ hiệu lực
                if src_doc not in c.amended_by:
                    c.amended_by = [*c.amended_by, src_doc]

    def event_date(self, e: Edge) -> date | None:
        """Ngày áp dụng sự kiện sửa đổi/bãi bỏ điều khoản: ngày hiệu lực của văn bản nguồn, nhưng không sớm hơn
        ngày hiệu lực của văn bản bị sửa (sửa một luật chưa có hiệu lực, ví dụ Luật 09/2026 sửa Luật 109/2025
        trước 01/7/2026: bản gốc không bao giờ được áp dụng, bản sửa áp dụng từ ngày luật gốc có hiệu lực)."""
        when = self.source_effective(e)
        base_eff = self.start_of(e.dst)
        if when and base_eff and when < base_eff:
            return base_eff
        return when

    def section_articles(self, node_id: str) -> list[str] | None:
        return section_articles(self.corpus._parsed, node_id)

    def repeal(self, e: Edge) -> None:
        if e.dst.startswith("ext/"):
            return
        if e.dst in self.docs:
            return self.replace_doc(e)
        when = self.event_date(e)
        by = e.src.split(":")[0]
        if e.method == "replace_appendix":
            self.replace_successor(e, when, by)
        chunks = self.current(e.dst, when)
        if chunks:
            self.close([c for c in chunks if when is None or c.valid_from is None or c.valid_from < when]
                       or chunks, when, by)
        else:  # điểm/khoản nằm trong chunk lớn hơn: phiên bản mới của chunk đó, bỏ đoạn bị bãi bỏ
            _, cov = self.covering(e.dst, when)
            comp = e.dst.split(":")[-1]
            for c in cov:
                new_text = _replace_segment(c.text, comp, None)
                if new_text is None:
                    continue
                self.revise(c, new_text, when, by)
        self.mark_partial(e.dst.split(":")[0])

    # ---------------------------------------------------------------- phụ lục
    def replace_successor(self, e: Edge, when: date | None, by: str) -> None:
        """NĐ 421/2026 thay Phụ lục II của NĐ 181/2025, vốn đã được NĐ 144/2026 thay: đóng cả Phụ lục II của NĐ 144/2026."""
        if prev := self.successors.pop(e.dst, None):
            self.close(self.current(prev, when), when, by)
        new = appendix_successors(e.evidence, by).get(e.dst.rsplit(":PL", 1)[1])
        if new and self.corpus.chunks_for_provision(new):
            self.successors[e.dst] = new

    def amend_appendix(self, e: Edge, when: date | None, by: str) -> None:
        """Sửa một phần phụ lục: dòng "số thứ tự N" hoặc cụm từ khi vị trí chắc chắn, nếu không thì ghi chú vào đúng mẫu
        (hoặc đầu phụ lục), để người đọc không thấy bản cũ như thể còn nguyên."""
        target = self.successors.get(e.dst, e.dst)
        chunks = sorted((c for c in self.current(target, when) if when is None or c.valid_from is None or c.valid_from <= when),
                        key=lambda c: int(re.sub(r"\D", "", c.provision_id.rsplit(":", 1)[-1]) or 0))
        if not chunks:
            return  # kho không có phụ lục này: cạnh vẫn được giữ trong graph
        self.mark_partial(target.split(":")[0])
        src = self.parsed_text(e.src)
        body = amended_content(src) if RE_AFTER_NHU_SAU.search(src.split("\n", 1)[0] + "\n") and "như sau" in e.evidence else ""
        if body:
            for c in chunks:
                if (text := edit_row(c.text, e.evidence, body)) is not None:
                    return self.revise(c, text, when, by)
        loc = strip_quotes(e.evidence)
        op = RE_PHRASE_OP.search(e.evidence)
        at = ((op.group("loc") or op.group("loc0") or "") if op else "").strip()
        if RE_APPENDIX.match(at) and "(" not in at:  # vị trí là cả phụ lục, không phải một mẫu / mục của nó
            hits = [(c, t) for c in chunks if (t := apply_phrase(c.text, e.evidence)) is not None]
            for c, text in hits:
                self.revise(c, text, when, by)
            if hits:
                return
        note = f"[{by} sửa đổi, bổ sung{f' từ {when:%d/%m/%Y}' if when else ''}: {e.evidence.strip().rstrip(';,.')}{f' {body}' if body else ''}]"
        old = re.split(r"\s(?:bằng|thành)\s", loc, maxsplit=1)[0]
        forms = _form_chunks(chunks, old)
        if not forms and (title := self.appendix_title(target)) and re.search(r"\bmẫu\s", title) and title in _squash(old):
            forms = chunks  # "Mẫu quyết định phê duyệt phương án ... tại Phụ lục ...": phụ lục chỉ gồm đúng mẫu này
        for c in forms or chunks[:1]:
            self.revise(c, f"{c.text}\n{note}", when, by)

    def appendix_title(self, node_id: str) -> str:
        parsed = self.corpus._parsed.get(node_id.split(":")[0])
        node = parsed.by_id().get(node_id) if parsed is not None else None
        return _squash(re.sub(r"\([^)]*\)", " ", node.title or "")) if node is not None else ""

    def repeal_part(self, e: Edge, when: date | None, by: str) -> None:
        """Bãi bỏ vài gạch đầu dòng của một điểm, hoặc chỉ phần nội dung áp dụng cho một nhóm đối tượng."""
        chunks = self.current(e.dst, when)
        if not chunks:
            chunks = self.covering(e.dst, when)[1]
        if not chunks:
            return
        self.mark_partial(e.dst.split(":")[0])
        note = f"[{by} bãi bỏ một phần{f' từ {when:%d/%m/%Y}' if when else ''}: {e.evidence.strip().rstrip(';,.')}]"
        if e.method == "repeal_lines":
            numbers = [int(n) for n in re.findall(r"\d+", re.split(r"\b(?:điểm|khoản)\b", e.evidence, maxsplit=1)[0])]
            comp = e.dst.split(":")[-1]
            for c in chunks:
                seg = c.text if c.provision_id == e.dst else segment_for(c.text, comp)
                if seg and len(chunks) == 1 and (new := repeal_lines(seg, numbers)) is not None:
                    text = new if c.provision_id == e.dst else _replace_segment(c.text, comp, new)
                    return self.revise(c, text or c.text, when, by)
        self.revise(chunks[0], f"{chunks[0].text}\n{note}", when, by)

    def is_effect_provision(self, pid: str) -> bool:
        """Điều khoản thuộc Điều "Hiệu lực thi hành" (hoặc chính nó là câu "... này có hiệu lực ...")."""
        dieu = ":".join(pid.split(":")[:2])
        heading = (self.corpus.articles.get(dieu) or "").split("\n", 1)[0]
        if RE_EFFECT_HEADING.match(heading):
            return True
        return any(RE_EFFECT_CLAUSE.match(c.text or "") for c in self.corpus.chunks_for_provision(pid))

    def amend(self, e: Edge) -> None:
        if e.dst.startswith("ext/"):
            return  # văn bản bị sửa không có trong corpus (chỉ biết tên): không có gì để áp dụng
        when = self.event_date(e)
        by = e.src.split(":")[0]
        base_id = e.dst.split(":")[0]
        if e.method == "replace_phrase":
            return self.replace_phrase(e, when, by)
        if e.method == "amend_appendix":
            return self.amend_appendix(e, when, by)
        if e.method in ("repeal_lines", "repeal_content"):
            return self.repeal_part(e, when, by)
        # Chữ của chính nút nguồn trong cây đã parse. Chunk của điểm có kèm câu dẫn của khoản ("2. Sửa đổi một số điều
        # của Luật X như sau:"), nếu dùng chunk thì câu dẫn của điểm bị coi là nội dung mới.
        body = amended_content(self.parsed_text(e.src) or _node_text(e.src, self.corpus.chunks_for_provision(e.src)))
        if not body:
            return
        comp = e.dst.split(":")[-1]
        # Một câu dẫn sửa nhiều điều khoản: lấy đúng đoạn của điều khoản này.
        same = [x for x in self.corpus.out_edges(e.src, {EdgeType.SUA_DOI_BO_SUNG}) if x.method not in _OWN_TEXT]
        if len(same) > 1:
            for k in {x.dst.split(":")[-1][1:] for x in same if re.search(r":K[^:]+$", x.dst)}:
                # "... cần thiết. 5a. Ở những đoạn ...": bản nguồn dính hai khoản mới trên một dòng (Luật 35/2024 Điều 84)
                body = re.sub(r"(?<=[.;]) +(?=" + re.escape(k) + r"\. +[A-ZĐÀ-Ỹ])", "\n", body)
            body = segment_for(body, comp) or body
        if RE_EFFECT_CLAUSE.match(body) and not self.is_effect_provision(e.dst):
            return
        if comp.startswith("K") and RE_DIEU_HEAD.match(body) and "\n" in body:
            body = body.split("\n", 1)[1]  # nội dung mới của khoản được trích kèm dòng tên Điều (khoản 1 Điều 1 NĐ 136/2026)
        if e.method.startswith("amend_"):
            return self.amend_part(e, body, when, by)
        if comp.startswith("D") and not RE_DIEU_HEAD.match(body) and (full := self.corpus.articles.get(e.dst)):
            body = full.split("\n", 1)[0] + "\n" + body  # "Sửa đổi, bổ sung Điều 5 như sau: “1. ...”": giữ tên Điều cũ
        old = self.current(e.dst, when)
        template = next((c for c in old if c.provision_id == e.dst), old[0] if old else None)

        if comp.startswith("D") and RE_DIEU_HEAD.match(body):
            self.amend_article(e.dst, body, when, by, old)
        elif old:
            self.close([c for c in old if when is None or c.valid_from is None or c.valid_from <= when], when, by)
            self.new_version(e.dst, body, when, by, template)
        else:
            anc, cov = self.covering(e.dst, when)
            if cov and anc.count(":") >= 1 and not anc.endswith(":" + comp):
                # điểm/khoản nằm trong chunk của khoản/Điều: tạo phiên bản mới của chunk đó
                for c in cov:
                    new_text = _replace_segment(c.text, comp, body)
                    if new_text is None:
                        new_text = _insert_segment(c.text, comp, body)
                    self.revise(c, new_text, when, by)
            else:
                # điều khoản mới (khoản 3a, Điều 10a): gắn vào Điều sẵn có nếu có
                dieu_pid = ":".join(e.dst.split(":")[:2])
                if comp.startswith("D") or e.dst == dieu_pid:
                    self.amend_article(e.dst, body, when, by, []) if RE_DIEU_HEAD.match(body) else \
                        self._new_article_chunk(e.dst, body, when, by)
                else:
                    sib = next(iter(self.corpus.chunks_for_provision(dieu_pid)), None)
                    self.new_version(e.dst, body, when, by, sib, dieu_id=sib.dieu_id if sib else dieu_pid)
        self.mark_partial(base_id)

    def amend_part(self, e: Edge, body: str, when: date | None, by: str) -> None:
        """Sửa một phần điều khoản: giữ phần không bị sửa. Không định vị được đoạn bị sửa thì giữ nguyên văn cũ và ghi
        kèm nội dung sửa đổi, thay vì để người đọc thấy bản cũ hoặc chỉ thấy đoạn mới."""
        base_id = e.dst.split(":")[0]
        self.mark_partial(base_id)
        chunks = self.current(e.dst, when)
        exact = [c for c in chunks if c.provision_id == e.dst]
        comp = e.dst.split(":")[-1]
        if e.method == "amend_title":
            return
        if e.method == "amend_lead":
            lines = body.splitlines()   # câu dẫn dừng trước điểm đầu tiên; điểm được sửa cùng câu có cạnh riêng
            body = "\n".join(lines[:next((i for i, ln in enumerate(lines) if i and RE_DIEM_LINE.match(ln)), len(lines))])
            if intro := [c for c in chunks if c.provision_id == e.dst + ":intro"]:
                targets, chunks = intro, intro
            else:
                # Khoản dài được tách theo điểm: mỗi chunk điểm đều mở đầu bằng câu dẫn của khoản.
                targets = exact or ([] if comp.startswith("D") else chunks)
            for c in targets:
                self.revise(c, _replace_lead(c.text, body), when, by)
            if targets:
                return
        elif e.method == "amend_append":
            body = re.sub(r"^(?:\.{3}|…)\s*", "", body)
            if exact:
                for c in exact:
                    self.revise(c, f"{c.text}\n{body}", when, by)
                return
            if chunks:
                self.new_version(f"{e.dst}:tail", body, when, by, chunks[-1])
                return
        if not chunks and not self.covering(e.dst, when)[1]:
            # Kho không có văn bản gốc của điều khoản: vẫn giữ đoạn mới, kèm câu dẫn để người đọc biết đây chỉ là một phần.
            self.new_version(e.dst, f"{e.evidence.strip()}\n{body}", when, by, None,
                             dieu_id=":".join(e.dst.split(":")[:2]))
            return
        note = f"[{by} sửa đổi, bổ sung{f' từ {when:%d/%m/%Y}' if when else ''}: {e.evidence.strip()} {body}]"
        _, cov = (e.dst, exact or chunks[-1:]) if chunks else self.covering(e.dst, when)
        for c in cov:
            old_seg = segment_for(c.text, comp) if c.provision_id != e.dst else None
            text = _replace_segment(c.text, comp, f"{old_seg}\n{note}") if old_seg else f"{c.text}\n{note}"
            self.revise(c, text or c.text, when, by)

    def _new_article_chunk(self, pid: str, body: str, when, by: str) -> None:
        c = self.new_version(pid, body, when, by, None, dieu_id=pid)
        if c is not None:
            self.corpus.articles.setdefault(pid, f"{c.citation}\n{body}")

    def amend_article(self, pid: str, body: str, when: date | None, by: str, old: list[Chunk]) -> None:
        """Sửa/bổ sung cả Điều: parse lại nội dung mới để giữ chunk cấp khoản."""
        from core.ingest.chunk import build_chunks
        from core.ingest.parse_structure import parse_text

        base_id = pid.split(":")[0]
        base_doc = self.docs.get(base_id)
        if old:
            self.close([c for c in old if when is None or c.valid_from is None or c.valid_from <= when], when, by)
        parsed = parse_text(body, base_id)
        arts = parsed.articles()
        if not arts or base_doc is None:
            self._new_article_chunk(pid, body, when, by)
            return
        art = arts[0]
        new_chunks, articles = build_chunks(parsed, base_doc)
        dieu_id = old[0].dieu_id if old else pid
        old_crumb = old[0].breadcrumb if old else base_doc.title
        # breadcrumb: giữ phần Chương/Mục cũ, thay phần Điều
        prefix = old_crumb.split(" › Điều ")[0] if " › Điều " in old_crumb else old_crumb
        head = f"Điều {art.number} {art.title}".strip()
        for nc in new_chunks:
            if nc.dieu_id != art.node_id:
                continue
            rel = nc.breadcrumb.split(" › ", 2)
            tail = f" › {rel[2]}" if len(rel) > 2 else ""
            self.new_version(nc.provision_id.replace(art.node_id, pid, 1), nc.text, when, by, None,
                             dieu_id=dieu_id, breadcrumb=f"{prefix} › {head}{tail}")
        full = articles.get(art.node_id, body)
        self.corpus.articles[f"{dieu_id}@{by}"] = full
        self.corpus.articles.setdefault(dieu_id, full)

    def replace_phrase(self, e: Edge, when: date | None, by: str) -> None:
        chunks = self.current(e.dst, when)
        target_pid, comp = e.dst, ""
        if not chunks:
            # Điểm nằm trong chunk của khoản: chỉ thay trong đoạn của điểm đó, không đụng các điểm khác.
            target_pid, chunks = self.covering(e.dst, when)
            comp = e.dst.split(":")[-1]
        op = RE_PHRASE_OP.search(e.evidence)
        if op and op.group("end"):
            chunks = chunks[-1:]  # khoản được tách theo điểm: "vào cuối khoản" là cuối chunk cuối
        for c in chunks:
            seg = segment_for(c.text, comp) if comp else c.text
            new_seg = apply_phrase(seg, e.evidence) if seg else None
            if new_seg is None:
                continue
            new_text = _replace_segment(c.text, comp, new_seg) if comp else new_seg
            self.revise(c, new_text or c.text, when, by)
        self.mark_partial(target_pid.split(":")[0])


def apply_validity(corpus: Corpus) -> None:
    ap = _Applier(corpus)
    ap.date_original_parts()
    events = [e for e in dict.fromkeys(corpus.edges) if e.type in _ORDER]
    # Hai văn bản cùng ngày hiệu lực sửa một điều khoản: văn bản ban hành sau áp dụng sau (khoản 25 Điều 5 Luật Thuế GTGT
    # bị Luật 149/2025 rồi Luật 09/2026 sửa, cùng từ 01/01/2026).
    events.sort(key=lambda e: (ap.source_effective(e) or date.min, _ORDER[e.type], ap.issued(e.src)))
    for e in events:
        if e.type == EdgeType.THAY_THE:
            ap.replace_doc(e)
        elif e.type == EdgeType.BAI_BO:
            ap.repeal(e)
        else:
            ap.amend(e)
    ap.cut_parts()
    ap.extend_exceptions()
    ap.add_notes()


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _form_chunks(chunks: list[Chunk], loc: str) -> list[Chunk]:
    """Các chunk của những mẫu được nêu ("Mẫu số 05, 06, 07 của Phụ lục I"): từ chunk mang số mẫu tới trước mẫu kế tiếp. Chunk
    nêu từ ba mẫu trở lên là bảng danh mục mẫu, không phải mẫu. Rỗng nếu có mẫu không tìm thấy."""
    names = {n.lower().lstrip("0") for m in re.finditer(r"[Mm]ẫu\s+số\s+(\d+[a-zđ]?\b(?:\s*(?:,|và)\s*(?:[Mm]ẫu\s+số\s+)?\d+[a-zđ]?\b)*)", loc)
             for n in re.findall(r"\d+[a-zđ]?", m.group(1))}
    heads: list[tuple[int, str]] = []
    for i, c in enumerate(chunks):
        found = {x.lower().lstrip("0") for x in re.findall(r"\bMẫu số\s+(\d+[a-zđ]?)\b", c.text)}
        if 0 < len(found) < 3:
            heads += [(i, x) for x in found]
    if not names or not names <= {x for _, x in heads}:
        return []
    out: list[int] = []
    for i, x in heads:
        if x in names:
            end = min((j for j, _ in heads if j > i), default=len(chunks))
            out += [k for k in range(i, end) if k not in out]
    return [chunks[k] for k in sorted(out)]


def _node_text(node_id: str, chunks: list[Chunk]) -> str:
    exact = [c for c in chunks if c.provision_id == node_id]
    if exact:
        return exact[0].text
    return "\n".join(c.text for c in chunks)


def _citation_for(pid: str, base_doc, amending_doc) -> str:
    parts = pid.split(":")[1:]
    labels = []
    for p in reversed(parts):
        if p.startswith("D"):
            labels.append(f"Điều {p[1:]}")
        elif p.startswith("K"):
            labels.append(f"Khoản {p[1:]}")
        elif p.startswith("PL"):
            labels.append(f"Phụ lục {p[2:]}")
        elif re.fullmatch(r"T\d+", p):
            continue  # khối thứ n của phụ lục
        else:
            labels.append(f"Điểm {p}")
    base = base_doc.display_name if base_doc else pid.split(":")[0]
    amend = f" (được sửa đổi, bổ sung bởi {amending_doc.display_name})" if amending_doc else ""
    return f"{' '.join(labels)} {base}{amend}"


def validity_code(chunk: Chunk, as_of: date) -> str:
    """Mã hiệu lực không phụ thuộc ngôn ngữ (cho giao diện): expired | conditional | amended | valid_until | valid.
    conditional: một phần chưa / không còn áp dụng, hoặc ngày bắt đầu còn phụ thuộc một văn bản khác (xem lưu ý trong nội dung)."""
    if not chunk.is_valid_at(as_of):
        return "expired"
    if conditional_at(chunk.text, as_of):
        return "conditional"
    if chunk.source_doc_id and chunk.source_doc_id != chunk.doc_id:
        return "amended"
    if chunk.valid_to:
        return "valid_until"
    return "valid"


def validity_label(chunk: Chunk, as_of: date, lang: str = "vi") -> str:
    from core.i18n_messages import msg

    code = validity_code(chunk, as_of)
    if code == "amended":
        return msg("validity_amended", lang, doc=chunk.source_doc_id)
    if code == "valid_until":  # valid_to là ngày đầu tiên hết hiệu lực: nhãn ghi ngày cuối cùng còn áp dụng
        return msg("validity_until", lang, date=f"{chunk.valid_to - timedelta(days=1):%d/%m/%Y}")
    return msg(f"validity_{code}", lang)


def with_validity(chunk: Chunk, **kw) -> Chunk:
    return replace(chunk, **kw)


# "Điều chỉnh mức giảm trừ gia cảnh quy định tại khoản 1 Điều 19 ...": văn bản (thường là Nghị quyết UBTVQH) thay mức
# tiền của một điều khoản mà không sửa câu chữ của nó. Graph chỉ có cạnh DAN_CHIEU, nên điều khoản gốc vẫn "còn hiệu
# lực" với mức cũ. Chỉ nhận câu mở đầu bằng "Điều chỉnh mức" (bỏ qua "trình Chính phủ xem xét điều chỉnh mức ...").
RE_ADJUSTS_AMOUNT = re.compile(r"^(?:Điều\s+\d+[a-zđ]?\.[^\n]*\n)?(?:\d+[a-zđ]?\.\s*)?Điều chỉnh (?:các )?mức\b",
                               re.IGNORECASE)


@dataclass(frozen=True)
class Adjustment:
    doc_id: str
    valid_from: date | None
    citation: str


def amount_adjustments(corpus: Corpus, provision_ids: list[str], as_of: date,
                       since: date | None = None, graph: EdgeView | None = None) -> list[Adjustment]:
    """Văn bản còn hiệu lực tại as_of điều chỉnh mức tiền của các điều khoản này (hoặc điều khoản mà chúng sửa đổi),
    có hiệu lực sau `since` (ngày bắt đầu áp dụng nội dung đang xét). graph: cạnh đọc từ Neo4j; None = trong corpus."""
    g = graph if graph is not None else corpus
    targets: set[str] = set()
    for pid in provision_ids:
        targets.add(pid)
        targets.update(e.dst for e in g.out_edges(pid, {EdgeType.SUA_DOI_BO_SUNG}))
    own_docs = {pid.split(":")[0] for pid in provision_ids}
    out: dict[str, Adjustment] = {}
    for t in targets:
        for e in g.in_edges(t, {EdgeType.DAN_CHIEU}):
            src_doc = e.src.split(":")[0]
            if src_doc in own_docs or src_doc in out:
                continue
            for c in corpus.chunks_for_provision(e.src, as_of):
                if not RE_ADJUSTS_AMOUNT.match(c.text):
                    continue
                if since and c.valid_from and c.valid_from <= since:
                    continue
                out[src_doc] = Adjustment(src_doc, c.valid_from, c.citation)
                break
    return sorted(out.values(), key=lambda a: a.valid_from or date.min)
