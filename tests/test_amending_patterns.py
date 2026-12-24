"""Mẫu câu sửa đổi / bãi bỏ gặp khi nạp Luật Đầu tư, Luật Thương mại và các nghị định đất đai, nhà ở 2026."""
from datetime import date

from core.corpus import Corpus
from core.graph.extract_edges import extract_edges, scan_refs
from core.graph.manifest_edges import reconcile
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import DocType, Document, Edge, EdgeType

TARGET = "95/2099/NĐ-CP"
OTHER = "71/2099/NĐ-CP"


def _edges(text: str, title: str, doc_id: str = "54/2099/NĐ-CP"):
    doc = extract_metadata(text, doc_id=doc_id, title=title)
    known = {TARGET, OTHER}
    resolve = lambda name, so_hieu: so_hieu if so_hieu in known else None
    return extract_edges(parse_text(text, doc_id), doc, resolve).edges


def _pairs(edges, kind: EdgeType) -> set[tuple[str, str]]:
    return {(e.src, e.dst) for e in edges if e.type == kind}


def test_multiline_uppercase_chapter_title_is_joined():
    text = ("Chương II\nSỬA ĐỔI, BỔ SUNG MỘT SỐ ĐIỀU CỦA NGHỊ ĐỊNH SỐ\n95/2099/NĐ-CP QUY ĐỊNH CHI TIẾT LUẬT NHÀ Ở\n"
            "Điều 13. Bổ sung Điều 2a\nNội dung.")
    ids = parse_text(text, "X").by_id()
    assert ids["X:CII"].title.endswith("NGHỊ ĐỊNH SỐ 95/2099/NĐ-CP QUY ĐỊNH CHI TIẾT LUẬT NHÀ Ở")
    assert "X:D13" in ids


def test_lowercase_cac_dieu_list():
    assert {r[0] for r in scan_refs("các điều 31, 33 và 242")} == {"31", "33", "242"}


def test_chapter_names_target_and_insertion_without_vao():
    text = ("Chương II\nSỬA ĐỔI, BỔ SUNG MỘT SỐ ĐIỀU CỦA NGHỊ ĐỊNH SỐ\n95/2099/NĐ-CP\n"
            "Điều 13. Bổ sung Điều 2a\nBổ sung Điều 2a sau Điều 2 như sau:\n“Điều 2a. Nguyên tắc\nNội dung.”\n"
            "Điều 33. Sửa đổi, bổ sung Điều 30\nSửa đổi, bổ sung khoản 2 như sau:\n“2. Nội dung mới.”")
    sd = _pairs(_edges(text, "Nghị định sửa đổi các nghị định về nhà ở"), EdgeType.SUA_DOI_BO_SUNG)
    assert ("54/2099/NĐ-CP:D13", f"{TARGET}:D2a") in sd
    assert ("54/2099/NĐ-CP:D13", f"{TARGET}:D2") not in sd  # Điều 2 chỉ là mốc chèn
    assert ("54/2099/NĐ-CP:D33", f"{TARGET}:D30:K2") in sd   # khoản lấy Điều từ tiêu đề Điều


def test_listed_provisions_ceasing_to_have_effect_are_repeals():
    text = ("Điều 16. Hiệu lực thi hành\n1. Nghị định này có hiệu lực từ ngày 31 tháng 01 năm 2099.\n"
            "2. Các quy định sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực thi hành:\n"
            "a) Điều 11; khoản 1 Điều 12 của Nghị định số 71/2099/NĐ-CP;\n"
            "b) Khoản 3 Điều 18 của Nghị định số 95/2099/NĐ-CP (đã được sửa đổi tại Nghị định số 1/2099/NĐ-CP).")
    bb = _pairs(_edges(text, "Nghị định quy định chi tiết Nghị quyết số 9/2099/QH99"), EdgeType.BAI_BO)
    src = "54/2099/NĐ-CP:D16:K2"
    assert {(f"{src}:a", f"{OTHER}:D11"), (f"{src}:a", f"{OTHER}:D12:K1"), (f"{src}:b", f"{TARGET}:D18:K3")} <= bb
    assert not any(dst.startswith("1/2099") for _, dst in bb)


def test_guide_decree_title_is_not_an_amendment_target():
    # Tên NĐ hướng dẫn nêu văn bản được hướng dẫn: "Sửa đổi khoản 3 Điều 5" không được gán cho văn bản đó.
    text = "Điều 14. Phân cấp\n1. Sửa đổi khoản 3 Điều 5 như sau:\n“3. Nội dung.”"
    sd = _pairs(_edges(text, "Nghị định quy định chi tiết Nghị định số 95/2099/NĐ-CP"), EdgeType.SUA_DOI_BO_SUNG)
    assert ("54/2099/NĐ-CP:D14:K1", f"{TARGET}:D5:K3") not in sd


def test_resolve_doc_same_name_all_newer_is_none():
    c = Corpus()
    for doc_id, issued in (("27/2023/QH15", date(2023, 11, 27)), ("56/2026/QH16", date(2026, 6, 1))):
        c.docs[doc_id] = Document(doc_id=doc_id, title="Luật Nhà ở", doc_type=DocType.LUAT, issued_date=issued)
    assert c.resolve_doc("Luật Nhà ở", None, before=date(2022, 1, 11)) is None
    assert c.resolve_doc("Luật Nhà ở", None, before=date(2024, 1, 1)) == "27/2023/QH15"
    assert c.resolve_doc("Luật Nhà ở", None) == "56/2026/QH16"


def test_reconcile_decree_cannot_amend_resolution_of_national_assembly():
    docs = {
        "49/2099/NĐ-CP": Document(doc_id="49/2099/NĐ-CP", title="NĐ", doc_type=DocType.NGHI_DINH),
        "254/2099/QH99": Document(doc_id="254/2099/QH99", title="NQ", doc_type=DocType.NGHI_QUYET),
        TARGET: Document(doc_id=TARGET, title="NĐ cũ", doc_type=DocType.NGHI_DINH),
    }
    up = Edge("49/2099/NĐ-CP:D12", "254/2099/QH99:D3:K6", EdgeType.BAI_BO)
    same = Edge("49/2099/NĐ-CP:D13", f"{TARGET}:D4", EdgeType.SUA_DOI_BO_SUNG)
    keep, unc = reconcile(docs, [up, same], [], today=date(2099, 6, 1))
    assert keep == [same] and [(e.src, e.dst) for e in unc] == [(up.src, up.dst)]
