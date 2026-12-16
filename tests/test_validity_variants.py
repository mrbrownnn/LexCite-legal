"""Hiệu lực theo thời gian, tra cứu đích danh và hiệu năng chỉ mục điều khoản."""
import time
from datetime import date

import pytest

from core.corpus import Corpus
from core.graph.validity import amended_content
from core.models import DocType, Document
from core.retrieval.lookup import find_direct_refs
from tests.test_edges_variants import GOC, NDC, NDM, NDS, SD1, SD2, build_variant_corpus

D_GOC, D_SD1, D_BB, D_SD2, D_NDM = (date(2100, 6, 1), date(2101, 6, 1), date(2102, 6, 1), date(2103, 6, 1),
                                     date(2104, 6, 1))


@pytest.fixture(scope="module")
def vc() -> Corpus:
    return build_variant_corpus()


def texts(c: Corpus, pid: str, as_of: date) -> list[str]:
    return [x.text for x in c.chunks_for_provision(pid, as_of)]


def test_amended_content_quote_variants():
    assert amended_content("Sửa đổi khoản 1 như sau:\n“1. Mới.”") == "1. Mới."
    assert amended_content('Sửa đổi khoản 1 như sau:\n"1. Mới.\n2. Hai.\n".') == "1. Mới.\n2. Hai."
    assert amended_content("Sửa đổi Điều 5 như sau:\n“Điều 5. A\n1. Một.\n”.") == "Điều 5. A\n1. Một."


def test_successive_amendments_same_khoan(vc):
    pid = f"{GOC}:D3:K1"
    assert texts(vc, pid, D_GOC) == ["1. Mức phí là 100.000 đồng mỗi lần."]
    assert texts(vc, pid, D_SD1) == ["1. Mức phí là 150.000 đồng mỗi lần."]
    assert texts(vc, pid, D_SD2) == ["1. Mức phí là 200.000 đồng mỗi lần."]
    v1 = vc.chunks[f"{pid}@{SD1}"]
    assert (v1.valid_from, v1.valid_to) == (date(2101, 1, 1), date(2103, 1, 1))
    assert vc.chunks[f"{pid}@{SD2}"].source_doc_id == SD2
    assert vc.chunks[pid].amended_by == [SD1]


def test_diem_amendment_inside_khoan_chunk(vc):
    (k2,) = vc.chunks_for_provision(f"{GOC}:D3:K2", D_SD1)
    assert "a) Người từ đủ 70 tuổi trở lên;" in k2.text and "b) Người khuyết tật nặng." in k2.text
    assert "Người cao tuổi" not in k2.text and k2.text.startswith("2. Mức phí được giảm 50%")
    (old,) = vc.chunks_for_provision(f"{GOC}:D3:K2", D_GOC)
    assert "a) Người cao tuổi;" in old.text


def test_multi_khoan_amendment_segments(vc):
    assert texts(vc, f"{GOC}:D5:K2", D_SD1) == ["2. Quản lý phí theo quy định mới hai."]
    assert texts(vc, f"{GOC}:D5:K3", D_SD1) == ["3. Quản lý phí theo quy định cũ ba."]  # khoản 3 không bị sửa


def test_amendment_then_later_unrelated_repeal(vc):
    pid = f"{GOC}:D5:K4"
    assert texts(vc, pid, D_SD1) == ["4. Quản lý phí theo quy định mới bốn."]
    assert texts(vc, pid, D_BB) == []                      # bãi bỏ 2102 đóng cả phiên bản đã sửa đổi
    assert vc.chunks[f"{pid}@{SD1}"].valid_to == date(2102, 1, 1)
    assert texts(vc, f"{GOC}:D5:K3", D_BB) and not texts(vc, f"{GOC}:D5:K3", D_SD2)
    assert texts(vc, f"{GOC}:D7", D_BB) and not texts(vc, f"{GOC}:D7", D_SD2)
    assert texts(vc, f"{GOC}:D5:K1", D_SD2) == ["1. Quản lý phí theo quy định mới một."]


def test_inserted_khoan_and_article(vc):
    assert not vc.chunks_for_provision(f"{GOC}:D10:K3a", D_GOC)
    (k3a,) = vc.chunks_for_provision(f"{GOC}:D10:K3a", D_SD1)
    assert k3a.dieu_id == f"{GOC}:D10" and "ứng dụng di động" in k3a.text
    art = vc.article_text(vc.chunks[f"{GOC}:D10:K1"], D_SD1)
    assert art.index("3. Đăng ký trực tuyến") < art.index("3a. Đăng ký qua ứng dụng") < art.index("4. Kết quả")

    new = vc.chunks_for_provision(f"{GOC}:D10a", D_SD1)
    assert sorted(c.provision_id for c in new) == [f"{GOC}:D10a:K1", f"{GOC}:D10a:K2"]
    assert not vc.chunks_for_provision(f"{GOC}:D10a", D_GOC)
    art = vc.article_text(new[0], D_SD1)
    assert art.startswith("Điều 10a. Đăng ký lại") and "2. Thời hạn đăng ký lại là 05 ngày." in art


def test_replace_phrase(vc):
    assert texts(vc, f"{GOC}:D8:K2", D_GOC) == ["2. Hồ sơ nộp tại Ủy ban nhân dân cấp xã nơi cư trú."]
    assert texts(vc, f"{GOC}:D8:K2", D_SD1) == ["2. Hồ sơ nộp tại Ủy ban nhân dân cấp huyện nơi cư trú."]
    assert "được sửa đổi, bổ sung bởi" in vc.chunks_for_provision(f"{GOC}:D8:K2", D_SD1)[0].citation


def test_whole_article_replacement(vc):
    after = vc.chunks_for_provision(f"{GOC}:D12", D_SD1)
    assert sorted(c.provision_id for c in after) == [f"{GOC}:D12:K1", f"{GOC}:D12:K2"]  # khoản 3 cũ biến mất
    assert all(c.source_doc_id == SD1 and c.dieu_id == f"{GOC}:D12" for c in after)
    assert "Dẫn chiếu sau sửa đổi" in after[0].breadcrumb and after[0].breadcrumb.startswith("Luật Thử nghiệm")
    before = vc.chunks_for_provision(f"{GOC}:D12", D_GOC)
    assert {c.provision_id for c in before} == {f"{GOC}:D12:K1", f"{GOC}:D12:K2", f"{GOC}:D12:K3"}
    art = vc.article_text(after[0], D_SD1)
    assert art.startswith("Điều 12. Dẫn chiếu sau sửa đổi") and "Người nộp phí gồm" not in art
    assert "Điều 12. Dẫn chiếu\n" in vc.article_text(before[0], D_GOC) + "\n"


def test_replaced_document_closes_amended_versions(vc):
    pid = f"{NDC}:D2:K1"
    assert texts(vc, pid, D_GOC) == ["1. Hồ sơ gồm tờ khai."]
    assert texts(vc, pid, D_SD2) == ["1. Hồ sơ gồm tờ khai và bản sao giấy tờ tùy thân."]
    assert vc.chunks[f"{pid}@{NDS}"].valid_from == date(2101, 4, 1)
    assert vc.docs[NDM].effective_date == date(2104, 1, 1)
    assert vc.chunks_for_provision(NDC, D_SD2)
    assert vc.chunks_for_provision(NDC, D_NDM) == []
    assert vc.docs[NDC].expiry_date == date(2104, 1, 1)


def test_article_text_as_of(vc):
    k1 = vc.chunks[f"{GOC}:D3:K1"]
    assert "100.000" in vc.article_text(k1, D_GOC) and "150.000" not in vc.article_text(k1, D_GOC)
    a = vc.article_text(k1, D_SD1)
    assert "150.000" in a and "100.000" not in a and "Người từ đủ 70 tuổi" in a
    a = vc.article_text(k1, D_SD2)
    assert "200.000" in a and "150.000" not in a and a.startswith("Điều 3. Mức phí")
    a5 = vc.article_text(vc.chunks[f"{GOC}:D5:K1"], D_SD2)
    assert "mới một" in a5 and "cũ ba" not in a5 and "bốn" not in a5


def test_version_chain_independent_of_load_order():
    import tests.test_edges_variants as ev

    orig = ev.FILES
    try:
        ev.FILES = list(reversed(orig))
        c = build_variant_corpus()
    finally:
        ev.FILES = orig
    for pid, when, expect in [(f"{GOC}:D3:K1", D_SD1, "150.000"), (f"{GOC}:D3:K1", D_SD2, "200.000")]:
        assert expect in texts(c, pid, when)[0]
    assert texts(c, f"{GOC}:D5:K4", D_BB) == []


# ---------- tra cứu đích danh ----------
def test_lookup_variants(vc, corpus):
    def pids(q, c=vc):
        return [r.provision_id for r in find_direct_refs(q, c)]

    assert pids("Điều 10a Luật Thử nghiệm hiệu lực quy định gì?") == [f"{GOC}:D10a"]
    assert pids("khoản 3a Điều 10 LTNHL") == [f"{GOC}:D10:K3a"]
    assert pids("ĐIỂM A KHOẢN 2 ĐIỀU 3 LUẬT THỬ NGHIỆM HIỆU LỰC") == [f"{GOC}:D3:K2:a"]
    assert pids("điểm đ khoản 1 Điều 35 Bộ luật Lao động", corpus) == ["45/2019/QH14:D35:K1:đ"]
    assert pids("Điều 2 Nghị định 26") == [f"{NDM}:D2"]
    assert pids("điều 2 nghị định số 25") == [f"{NDC}:D2"]
    assert pids("Điều 2 Nghị định 99") == []  # không có văn bản số 99


def test_lookup_short_number_must_be_unique():
    c = Corpus()
    for so in ("145/2020/NĐ-CP", "145/2021/NĐ-CP"):
        c.docs[so] = Document(so, f"Nghị định {so}", DocType.NGHI_DINH)
    assert c.resolve_doc("Nghị định 145", None) is None
    assert c.resolve_doc("Nghị định 145/2021", None) == "145/2021/NĐ-CP"


# ---------- hiệu năng ----------
def _synthetic_doc(i: int, n_dieu: int, n_khoan: int) -> tuple[Document, str]:
    lines = [f"Luật số: {i}/2099/QH99", "LUẬT", f"MẪU {i}", "Chương I", "CHUNG"]
    for d in range(1, n_dieu + 1):
        lines.append(f"Điều {d}. Điều mẫu {d}")
        lines += [f"{k}. Nội dung khoản {k} của Điều {d} văn bản {i} theo quy định tại khoản 1 Điều này."
                  for k in range(1, n_khoan + 1)]
    lines.append(f"Điều {n_dieu + 1}. Hiệu lực")
    lines.append("Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2100.")
    doc = Document(f"{i}/2099/QH99", f"Luật Mẫu {i}", DocType.LUAT, effective_date=date(2100, 1, 1))
    return doc, "\n".join(lines)


@pytest.mark.slow
def test_scale_50k_chunks():
    c = Corpus()
    for i in range(1, 51):
        c.add_document(*_synthetic_doc(i, 200, 5))
    amend = ["Luật số: 999/2099/QH99", "LUẬT", "SỬA ĐỔI", "Điều 1. Sửa đổi Luật số 7/2099/QH99"]
    amend += [f"{k}. Sửa đổi, bổ sung khoản 2 Điều {k} như sau:\n“2. Nội dung mới {k}.”" for k in range(1, 101)]
    amend += ["Điều 2. Hiệu lực", "Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2101."]
    c.add_document(Document("999/2099/QH99", "Luật sửa đổi", DocType.LUAT, effective_date=date(2101, 1, 1)),
                   "\n".join(amend))
    assert len(c.chunks) >= 50_000
    t0 = time.perf_counter()
    c.build_graph()
    t_graph = time.perf_counter() - t0
    t0 = time.perf_counter()
    for q in range(1000):
        doc, dieu = q % 50 + 1, q % 200 + 1
        got = c.chunks_for_provision(f"{doc}/2099/QH99:D{dieu}", date(2102, 1, 1))
        assert len(got) == 5
    t_lookup = time.perf_counter() - t0
    assert texts(c, "7/2099/QH99:D3:K2", date(2102, 1, 1)) == ["2. Nội dung mới 3."]
    assert t_lookup < 1.0, t_lookup
    assert t_graph < 60, t_graph
