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
  - thay/bỏ cụm từ (cạnh method="replace_phrase"): phiên bản mới = nội dung hiện hành với cụm từ đã thay.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import TYPE_CHECKING

from core.models import Chunk, Edge, EdgeType, ValidityStatus

if TYPE_CHECKING:
    from core.corpus import Corpus
    from core.graph.view import EdgeView

RE_AFTER_NHU_SAU = re.compile(r"như sau\s*:\s*(.*)", re.DOTALL)
RE_QUOTED_PHRASE = re.compile(r"[“\"]([^”\"]+)[”\"]")
RE_DIEU_HEAD = re.compile(r"^(?:Điều|ĐIỀU)\s+(\d+[a-zA-Z]?)\b")
_ORDER = {EdgeType.THAY_THE: 0, EdgeType.SUA_DOI_BO_SUNG: 1, EdgeType.BAI_BO: 2}
# Nội dung là điều khoản hiệu lực ("Luật này có hiệu lực thi hành từ ngày ..."): chỉ hợp lệ khi điều khoản bị sửa
# cũng là điều khoản hiệu lực (Điều "Hiệu lực thi hành"); nếu không, đó là dấu hiệu trích nhầm đích / nhầm đoạn.
RE_EFFECT_CLAUSE = re.compile(
    r"^(?:\d+[a-z]?\.\s*|[a-zđ]\)\s*)?(?:Bộ luật|Luật|Nghị định|Thông tư(?: liên tịch)?|Nghị quyết|Pháp lệnh|Quyết định)"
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
        return re.compile(r"^\d{1,3}[a-z]?(?:\.(?!\d)|\)|\s*[-–])\s*\S")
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
        m = re.match(r"^([a-zđ]\d*|\d{1,3}[a-z]?)[.)\-]", ln)
        if m and sib.match(ln) and _sort_key(("K" if component.startswith("K") else "") + m.group(1)) > key:
            pos = i
            break
    return "\n".join(lines[:pos] + new.splitlines() + lines[pos:])


def _sort_key(component: str) -> tuple:
    c = component[1:] if component[:1] in "DK" and component[1:2].isdigit() else component
    m = re.match(r"(\d*)(\D*)(\d*)", c)
    order = "abcdđefghijklmnopqrstuvwxyz"
    letters = tuple(order.index(ch) if ch in order else 99 for ch in m.group(2))
    return (int(m.group(1) or 0), letters, int(m.group(3) or 0))


class _Applier:
    def __init__(self, corpus: Corpus):
        self.corpus = corpus
        self.docs = corpus.docs

    def doc_effective(self, node_id: str) -> date | None:
        d = self.docs.get(node_id.split(":")[0])
        return d.effective_date if d else None

    # ---------------------------------------------------------------- helpers
    def parsed_text(self, node_id: str) -> str:
        """Toàn văn nút từ cây đã parse, khi nút không có chunk riêng (điểm nằm trong chunk của khoản)."""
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
        when = self.doc_effective(e.src)
        base_eff = self.doc_effective(e.dst)
        if when and base_eff and when < base_eff:
            return base_eff
        return when

    def section_articles(self, node_id: str) -> list[str] | None:
        """Các Điều thuộc nút Chương / Mục (id "<văn bản>:C<n>[:M<n>]"); None nếu không phải nút Chương / Mục."""
        if not re.search(r":C[^:]+(?::M[^:]+)?$", node_id):
            return None
        parsed = self.corpus._parsed.get(node_id.split(":")[0])
        node = parsed.by_id().get(node_id) if parsed is not None else None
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

    def repeal(self, e: Edge) -> None:
        if e.dst.startswith("ext/"):
            return
        if e.dst in self.docs:
            return self.replace_doc(e)
        if (arts := self.section_articles(e.dst)) is not None:
            for a in arts:
                self.repeal(replace(e, dst=a))
            return
        when = self.event_date(e)
        by = e.src.split(":")[0]
        chunks = self.current(e.dst, when)
        if chunks:
            self.close([c for c in chunks if when is None or c.valid_from is None or c.valid_from < when]
                       or chunks, when, by)
        else:  # điểm/khoản nằm trong chunk lớn hơn: phiên bản mới của chunk đó, bỏ đoạn bị bãi bỏ
            anc, cov = self.covering(e.dst, when)
            comp = e.dst.split(":")[-1]
            for c in cov:
                new_text = _replace_segment(c.text, comp, None)
                if new_text is None:
                    continue
                self.close([c], when, by)
                self.new_version(anc, new_text, when, by, c)
        self.mark_partial(e.dst.split(":")[0])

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
        src_chunks = self.corpus.chunks_for_provision(e.src)
        body = amended_content(_node_text(e.src, src_chunks) or self.parsed_text(e.src))
        if not body:
            return
        comp = e.dst.split(":")[-1]
        # Một câu dẫn sửa nhiều điều khoản: lấy đúng đoạn của điều khoản này.
        if sum(1 for x in self.corpus.out_edges(e.src, {EdgeType.SUA_DOI_BO_SUNG}) if x.method != "replace_phrase") > 1:
            body = segment_for(body, comp) or body
        if RE_EFFECT_CLAUSE.match(body) and not self.is_effect_provision(e.dst):
            return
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
                    self.close([c], when, by)
                    self.new_version(anc, new_text, when, by, c)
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
        phrases = RE_QUOTED_PHRASE.findall(e.evidence)
        if not phrases:
            return
        old_p = phrases[0]
        new_p = phrases[1] if len(phrases) > 1 and re.search(r"\bbằng\b", e.evidence) else ""
        chunks = self.current(e.dst, when)
        target_pid = e.dst
        if not chunks:
            target_pid, chunks = self.covering(e.dst, when)
        for c in chunks:
            if old_p not in c.text:
                continue
            new_text = c.text.replace(old_p, new_p)
            new_text = re.sub(r"[ \t]{2,}", " ", new_text)
            self.close([c], when, by)
            self.new_version(c.provision_id, new_text, when, by, c)
        self.mark_partial(target_pid.split(":")[0])


def apply_validity(corpus: Corpus) -> None:
    ap = _Applier(corpus)
    events = [e for e in dict.fromkeys(corpus.edges) if e.type in _ORDER]
    events.sort(key=lambda e: (ap.doc_effective(e.src) or date.min, _ORDER[e.type]))
    for e in events:
        if e.type == EdgeType.THAY_THE:
            ap.replace_doc(e)
        elif e.type == EdgeType.BAI_BO:
            ap.repeal(e)
        else:
            ap.amend(e)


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
        else:
            labels.append(f"Điểm {p}")
    base = base_doc.display_name if base_doc else pid.split(":")[0]
    amend = f" (được sửa đổi, bổ sung bởi {amending_doc.display_name})" if amending_doc else ""
    return f"{' '.join(labels)} {base}{amend}"


def validity_code(chunk: Chunk, as_of: date) -> str:
    """Mã hiệu lực không phụ thuộc ngôn ngữ (cho giao diện): expired | amended | valid_until | valid."""
    if not chunk.is_valid_at(as_of):
        return "expired"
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
