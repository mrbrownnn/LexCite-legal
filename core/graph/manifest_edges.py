"""Cạnh cấp văn bản khai báo trong manifest (metadata chính thức từ vbpl.vn / Công báo).

Trường quan hệ trong một dòng manifest (lưu ở Document.extra):
    replaced_by: [X]  -> X THAY_THE văn bản này
    replaces:    [Y]  -> văn bản này THAY_THE Y
    guides:      [Y]  -> văn bản này HUONG_DAN Y
Chỉ tạo cạnh khi cả hai văn bản có trong corpus và bộ trích regex chưa tìm thấy cạnh cùng loại
giữa hai văn bản đó (ở bất kỳ cấp nào). Cạnh có method="manifest", confidence=1.0.
Cạnh doc-level tương ứng đang nằm trong `uncertain` (chờ LLM xác nhận) được coi là đã xác nhận và bỏ khỏi đó.

`amends`/`amended_by`/`partially_repealed_by` KHÔNG thành cạnh: sửa đổi/bãi bỏ một phần chỉ áp dụng được
ở cấp điều khoản (cạnh doc-level sẽ bị apply_validity hiểu là sửa/bãi bỏ cả văn bản). Các trường này
vẫn được giữ trong Document.extra để hiển thị và kiểm tra chéo.

`reconcile`: cạnh regex thay thế / bãi bỏ CẢ văn bản mâu thuẫn với metadata chính thức của văn bản đích
(manifest khai báo replaced_by khác, hoặc trạng thái chính thức vẫn còn hiệu lực (một phần) và không có ngày
hết hiệu lực dù văn bản nguồn đã có hiệu lực) bị chuyển sang `uncertain` thay vì đóng toàn bộ chunk.
Cạnh HUONG_DAN chưa chắc chắn trái với danh sách `guides` chính thức của văn bản nguồn bị bỏ.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from datetime import date

from core.models import DocType, Document, Edge, EdgeType, ValidityStatus

# trường manifest -> (loại cạnh, văn bản này là nguồn?)
RELATION_FIELDS: dict[str, tuple[EdgeType, bool]] = {
    "replaced_by": (EdgeType.THAY_THE, False),
    "replaces": (EdgeType.THAY_THE, True),
    "guides": (EdgeType.HUONG_DAN, True),
}


def _doc_of(node_id: str) -> str:
    return node_id.split(":")[0]


def manifest_edges(docs: dict[str, Document], existing: Iterable[Edge]) -> list[Edge]:
    have = {(_doc_of(e.src), _doc_of(e.dst), e.type) for e in existing}
    out: list[Edge] = []
    for doc in docs.values():
        for fname, (etype, this_is_src) in RELATION_FIELDS.items():
            for other in doc.extra.get(fname) or []:
                if other not in docs or other == doc.doc_id:
                    continue
                src, dst = (doc.doc_id, other) if this_is_src else (other, doc.doc_id)
                if (src, dst, etype) in have:
                    continue
                have.add((src, dst, etype))
                out.append(Edge(src, dst, etype, evidence=f"manifest {doc.doc_id}: {fname} {other}",
                                confidence=1.0, method="manifest"))
    return out


def confirmed_by_manifest(uncertain: list[Edge], edges: list[Edge]) -> list[Edge]:
    """Bỏ khỏi `uncertain` các cạnh doc-level đã có cạnh manifest cùng (nguồn, đích, loại)."""
    confirmed = {(e.src, e.dst, e.type) for e in edges if e.method == "manifest"}
    return [e for e in uncertain if (e.src, e.dst, e.type) not in confirmed]


def _contradicts(e: Edge, docs: dict[str, Document], today: date) -> bool:
    dst = docs.get(e.dst)
    src_id = _doc_of(e.src)
    if dst is None or e.method == "manifest" or src_id == dst.doc_id:
        return False
    src = docs.get(src_id)
    if src is not None and dst.doc_id in (src.extra.get("replaces") or []):
        return False
    if "replaced_by" in dst.extra:
        return src_id not in (dst.extra.get("replaced_by") or [])
    if dst.is_official("status") and dst.status != ValidityStatus.HET_HIEU_LUC and not dst.expiry_date:
        src_eff = src.effective_date if src is not None else None
        return src_eff is not None and src_eff <= today
    return False


# Văn bản dưới luật do Chính phủ / bộ ban hành (Nghị định, Quyết định, Thông tư) không sửa đổi hay bãi bỏ văn bản
# có thứ bậc cao hơn (Luật, Nghị quyết của Quốc hội). Cạnh như vậy là trích nhầm đích (câu "Bổ sung giá đất ... quy
# định tại khoản 6 Điều 3 của Nghị quyết số 254/2025/QH15" trong NĐ 49/2026).
_SUBORDINATE = {DocType.NGHI_DINH, DocType.QUYET_DINH, DocType.THONG_TU}


def _below_target(e: Edge, docs: dict[str, Document]) -> bool:
    if e.type not in (EdgeType.SUA_DOI_BO_SUNG, EdgeType.BAI_BO, EdgeType.THAY_THE) or e.method == "manifest":
        return False
    src, dst = docs.get(_doc_of(e.src)), docs.get(_doc_of(e.dst))
    return src is not None and dst is not None and src.doc_type in _SUBORDINATE and dst.rank < src.rank


def reconcile(docs: dict[str, Document], edges: list[Edge], uncertain: list[Edge],
              today: date | None = None) -> tuple[list[Edge], list[Edge]]:
    today = today or date.today()
    keep: list[Edge] = []
    unc = list(uncertain)
    for e in edges:
        whole_doc = e.type == EdgeType.THAY_THE or (e.type == EdgeType.BAI_BO and e.dst in docs)
        if _below_target(e, docs):
            unc.append(replace(e, confidence=min(e.confidence, 0.3),
                               evidence=f"{e.evidence} [văn bản cấp thấp hơn không sửa đổi / bãi bỏ {_doc_of(e.dst)}]"))
        elif whole_doc and _contradicts(e, docs, today):
            unc.append(replace(e, confidence=min(e.confidence, 0.3),
                               evidence=f"{e.evidence} [mâu thuẫn metadata chính thức của {e.dst}]"))
        else:
            keep.append(e)
    out_unc = []
    for e in unc:
        src = docs.get(e.src)
        if (e.type == EdgeType.HUONG_DAN and src is not None and "guides" in src.extra
                and _doc_of(e.dst) not in (src.extra.get("guides") or [])):
            continue
        out_unc.append(e)
    return keep, out_unc
