"""Kiểu dữ liệu dùng chung cho lõi RAG."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


class DocType(StrEnum):
    HIEN_PHAP = "Hiến pháp"
    BO_LUAT = "Bộ luật"
    LUAT = "Luật"
    NGHI_QUYET = "Nghị quyết"
    PHAP_LENH = "Pháp lệnh"
    NGHI_DINH = "Nghị định"
    QUYET_DINH = "Quyết định"
    THONG_TU = "Thông tư"
    CONG_VAN = "Công văn"
    KHAC = "Khác"


# Thứ bậc pháp lý: số nhỏ hơn = hiệu lực cao hơn (dùng để xếp Luật trước Thông tư).
LEGAL_RANK = {
    DocType.HIEN_PHAP: 0, DocType.BO_LUAT: 1, DocType.LUAT: 1, DocType.NGHI_QUYET: 2,
    DocType.PHAP_LENH: 2, DocType.NGHI_DINH: 3, DocType.QUYET_DINH: 4, DocType.THONG_TU: 5,
    DocType.CONG_VAN: 8, DocType.KHAC: 9,
}


class ValidityStatus(StrEnum):
    CON_HIEU_LUC = "Còn hiệu lực"
    HET_HIEU_LUC_MOT_PHAN = "Hết hiệu lực một phần"
    HET_HIEU_LUC = "Hết hiệu lực"
    CHUA_CO_HIEU_LUC = "Chưa có hiệu lực"


class NodeLevel(StrEnum):
    PHAN = "phan"
    CHUONG = "chuong"
    MUC = "muc"
    DIEU = "dieu"
    KHOAN = "khoan"
    DIEM = "diem"
    PHU_LUC = "phu_luc"


@dataclass
class Document:
    doc_id: str                       # = số hiệu, ví dụ "45/2019/QH14"
    title: str                        # "Bộ luật Lao động"
    doc_type: DocType
    issuer: str = ""
    issued_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None   # ngày hết hiệu lực toàn bộ (nếu có)
    status: ValidityStatus = ValidityStatus.CON_HIEU_LUC
    legal_field: str = ""                   # lĩnh vực: "lao_dong", "thue_tncn"...
    source_url: str = ""
    ocr: bool = False
    aliases: list[str] = field(default_factory=list)  # "BLLĐ 2019", "Bộ luật Lao động 2019"
    # Trường phụ từ manifest (fetch_url, notes, verified_from, unverified, amended_by, replaced_by, guides...)
    # và "official_fields": các trường metadata lấy từ nguồn chính thức, không bị heuristic ghi đè.
    extra: dict = field(default_factory=dict)

    def is_official(self, name: str) -> bool:
        return name in self.extra.get("official_fields", ())

    @property
    def rank(self) -> int:
        return LEGAL_RANK.get(self.doc_type, 9)

    @property
    def display_name(self) -> str:
        return f"{self.title} số {self.doc_id}"


@dataclass
class Node:
    """Một nút trong cây cấu trúc văn bản."""
    node_id: str                      # "45/2019/QH14:D105:K1:a"
    doc_id: str
    level: NodeLevel
    number: str                       # "105", "1", "a", "VII"
    title: str = ""                   # tiêu đề Chương/Mục/Điều
    text: str = ""                    # nội dung riêng của nút (không gồm con)
    parent_id: str | None = None
    children: list[Node] = field(default_factory=list)
    tail: str = ""                    # đoạn kết sau danh sách điểm/khoản con, vẫn thuộc nút này

    def full_text(self) -> str:
        """Toàn văn nút kèm các nút con, giữ nguyên định dạng đánh số."""
        parts: list[str] = []
        head = self.label()
        if self.level in (NodeLevel.DIEU, NodeLevel.CHUONG, NodeLevel.MUC, NodeLevel.PHU_LUC):
            parts.append(f"{head}. {self.title}".strip(". ") if self.title else head)
            if self.text:
                parts.append(self.text)
        elif self.level == NodeLevel.KHOAN:
            parts.append(f"{self.number}. {self.text}".strip())
        elif self.level == NodeLevel.DIEM:
            parts.append(f"{self.number}) {self.text}".strip())
        else:
            parts.append(self.text)
        for c in self.children:
            parts.append(c.full_text())
        if self.tail:
            parts.append(self.tail)
        return "\n".join(p for p in parts if p)

    def label(self) -> str:
        return {
            NodeLevel.PHAN: f"Phần {self.number}",
            NodeLevel.CHUONG: f"Chương {self.number}",
            NodeLevel.MUC: f"Mục {self.number}",
            NodeLevel.DIEU: f"Điều {self.number}",
            NodeLevel.KHOAN: f"Khoản {self.number}",
            NodeLevel.DIEM: f"Điểm {self.number}",
            NodeLevel.PHU_LUC: f"Phụ lục {self.number}",
        }[self.level]

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


RE_VALIDITY_NOTE = re.compile(r"\n?^\[Lưu ý hiệu lực: .*\]$", re.MULTILINE)


@dataclass
class Chunk:
    """Đơn vị tìm kiếm (Khoản/Điểm) — trỏ về Điều cha để đưa vào model."""
    chunk_id: str                     # = provision_id hoặc provision_id@version
    provision_id: str                 # id điều khoản logic, ví dụ "45/2019/QH14:D35:K1"
    doc_id: str
    dieu_id: str                      # id Điều chứa chunk (small-to-big)
    text: str                         # nội dung gốc của khoản/điểm
    breadcrumb: str                   # "Bộ luật Lao động 2019 › Chương III ... › Điều 35 ... › Khoản 1"
    citation: str                     # "Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14"
    valid_from: date | None = None
    valid_to: date | None = None      # None = vô thời hạn
    amended_by: list[str] = field(default_factory=list)
    source_doc_id: str | None = None  # văn bản chứa nội dung này (khác doc_id nếu là nội dung sau sửa đổi)
    kind: str = "provision"           # provision | table | unstructured
    legal_field: str = ""
    rank: int = 9
    ocr: bool = False
    injection_score: float = 0.0      # điểm nghi chèn lệnh (core.security), chấm khi nạp tài liệu riêng

    @property
    def embed_text(self) -> str:
        """Chuỗi để embed / index / rerank: đường dẫn ngữ cảnh + nội dung."""
        return f"{self.breadcrumb}\n{self.search_text}"

    @property
    def search_text(self) -> str:
        """Nội dung không kèm lưu ý hiệu lực do hệ thống thêm: lưu ý trích câu của điều khoản khác, để nguyên thì nhiều
        khoản mang cùng câu đó sẽ lấn át chính điều khoản gốc khi tìm."""
        return RE_VALIDITY_NOTE.sub("", self.text)

    def is_valid_at(self, as_of: date) -> bool:
        if self.valid_from and as_of < self.valid_from:
            return False
        return not (self.valid_to and as_of >= self.valid_to)


class EdgeType(StrEnum):
    SUA_DOI_BO_SUNG = "SUA_DOI_BO_SUNG"
    THAY_THE = "THAY_THE"
    BAI_BO = "BAI_BO"
    HUONG_DAN = "HUONG_DAN"
    DAN_CHIEU = "DAN_CHIEU"
    DINH_NGHIA = "DINH_NGHIA"


@dataclass(frozen=True)
class Edge:
    src: str                          # id nút nguồn (văn bản hoặc điều khoản)
    dst: str                          # id nút đích
    type: EdgeType
    evidence: str = ""                # câu gốc làm căn cứ trích cạnh
    confidence: float = 1.0
    # regex | llm | manifest | review; cạnh SUA_DOI_BO_SUNG chỉ sửa một phần điều khoản: replace_phrase (cụm từ) |
    # amend_lead (đoạn mở đầu) | amend_append (thêm vào cuối) | amend_title (tên Điều) | amend_fragment (một đoạn khác) |
    # amend_appendix (một phần phụ lục) | repeal_lines (bãi bỏ vài gạch đầu dòng) | repeal_content (bãi bỏ một phần nội dung);
    # cạnh BAI_BO: replace_appendix (cả phụ lục được thay bằng phụ lục của văn bản nguồn)
    method: str = "regex"


@dataclass
class ScoredChunk:
    chunk: Chunk
    score: float
    source: str = ""                  # bm25 | dense | rrf | rerank | graph | lookup
