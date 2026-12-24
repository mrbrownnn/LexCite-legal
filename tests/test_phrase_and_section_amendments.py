"""Bãi bỏ cụm từ, bãi bỏ Mục/Chương, sửa luật khác trong Điều hiệu lực, text_fixes của manifest (Luật 44/2019, 58/2024,
71/2025, 75/2025, 84/2025 sửa Luật Thương mại, Luật Đất đai, Luật BHXH)."""
from datetime import date

from core.corpus import Corpus
from core.graph.extract_edges import extract_edges
from core.ingest.cli import apply_text_fixes
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import DocType, Document, EdgeType

BASE = "41/2099/QH99"


def _edges(text: str, doc_id: str = "84/2099/QH99", title: str = "Luật Thanh tra"):
    doc = extract_metadata(text, doc_id=doc_id, title=title)
    resolve = lambda name, so: so if so == BASE else None
    return extract_edges(parse_text(text, doc_id), doc, resolve).edges


def test_phrase_removal_is_not_a_clause_repeal_and_covers_every_segment():
    text = ("Điều 61. Sửa đổi, bổ sung, bãi bỏ một số điều, khoản, cụm từ của các luật có liên quan\n"
            "1. Bãi bỏ một số điều, khoản, cụm từ của các luật sau đây:\n"
            "a) Bãi bỏ cụm từ “thanh tra chuyên ngành về đóng bảo hiểm;” tại khoản 1 Điều 16; cụm từ “thanh tra,” "
            "tại khoản 5 Điều 136; bãi bỏ Điều 192 của Luật Bảo hiểm xã hội số 41/2099/QH99;")
    es = _edges(text)
    phrase = {e.dst for e in es if e.type == EdgeType.SUA_DOI_BO_SUNG and e.method == "replace_phrase"}
    repeal = {e.dst for e in es if e.type == EdgeType.BAI_BO}
    assert {f"{BASE}:D16:K1", f"{BASE}:D136:K5"} <= phrase
    assert f"{BASE}:D192" in repeal
    assert not repeal & {f"{BASE}:D16:K1", f"{BASE}:D136:K5"}


def test_effect_article_clause_amending_another_law_is_extracted():
    text = ("Điều 102. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2099.\n"
            "2. Sửa đổi, bổ sung điểm a khoản 4 Điều 67 của Luật Đất đai số 41/2099/QH99 như sau:\n"
            "“a) Nội dung mới;”.")
    es = _edges(text, title="Luật Đầu tư công")
    assert ("84/2099/QH99:D102:K2", f"{BASE}:D67:K4:a") in {(e.src, e.dst) for e in es
                                                          if e.type == EdgeType.SUA_DOI_BO_SUNG}


def test_listed_phrase_replacement_targets():
    text = ("Điều 50. Sửa đổi luật khác\n5. Thay thế cụm từ “khu công nghệ thông tin tập trung” bằng cụm từ "
            "“khu công nghệ số tập trung” tại các luật sau đây:\n"
            "a) Khoản 22 Điều 79 và khoản 1 Điều 202 của Luật Đất đai số 41/2099/QH99;")
    es = [e for e in _edges(text) if e.method == "replace_phrase"]
    assert {e.dst for e in es} == {f"{BASE}:D79:K22", f"{BASE}:D202:K1"}
    assert all("bằng" in e.evidence for e in es)


def _doc(doc_id: str, title: str, eff: date, kind=DocType.LUAT) -> Document:
    return Document(doc_id=doc_id, title=title, doc_type=kind, issued_date=eff, effective_date=eff)


def test_section_repeal_closes_every_article_of_the_section():
    c = Corpus()
    c.add_document(_doc(BASE, "Luật Thương mại", date(2006, 1, 1)),
                   "Chương IV\nXÚC TIẾN THƯƠNG MẠI\nMục 1\nKHUYẾN MẠI\nĐiều 100. Cấm\nNội dung khuyến mại.\n"
                   "Mục 2\nQUẢNG CÁO THƯƠNG MẠI\nĐiều 102. Quảng cáo\nNội dung quảng cáo.\nĐiều 103. Quyền\nQuyền quảng cáo.\n"
                   "Chương V\nKHÁC\nĐiều 120. Khác\nNội dung khác.")
    c.add_document(_doc("75/2099/QH99", "Luật sửa đổi Luật Quảng cáo", date(2026, 1, 1)),
                   "Điều 2. Sửa đổi, bổ sung một số điều của Luật Thương mại số 41/2099/QH99\n"
                   "1. Bãi bỏ Mục 2 Chương IV của Luật Thương mại.")
    c.build_graph()
    after = date(2026, 6, 1)
    assert not c.chunks_for_provision(f"{BASE}:D102", after)
    assert not c.chunks_for_provision(f"{BASE}:D103", after)
    assert c.chunks_for_provision(f"{BASE}:D100", after)
    assert c.chunks_for_provision(f"{BASE}:D120", after)
    assert c.chunks_for_provision(f"{BASE}:D102", date(2025, 6, 1))


def test_name_never_resolves_to_a_later_document():
    c = Corpus()
    c.add_document(_doc("58/2099/QH99", "Luật Đầu tư công", date(2099, 1, 1)), "Điều 1. Phạm vi\nNội dung.")
    assert c.resolve_doc("Luật Đầu tư công", None, before=date(2097, 1, 11)) is None
    assert c.resolve_doc("Luật Đầu tư công", None, before=date(2098, 6, 1)) == "58/2099/QH99"  # cùng kỳ, lệch < 1 năm
    assert c.resolve_doc("Luật Đầu tư công", None, before=date(2099, 6, 1)) == "58/2099/QH99"


def test_text_fixes_replace_exactly_one_line():
    text = "Điều 11. A\nnội dung\n27. Thủ tục bảo đảm\nnội dung\n"
    fixed = apply_text_fixes(text, [{"line": "27. Thủ tục bảo đảm", "replace": "Điều 27. Thủ tục bảo đảm"},
                                    {"line": "không có", "replace": "x"}], "X")
    assert "Điều 27. Thủ tục bảo đảm" in fixed.splitlines()
    assert "x" not in fixed.splitlines()
