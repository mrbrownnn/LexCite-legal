"""Parse cấu trúc văn bản pháp luật bằng quy tắc (không dùng LLM).

Đầu vào: văn bản thuần (mỗi đoạn một dòng). Đầu ra: danh sách nút gốc
(Phần/Chương/Mục/Điều/Phụ lục) dạng cây, mỗi nút có id ổn định:

    45/2019/QH14:D105            Điều 105
    45/2019/QH14:D105:K1         Khoản 1 Điều 105
    45/2019/QH14:D105:K1:a       Điểm a Khoản 1 Điều 105
    45/2019/QH14:D105:K1:a:a1    Tiết a1 (điểm con) thuộc điểm a
    45/2019/QH14:D10a:K3a        Điều 10a, khoản 3a (điều/khoản được bổ sung chèn giữa)

Chương/Mục chỉ là nút nhóm, không xuất hiện trong id của Điều vì số Điều
là duy nhất trong một văn bản.

Các biến thể định dạng thường gặp ở bản xuất HTML của vbpl.vn / Công báo:
- "Điều 1." / "Điều 1:" / "Điều 1 ." / "ĐIỀU 1." / "**Điều 1.**", tiêu đề Điều có thể nằm ở dòng kế tiếp;
- khoản "1." / "1)" / "1-" (văn bản cũ); khoản chèn "3a."; điểm "a)" ... "đ)"; điểm con "a1)";
- "Phần thứ nhất", "Chương I" (tiêu đề cùng dòng hoặc dòng sau), "Mục 1" (có hoặc không có Chương);
- khối trích dẫn sửa đổi trong ngoặc kép “…” hoặc "…" kéo dài nhiều dòng (chứa cả "Điều", khoản):
  coi là nội dung của nút đang mở, không mở nút mới;
- "PHỤ LỤC I" với bảng markdown: mọi dòng sau đó thuộc phụ lục cho tới phụ lục kế tiếp;
- khối chữ ký / nơi nhận ở cuối ("Nơi nhận:", "TM. CHÍNH PHỦ", "CHỦ TỊCH"...) tách ra ParseResult.signature.

Heuristic "đoạn kết của khoản" (Node.tail): sau danh sách điểm, một dòng không đánh số
được coi là đoạn kết thuộc khoản (không thuộc điểm cuối) khi đồng thời:
  (1) câu dẫn của khoản kết thúc bằng ":",
  (2) điểm cuối cùng đã kết thúc bằng "." (danh sách đã đóng),
  (3) dòng mới bắt đầu bằng chữ hoa và kết thúc bằng ".".
Giới hạn: một điểm có nhiều đoạn văn hoàn chỉnh (đoạn đầu kết thúc bằng ".", đoạn sau viết
hoa) sẽ bị gán nhầm đoạn sau cho khoản; ngược lại đoạn kết không kết thúc bằng "." (ví dụ
kết thúc bằng ":" để dẫn tiếp gạch đầu dòng) vẫn bị gắn vào điểm cuối.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from core.models import Node, NodeLevel
from core.text.normalize import normalize_unicode

_SEP = r"[.:\-–]"
RE_PHAN = re.compile(r"^(?:Phần|PHẦN)\s+((?:thứ|THỨ|Thứ)\s+[^\s.:\-–]+|[IVXLC]+|\d+)\s*(?:" + _SEP + r"\s*(.*)|(.*))$")
RE_CHUONG = re.compile(r"^(?:Chương|CHƯƠNG)\s+([IVXLC]+|\d+)\b\s*(?:" + _SEP + r"\s*(.*)|(.*))$")
RE_MUC = re.compile(r"^(?:Mục|MỤC)\s+(\d+|[IVXLC]+)\b\s*(?:" + _SEP + r"\s*(.*)|(.*))$")
# "Điêu" (sai dấu) có trong bản gốc trên vbpl.vn, ví dụ "Điêu 38." Luật BHXH 41/2024/QH15.
RE_DIEU = re.compile(r"^(?:Điều|ĐIỀU|Điêu)\s+(\d+[a-zA-ZđĐ]?)\b\s*(?:" + _SEP + r"\s*(.*)|$)")
# "6 . Trụ sở của người nộp thuế ..." (Luật 108/2025/QH15): khoảng trắng thừa trước dấu chấm trong bản gốc.
RE_KHOAN = re.compile(r"^(\d{1,3}[a-zđ]?)(?:\s?\.(?!\d)|\)|\s*[-–](?!\d))\s*(\S.*)$")
RE_DIEM = re.compile(r"^([a-zđ])(\d{0,2})\)\s*(\S.*)$")
RE_PHU_LUC = re.compile(
    r"^(?:PHỤ LỤC|Phụ lục)(?:\s+(?:SỐ|số)\s*)?(?:\s+([IVXLC]+|\d+[a-zA-Z]?))?\b\s*(?:" + _SEP + r"\s*(.*)|(.*))$"
)
RE_SIGNATURE = re.compile(
    r"^(?:Nơi nhận\s*:"
    r"|(?:TM|T/M|KT|TL|TUQ|Q|TQ|PP)\.?\s+[A-ZĐ][A-ZĐÀ-Ỹ ]{2,}"
    r"|(?:Hiến pháp|Bộ luật|Luật|Nghị quyết|Pháp lệnh) này (?:đã )?được .{3,200}?thông qua ngày)"
)
RE_SIGNER_ROLE = re.compile(
    r"^(?:CHỦ TỊCH|PHÓ CHỦ TỊCH|THỦ TƯỚNG|PHÓ THỦ TƯỚNG|BỘ TRƯỞNG|THỨ TRƯỞNG|CHỦ NHIỆM|THỐNG ĐỐC|"
    r"PHÓ THỐNG ĐỐC|TỔNG KIỂM TOÁN NHÀ NƯỚC|CHÁNH ÁN|VIỆN TRƯỞNG)(?:\s+QUỐC HỘI|\s+NƯỚC)?$"
)
RE_MD_HEADING = re.compile(r"^#{1,6}\s+")

OPEN_QUOTES = "“\""
CLOSE_QUOTES = "”\""
# Câu dẫn sửa đổi ("đ) Sửa đổi, bổ sung tên của khoản 6 ...", "3. Sửa đổi, bổ sung một số điểm, khoản của Điều 5 như sau:").
RE_AMEND_LINE = re.compile(
    r"^(?P<num>\d+|[a-zđ])[.)]\s+(?:Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Bỏ)\b[^“\"]*?"
    r"\b(?:điểm|khoản|Điều|cụm từ|Phụ lục|tiêu đề)\b")
DIEM_ORDER = "abcdđeghiklmnopqrstuvxy"


@dataclass
class ParseResult:
    roots: list[Node]
    preamble: str                     # phần đầu văn bản trước Điều/Chương đầu tiên (căn cứ ban hành...)
    signature: str = ""               # phần cuối sau điều khoản thi hành (nơi nhận, chữ ký) — để trống nếu không tách được

    def iter_nodes(self):
        for r in self.roots:
            yield from r.walk()

    def by_id(self) -> dict[str, Node]:
        return {n.node_id: n for n in self.iter_nodes()}

    def articles(self) -> list[Node]:
        return [n for n in self.iter_nodes() if n.level == NodeLevel.DIEU]


def _next_depth(depth: int, line: str) -> int:
    """Độ sâu ngoặc kép sau dòng này, duyệt từng ký tự: “ mở, ” đóng; ngoặc thẳng " xét theo ngữ cảnh.

    Bản trên vbpl.vn hay ghép lẫn ngoặc cong và ngoặc thẳng trong cùng một cặp (“Buôn bán", "Hàng cấm”,
    biển “Cấm đi ngược chiều"); nếu chỉ đếm ngoặc cong, cặp lẫn làm độ sâu kẹt ở 1 và mọi Điều sau đó
    bị nuốt vào khối trích dẫn (NĐ 98/2020, NĐ 168/2024, TT 91/2026). Ngoặc thẳng đứng sau chữ/dấu câu
    và đứng trước khoảng trắng, dấu câu hoặc cuối dòng là ngoặc đóng; ngoặc đóng khi độ sâu đã là 0
    (bản gốc quên ngoặc mở, ví dụ NĐ 238/2026 Điều 8) không mở khối trích dẫn mới.
    """
    n = len(line)
    for i, ch in enumerate(line):
        if ch == "“":
            depth += 1
        elif ch == "”":
            depth = max(0, depth - 1)
        elif ch == '"':
            prev = line[i - 1] if i else " "
            nxt = line[i + 1] if i + 1 < n else " "
            nxt_ends = nxt.isspace() or nxt in ".,;:)]”"
            closing = nxt_ends and prev not in "(“[" and not (prev.isspace() and nxt.isspace())
            opening = (prev.isspace() or prev in "(“[") and not nxt_ends
            if closing:
                depth = max(0, depth - 1)
            elif opening:
                depth += 1
            else:
                depth = depth - 1 if depth else 1
    return depth


_DIEM_ORDER = "abcdđefghijklmnopqrstuvwxyz"  # "đ" đứng sau "d", không phải sau "z"


def _split_num(num: str) -> tuple[int, str]:
    m = re.match(r"(\d+)([a-zđ]?)", num)
    return (int(m.group(1)), m.group(2)) if m else (0, "")


def _khoan_follows(number: str, current: Node | None) -> bool:
    """Số khoản hợp lệ tiếp theo: 1 -> 2 -> 3 -> 3a -> 3b -> 4 ...

    Chấp nhận nhảy đúng một số (3 -> 5, hoặc bắt đầu bằng 2): bản HTML nguồn đôi khi hỏng nhãn một khoản ("iú tư xây
    dựng ..." thay cho "4. Dự án đầu tư ..." ở Điều 19 NĐ 96/2026). Không chấp nhận thì mọi khoản sau đó bị gộp vào
    khoản trước và dẫn chiếu tới chúng trỏ vào chỗ không có."""
    base, suf = _split_num(number)
    if current is None:
        return number in ("1", "2")
    cb, cs = _split_num(current.number)
    if not suf:
        return base in (cb + 1, cb + 2)
    return base == cb and (not cs or _DIEM_ORDER.find(suf) > _DIEM_ORDER.find(cs))


def _header_parts(m: re.Match) -> tuple[str, str, bool]:
    """(số, tiêu đề, có dấu phân cách). Dòng không có dấu phân cách chỉ là tiêu đề nếu phần còn lại viết hoa."""
    num = m.group(1) or ""
    if m.group(2) is not None:
        return num, m.group(2).strip(), True
    rest = (m.group(3) or "").strip()
    return num, rest, False


def _is_upper_title(s: str) -> bool:
    return not s or (s == s.upper() and any(ch.isalpha() for ch in s))


def _clean_line(raw: str) -> str:
    line = normalize_unicode(raw).strip()
    if not line.startswith("|"):
        line = RE_MD_HEADING.sub("", line)
        if "**" in line or "__" in line:
            line = line.replace("**", "").replace("__", "").strip()
    return line


def _ends_with(text: str, chars: str) -> bool:
    t = text.rstrip().rstrip("”\"").rstrip()
    return bool(t) and t[-1] in chars


def parse_text(text: str, doc_id: str) -> ParseResult:
    lines = [_clean_line(raw) for raw in text.splitlines()]
    lines = [ln for ln in lines if ln]

    roots: list[Node] = []
    preamble: list[str] = []
    signature: list[str] = []
    phan: Node | None = None
    chuong: Node | None = None
    muc: Node | None = None
    dieu: Node | None = None
    khoan: Node | None = None
    diem: Node | None = None
    diem_main: Node | None = None          # điểm cấp 1 gần nhất (cha của điểm con a1, a2...)
    appendix: Node | None = None
    tail_owner: Node | None = None         # khoản/Điều đang nhận đoạn kết sau danh sách điểm
    pending_title_for: Node | None = None  # Phần/Chương/Mục/Điều/Phụ lục có tiêu đề ở dòng kế tiếp
    title_cont_for: Node | None = None     # Phần/Chương/Mục có tiêu đề viết hoa có thể còn tiếp ở dòng sau
    in_signature = False
    quote_depth = 0
    seen_ids: set[str] = set()

    def current_container() -> Node | None:
        return muc or chuong or phan

    def append_text(node: Node, line: str) -> None:
        node.text = f"{node.text}\n{line}" if node.text else line

    def add_content(line: str) -> bool:
        """Gắn dòng nội dung vào nút sâu nhất đang mở. False nếu chưa có nút nào."""
        if appendix is not None:
            append_text(appendix, line)
        elif tail_owner is not None:
            tail_owner.tail = f"{tail_owner.tail}\n{line}" if tail_owner.tail else line
        elif (target := diem or khoan or dieu) is not None:
            append_text(target, line)
        else:
            return False
        return True

    def unique_id(node_id: str) -> str:
        if node_id in seen_ids:  # trùng số (lỗi nguồn) -> giữ id duy nhất
            node_id = f"{node_id}_{len(seen_ids)}"
        seen_ids.add(node_id)
        return node_id

    def attach_top(node: Node) -> None:
        parent = current_container()
        if parent is None:
            roots.append(node)
        else:
            node.parent_id = parent.node_id
            parent.children.append(node)

    def structural(line: str) -> bool:
        return bool(RE_DIEU.match(line) or RE_MUC.match(line) or RE_CHUONG.match(line) or RE_PHAN.match(line)
                    or RE_PHU_LUC.match(line))

    for line in lines:
        # Khối chữ ký: "Nơi nhận:" luôn kết thúc nội dung (kể cả khi ngoặc kép bị bỏ quên không đóng).
        if not in_signature and appendix is None and dieu is not None and (
            line.startswith("Nơi nhận") and RE_SIGNATURE.match(line)
            or quote_depth == 0 and pending_title_for is None
            and (RE_SIGNATURE.match(line) or RE_SIGNER_ROLE.match(line))
        ):
            in_signature, quote_depth, pending_title_for = True, 0, None
        if in_signature:
            m = RE_PHU_LUC.match(line)
            if not (m and (_header_parts(m)[2] or _is_upper_title(_header_parts(m)[1]))):
                signature.append(line)
                continue
            in_signature = False

        # Đang ở trong đoạn trích dẫn: mọi thứ là nội dung, trừ khi gặp "Điều <số kế tiếp>." không có ngoặc mở
        # ở đầu dòng: đó là Điều thật của văn bản (khối trích dẫn trước bị quên ngoặc đóng, ví dụ
        # NĐ 226/2025 Điều 1 -> Điều 2), không phải Điều được trích dẫn (luôn bắt đầu bằng ngoặc).
        if quote_depth > 0 and appendix is None and dieu is not None and (m := RE_DIEU.match(line)) \
                and _split_num(m.group(1)) == (_split_num(dieu.number)[0] + 1, ""):
            quote_depth = 0
        # Tương tự với khoản / điểm: câu dẫn sửa đổi mang đúng số kế tiếp (NĐ 226/2025 Điều 1 khoản 2 điểm d, NĐ 50/2026
        # Điều 13 khoản 3 điểm b quên ngoặc đóng, mọi câu sửa đổi phía sau bị nuốt vào đoạn trích).
        if quote_depth > 0 and appendix is None and khoan is not None and (m := RE_AMEND_LINE.match(line)):
            num = m.group("num")
            if num.isdigit():
                follows = _split_num(num) == (_split_num(khoan.number)[0] + 1, "")
            else:
                follows = (diem is not None and diem.number in DIEM_ORDER and num in DIEM_ORDER
                           and DIEM_ORDER.index(num) == DIEM_ORDER.index(diem.number) + 1)
            if follows:
                quote_depth = 0
        if quote_depth > 0:
            if not add_content(line):
                preamble.append(line)
            quote_depth = _next_depth(quote_depth, line)
            continue

        if line[0] in OPEN_QUOTES and (diem or khoan or dieu or tail_owner or appendix) is not None:
            add_content(line)
            quote_depth = _next_depth(0, line)
            pending_title_for = None
            continue

        # Tiêu đề Phần/Chương/Mục viết hoa ngắt thành nhiều dòng ("... CỦA NGHỊ ĐỊNH SỐ" / "96/2024/NĐ-CP NGÀY ..."):
        # ghép các dòng viết hoa liền sau vào tiêu đề, để câu dẫn sửa đổi trong Chương tìm được văn bản đích.
        if title_cont_for is not None:
            node, title_cont_for = title_cont_for, None
            if (not structural(line) and not line.startswith("|") and line[0] not in OPEN_QUOTES
                    and _is_upper_title(line) and _is_upper_title(node.title) and len(node.title) + len(line) <= 400):
                node.title = f"{node.title} {line}"
                title_cont_for = node
                continue

        if pending_title_for is not None:
            node, pending_title_for = pending_title_for, None
            if not structural(line) and not line.startswith("|"):
                if node.level == NodeLevel.DIEU:
                    is_title = (len(line) <= 200 and not _ends_with(line, ".;:,")
                                and not RE_KHOAN.match(line) and not RE_DIEM.match(line))
                else:
                    is_title = not RE_KHOAN.match(line) and not line.startswith("(")
                if is_title:
                    node.title = line
                    if node.level in (NodeLevel.PHAN, NodeLevel.CHUONG, NodeLevel.MUC) and _is_upper_title(line):
                        title_cont_for = node
                    continue

        # ---- Phụ lục: từ đây tới phụ lục kế tiếp mọi dòng là nội dung phụ lục.
        if m := RE_PHU_LUC.match(line):
            num, title, has_sep = _header_parts(m)
            if has_sep or _is_upper_title(title):
                num = num or str(sum(1 for r in roots if r.level == NodeLevel.PHU_LUC) + 1)
                appendix = Node(unique_id(f"{doc_id}:PL{num}"), doc_id, NodeLevel.PHU_LUC, num, title=title)
                roots.append(appendix)
                phan = chuong = muc = dieu = khoan = diem = diem_main = tail_owner = None
                if not title:
                    pending_title_for = appendix
                continue
        if appendix is not None:
            append_text(appendix, line)
            quote_depth = _next_depth(0, line)
            continue

        if m := RE_PHAN.match(line):
            num, title, has_sep = _header_parts(m)
            if has_sep or _is_upper_title(title):
                key = num.upper().replace(" ", "_")
                phan = Node(unique_id(f"{doc_id}:P{key}"), doc_id, NodeLevel.PHAN, num, title=title)
                roots.append(phan)
                chuong = muc = dieu = khoan = diem = diem_main = tail_owner = None
                if not title:
                    pending_title_for = phan
                else:
                    title_cont_for = phan
                continue

        if m := RE_CHUONG.match(line):
            num, title, has_sep = _header_parts(m)
            if has_sep or _is_upper_title(title):
                cid = f"{doc_id}:C{num}"
                if cid in seen_ids and phan is not None:  # số Chương đánh lại từ đầu trong mỗi Phần
                    cid = f"{phan.node_id}:C{num}"
                chuong = Node(unique_id(cid), doc_id, NodeLevel.CHUONG, num, title=title)
                muc = dieu = khoan = diem = diem_main = tail_owner = None
                if phan is not None:
                    chuong.parent_id = phan.node_id
                    phan.children.append(chuong)
                else:
                    roots.append(chuong)
                if not title:
                    pending_title_for = chuong
                else:
                    title_cont_for = chuong
                continue

        if m := RE_MUC.match(line):
            num, title, has_sep = _header_parts(m)
            if has_sep or _is_upper_title(title):
                parent = chuong or phan
                muc = Node(unique_id(f"{parent.node_id if parent else doc_id}:M{num}"), doc_id, NodeLevel.MUC, num,
                           title=title, parent_id=parent.node_id if parent else None)
                if parent is not None:
                    parent.children.append(muc)
                else:
                    roots.append(muc)
                dieu = khoan = diem = diem_main = tail_owner = None
                if not title:
                    pending_title_for = muc
                else:
                    title_cont_for = muc
                continue

        if m := RE_DIEU.match(line):
            number = m.group(1).lower()
            title = (m.group(2) or "").strip()
            dieu = Node(unique_id(f"{doc_id}:D{number}"), doc_id, NodeLevel.DIEU, number,
                        title=title.rstrip(".").strip())
            attach_top(dieu)
            khoan = diem = diem_main = tail_owner = None
            if not title:
                pending_title_for = dieu
            quote_depth = _next_depth(0, line)
            continue

        if dieu is None:
            preamble.append(line)
            continue

        if (m := RE_KHOAN.match(line)) and _khoan_follows(m.group(1), khoan):
            number = m.group(1)
            khoan = Node(f"{dieu.node_id}:K{number}", doc_id, NodeLevel.KHOAN, number, text=m.group(2),
                         parent_id=dieu.node_id)
            dieu.children.append(khoan)
            diem = diem_main = tail_owner = None
            quote_depth = _next_depth(0, line)
            continue

        if m := RE_DIEM.match(line):
            letter, sub, body = m.group(1), m.group(2), m.group(3)
            if sub and diem_main is not None and diem_main.number == letter:
                parent, number = diem_main, f"{letter}{sub}"
            else:
                parent, number = (khoan or dieu), f"{letter}{sub}"
            diem = Node(f"{parent.node_id}:{number}", doc_id, NodeLevel.DIEM, number, text=body,
                        parent_id=parent.node_id)
            parent.children.append(diem)
            if parent.level != NodeLevel.DIEM:
                diem_main = diem
            tail_owner = None
            quote_depth = _next_depth(0, line)
            continue

        # Đoạn kết sau danh sách điểm (xem heuristic ở đầu module).
        owner = khoan or dieu
        if (diem is not None and tail_owner is None and _ends_with(owner.text, ":")
                and _ends_with(diem.text, ".") and line[0].isupper() and _ends_with(line, ".")):
            tail_owner = owner
            diem = diem_main = None

        add_content(line)
        quote_depth = _next_depth(0, line)

    return ParseResult(roots=roots, preamble="\n".join(preamble), signature="\n".join(signature))
