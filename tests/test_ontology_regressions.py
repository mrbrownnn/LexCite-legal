"""Lỗi trích xuất / hiệu lực tìm ra khi rà knowledge graph trên corpus thật. Câu luật rút gọn, số hiệu giả (2099)."""
from datetime import date

import pytest

from core.corpus import Corpus
from core.graph.extract_edges import extract_edges
from core.graph.validity import apply_phrase, part_effects
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import DocType, Document, EdgeType
from core.store.neo4j_graph import parts_in

BASE, LAW = "100/2098/NĐ-CP", "41/2098/QH99"
KNOWN = {BASE, LAW, "50/2098/TT-BTC"}


def _edges(text: str, doc_id: str = "84/2099/NĐ-CP", title: str = "Nghị định thử nghiệm"):
    doc = extract_metadata(text, doc_id=doc_id, title=title)
    return extract_edges(parse_text(text, doc_id), doc, lambda name, so: so if so in KNOWN else None).edges


def _dst(edges, *kinds: EdgeType) -> set[str]:
    return {e.dst for e in edges if e.type in kinds}


def _doc(doc_id: str, title: str, eff: date, kind=DocType.LUAT, issued: date | None = None) -> Document:
    return Document(doc_id=doc_id, title=title, doc_type=kind, issued_date=issued or eff, effective_date=eff)


def _text(c: Corpus, pid: str, day: date) -> str:
    return "\n".join(x.text for x in c.chunks_for_provision(pid, day))


# ---------------------------------------------------------------------- cấu trúc văn bản
def test_clause_after_one_lost_number_is_kept():
    ids = {n.node_id for n in parse_text("Điều 1. A\n1. Một.\n2. Hai.\n4. Bốn.\n5. Năm.", "X").iter_nodes()}
    assert {"X:D1:K1", "X:D1:K2", "X:D1:K4", "X:D1:K5"} <= ids


def test_clause_number_with_d_stroke_suffix():
    ids = {n.node_id for n in parse_text("Điều 1. A\n1. Một.\n1đ. Một đ.\n2. Hai.", "X").iter_nodes()}
    assert "X:D1:K1đ" in ids


# ---------------------------------------------------------------------- văn bản hết hiệu lực / bị thay thế
def test_effective_when_another_document_expires_is_not_a_repeal():
    es = _edges(f"Điều 252. Hiệu lực thi hành\n4. Khoản 9 Điều 60 của Luật này có hiệu lực thi hành từ ngày Nghị quyết số "
                f"{LAW} hết hiệu lực.", doc_id="31/2099/QH99", title="Luật Đất đai")
    assert not _dst(es, EdgeType.BAI_BO, EdgeType.THAY_THE)


def test_repealed_decree_is_the_target_not_the_article_in_its_title():
    es = _edges("Điều 114. Hiệu lực thi hành\n2. Các Nghị định sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực:\n"
                f"d) Nghị định số {BASE} ngày 07 tháng 11 năm 2098 của Chính phủ quy định chi tiết khoản 3 Điều 63 của "
                "Bộ luật Lao động về dân chủ ở cơ sở;")
    assert _dst(es, EdgeType.BAI_BO, EdgeType.THAY_THE) == {BASE}


def test_replacing_forms_attached_to_a_circular_does_not_replace_it():
    es = _edges("Điều 90. Hiệu lực\n2. Thông tư này thay thế mẫu số 01/TKN-CNKD kèm theo Thông tư số 50/2098/TT-BTC.",
                doc_id="89/2099/TT-BTC", title="Thông tư thử nghiệm")
    assert not _dst(es, EdgeType.BAI_BO, EdgeType.THAY_THE)


def test_expired_list_separates_whole_document_and_single_clause():
    es = _edges("Điều 44. Hiệu lực thi hành\n2. Nghị định số 58/2097/NĐ-CP quy định mức đóng và khoản 2 Điều 43 Nghị định số "
                f"{BASE} hết hiệu lực kể từ ngày Nghị định này có hiệu lực thi hành.")
    assert _dst(es, EdgeType.THAY_THE) == {"58/2097/NĐ-CP"}
    assert _dst(es, EdgeType.BAI_BO) == {f"{BASE}:D43:K2"}


def test_documents_named_in_a_title_are_not_replaced():
    es = _edges("Điều 25. Hiệu lực thi hành\n2. Thông tư số 50/2098/TT-BTC hướng dẫn thực hiện một số điều của Nghị định số "
                f"{BASE} hết hiệu lực thi hành.", doc_id="91/2099/TT-BTC", title="Thông tư thử nghiệm")
    assert _dst(es, EdgeType.THAY_THE, EdgeType.BAI_BO) == {"50/2098/TT-BTC"}


# ---------------------------------------------------------------------- sửa cụm từ
def test_dash_list_of_phrase_replacements():
    es = _edges(f"Điều 7. Sửa đổi, bổ sung một số điều của Nghị định số {BASE}\n1. Thay thế các cụm từ như sau:\n"
                "- Cụm từ “cấp huyện” bằng cụm từ “cấp xã” tại khoản 2 Điều 11, khoản 6 Điều 13.\n"
                "- Cụm từ “Sở A” bằng cụm từ “Sở B” tại Điều 20.")
    got = {(e.dst, "cấp xã" in e.evidence) for e in es if e.method == "replace_phrase"}
    assert got == {(f"{BASE}:D11:K2", True), (f"{BASE}:D13:K6", True), (f"{BASE}:D20", False)}


def test_article_title_gives_the_target_of_a_bare_repeal():
    es = _edges("Điều 5. Sửa đổi, bổ sung Điều 15\nBãi bỏ khoản 2.",
                title=f"Nghị định sửa đổi, bổ sung một số điều của Nghị định số {BASE}")
    assert f"{BASE}:D15:K2" in _dst(es, EdgeType.BAI_BO)


def test_phrase_matches_whole_words_only():
    ev = "Thay thế cụm từ “xã” bằng cụm từ “phường” tại khoản 1"
    assert apply_phrase("Ủy ban nhân dân xã nơi cư trú", ev) == "Ủy ban nhân dân phường nơi cư trú"
    assert "xãm" in (apply_phrase("xãm phạm", ev) or "xãm phạm")


# ---------------------------------------------------------------------- hiệu lực
def test_part_effect_names_only_the_listed_provisions():
    got = part_effects("X", "Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2099, trừ quy định tại khoản 2 Điều này.\n"
                                "Điều 5 và khoản 1 Điều 6 của Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2100.")
    assert {(e.node_id, e.when) for e in got} == {("X:D5", date(2100, 1, 1)), ("X:D6:K1", date(2100, 1, 1))}


def test_late_effective_clause_changes_the_target_later():
    c = Corpus()
    c.add_document(_doc(LAW, "Luật Mẫu", date(2020, 1, 1)), "Điều 1. Phí\n1. Mức cũ.\n2. Mức hai cũ.")
    c.add_document(_doc("84/2025/QH99", "Luật sửa đổi", date(2026, 1, 1)),
                   f"Điều 1. Sửa đổi, bổ sung một số điều của Luật Mẫu số {LAW}\n"
                   "1. Sửa đổi, bổ sung khoản 1 Điều 1 như sau:\n“1. Mức mới.”\n"
                   "2. Sửa đổi, bổ sung khoản 2 Điều 1 như sau:\n“2. Mức hai mới.”\n"
                   "Điều 2. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2026.\n"
                   "2. Khoản 2 Điều 1 của Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2026.")
    c.build_graph()
    mid, late = date(2026, 3, 1), date(2026, 8, 1)
    assert "Mức mới" in _text(c, f"{LAW}:D1:K1", mid)
    assert "Mức hai cũ" in _text(c, f"{LAW}:D1:K2", mid)
    assert "Mức hai mới" in _text(c, f"{LAW}:D1:K2", late)


def test_resolve_doc_respects_the_year_in_the_name():
    c = Corpus()
    c.add_document(_doc("67/2014/QH13", "Luật Đầu tư", date(2015, 7, 1), issued=date(2014, 11, 26)), "Điều 1. A\nNội dung.")
    c.add_document(_doc("61/2020/QH14", "Luật Đầu tư", date(2021, 1, 1), issued=date(2020, 6, 17)), "Điều 1. A\nNội dung.")
    assert c.resolve_doc("Luật Đầu tư năm 2014", None) == "67/2014/QH13"


# ---------------------------------------------------------------------- phần nhỏ hơn đơn vị lưu
@pytest.mark.parametrize(("pid", "part", "found"), [
    ("X:D1:K1", "X:D1:K1:a", True), ("X:D1:K1", "X:D1:K1:c", False)])
def test_parts_in_lists_only_parts_present_in_the_text(pid, part, found):
    assert (part in parts_in("1. Gồm:\na) Một;\nb) Hai.", pid)) is found
