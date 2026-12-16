"""Trích cạnh: các mẫu câu sửa đổi / bãi bỏ / thay thế / hướng dẫn / dẫn chiếu / định nghĩa thật."""
from pathlib import Path

import pytest

from core.corpus import Corpus
from core.graph.extract_edges import extract_edges, scan_refs
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import EdgeType

VAR = Path(__file__).parent / "fixtures" / "variants"
GOC, SD1, SD2, BB, NDC, NDS, NDM, VL = (
    "21/2099/QH99", "22/2099/QH99", "23/2099/QH99", "24/2099/QH99",
    "25/2099/NĐ-CP", "28/2099/NĐ-CP", "26/2099/NĐ-CP", "38/2099/QH99",
)
FILES = [  # thứ tự nạp cố ý xáo trộn: kết quả hiệu lực không được phụ thuộc thứ tự nạp
    ("luat_bai_bo.txt", "Luật bãi bỏ một khoản của Luật Thử nghiệm hiệu lực", []),
    ("luat_sua_doi_2.txt", "Luật sửa đổi Luật Thử nghiệm hiệu lực lần hai", []),
    ("nghi_dinh_moi.txt", "Nghị định quy định chi tiết Luật Thử nghiệm hiệu lực", ["Nghị định 26"]),
    ("luat_goc.txt", "Luật Thử nghiệm hiệu lực", ["LTNHL"]),
    ("luat_sua_doi_1.txt", "Luật sửa đổi, bổ sung một số điều của Luật Thử nghiệm hiệu lực", []),
    ("nghi_dinh_cu.txt", "Nghị định hướng dẫn Luật Thử nghiệm hiệu lực", []),
    ("nghi_dinh_sua_doi.txt", "Nghị định sửa đổi Nghị định số 25/2099/NĐ-CP", []),
    ("luat_viec_lam.txt", "Luật Việc làm", []),
]


def build_variant_corpus() -> Corpus:
    c = Corpus()
    for name, title, aliases in FILES:
        text = (VAR / name).read_text(encoding="utf-8")
        c.add_document(extract_metadata(text, title=title, aliases=aliases, legal_field="thu_nghiem"), text)
    c.build_graph()
    return c


@pytest.fixture(scope="module")
def vc() -> Corpus:
    return build_variant_corpus()


def edges(c, t, method=None):
    return {(e.src, e.dst) for e in c.edges if e.type == t and (method is None or e.method == method)}


def test_scan_refs_lists():
    assert scan_refs("điểm a và điểm b khoản 2 Điều 3") == [("3", "2", "a"), ("3", "2", "b")]
    assert scan_refs("khoản 1, khoản 2 và khoản 4 Điều 5") == [("5", "1", None), ("5", "2", None), ("5", "4", None)]
    assert scan_refs("khoản 1, 2 và 4 Điều 5") == [("5", "1", None), ("5", "2", None), ("5", "4", None)]
    assert scan_refs("khoản 3 Điều 5 và Điều 7") == [("5", "3", None), ("7", None, None)]
    assert scan_refs("các Điều 3, 4 và 5") == [("3", None, None), ("4", None, None), ("5", None, None)]
    assert scan_refs("điểm đ khoản 1 Điều 10a") == [("10a", "1", "đ")]


def test_sua_doi_variants(vc):
    s = edges(vc, EdgeType.SUA_DOI_BO_SUNG)
    assert (f"{SD1}:D1:K1", f"{GOC}:D3:K1") in s
    assert {(f"{SD1}:D1:K2", f"{GOC}:D3:K2:a"), (f"{SD1}:D1:K2", f"{GOC}:D3:K2:b")} <= s
    assert {(f"{SD1}:D1:K3", f"{GOC}:D5:K{k}") for k in (1, 2, 4)} <= s
    assert (f"{SD1}:D1:K3", f"{GOC}:D5:K3") not in s
    assert (f"{SD1}:D1:K4", f"{GOC}:D10:K3a") in s          # khoản chèn, không phải khoản 3
    assert (f"{SD1}:D1:K4", f"{GOC}:D10:K3") not in s
    assert (f"{SD1}:D1:K5", f"{GOC}:D10a") in s             # Điều chèn
    assert (f"{SD1}:D1:K5", f"{GOC}:D10") not in s
    assert (f"{SD1}:D1:K7", f"{GOC}:D12") in s
    assert (f"{NDS}:D1", f"{NDC}:D2:K1") in s               # Điều không có khoản, câu dẫn trong nội dung Điều
    # thay cụm từ: cạnh sửa đổi có ghi chú phương thức
    assert edges(vc, EdgeType.SUA_DOI_BO_SUNG, "replace_phrase") == {(f"{SD1}:D1:K6", f"{GOC}:D8:K2")}
    # văn bản sửa đổi không sinh dẫn chiếu nhầm về chính nó
    assert not {d for s_, d in edges(vc, EdgeType.DAN_CHIEU) if s_.startswith(SD1)}


def test_bai_bo_variants(vc):
    b = edges(vc, EdgeType.BAI_BO)
    assert {(f"{SD2}:D1:K2", f"{GOC}:D5:K3"), (f"{SD2}:D1:K2", f"{GOC}:D7")} <= b
    assert (f"{BB}:D1", f"{GOC}:D5:K4") in b
    # văn bản không có trong corpus: vẫn giữ id theo số hiệu
    assert {(f"{NDM}:D3:K4", "111/2098/TT-BTC:D5:K3"), (f"{NDM}:D3:K4", "111/2098/TT-BTC:D7")} <= b


def test_bai_bo_list_and_whole_doc():
    text = ("Điều 1. Bãi bỏ một số điều của Thông tư số 111/2098/TT-BTC\n1. Bãi bỏ các Điều 3, 4 và 5.\n"
            "Điều 2. Bãi bỏ văn bản\nBãi bỏ Thông tư số 112/2098/TT-BTC.")
    doc = extract_metadata(text, doc_id="1/2099/TT-BTC", title="Thông tư thử")
    r = extract_edges(parse_text(text, doc.doc_id), doc, lambda n, s: None)
    b = {(e.src, e.dst) for e in r.edges if e.type == EdgeType.BAI_BO}
    assert {("1/2099/TT-BTC:D1:K1", f"111/2098/TT-BTC:D{n}") for n in (3, 4, 5)} <= b
    assert ("1/2099/TT-BTC:D2", "112/2098/TT-BTC") in b


def test_thay_the_and_het_hieu_luc(vc):
    t = edges(vc, EdgeType.THAY_THE)
    assert {(NDM, NDC), (NDM, "27/2099/NĐ-CP"), (NDM, "30/2098/TT-BTC")} <= t


def test_het_hieu_luc_multiple_docs():
    text = ("Điều 9. Hiệu lực\nNghị định này có hiệu lực từ ngày 01/01/2100. Thông tư số 1/2098/TT-X và "
            "Thông tư số 2/2098/TT-X hết hiệu lực kể từ ngày Nghị định này có hiệu lực; khoản 2 Điều 3 Nghị định "
            "số 3/2098/NĐ-CP hết hiệu lực.")
    doc = extract_metadata(text, doc_id="5/2099/NĐ-CP", title="Nghị định thử")
    r = extract_edges(parse_text(text, doc.doc_id), doc, lambda n, s: None)
    t = {e.dst for e in r.edges if e.type == EdgeType.THAY_THE}
    assert t == {"1/2098/TT-X", "2/2098/TT-X"}
    assert {e.dst for e in r.edges if e.type == EdgeType.BAI_BO} == {"3/2098/NĐ-CP:D3:K2"}


def test_huong_dan(vc):
    h = edges(vc, EdgeType.HUONG_DAN)
    assert (NDC, f"{GOC}:D5:K3") in h                      # cấp điều khoản
    unc = {(e.src, e.dst) for e in vc.uncertain_edges if e.type == EdgeType.HUONG_DAN}
    assert (NDM, GOC) in unc                                # "quy định chi tiết một số điều ... về" -> cấp văn bản
    # câu "Căn cứ Nghị định số 99/... quy định chi tiết ..." mô tả văn bản khác: không sinh cạnh
    assert not any(src == NDC and dst == GOC for src, dst in unc | h)


def test_dan_chieu_variants(vc):
    d = edges(vc, EdgeType.DAN_CHIEU)
    assert (f"{GOC}:D12:K2", f"{GOC}:D12:K1") in d          # "khoản 1 Điều này" = Điều đang chứa câu
    assert (f"{GOC}:D12:K2", f"{GOC}:D3:K2:a") in d         # "điểm a khoản 2 Điều 3 của Luật này"
    assert (f"{GOC}:D12:K2", f"{VL}:D29") in d              # "tại Điều 29 Luật Việc làm" (không có "của")
    assert (f"{GOC}:D12:K3:b", f"{GOC}:D12:K3:a") in d      # "điểm a khoản này"
    assert not any(dst.endswith(":D1") or dst == f"{GOC}:Dnày" for _, dst in d)


def test_dan_chieu_dieu_nay_from_diem():
    text = "Điều 4. A\n1. Khoản một.\n2. Khoản hai:\na) Theo quy định tại khoản 1 Điều này;\nb) Khác."
    doc = extract_metadata(text, doc_id="X", title="X")
    r = extract_edges(parse_text(text, "X"), doc, lambda n, s: None)
    assert ("X:D4:K2:a", "X:D4:K1") in {(e.src, e.dst) for e in r.edges if e.type == EdgeType.DAN_CHIEU}


def test_dinh_nghia_quoted_and_bold(vc):
    dn = edges(vc, EdgeType.DINH_NGHIA)
    assert (f"{GOC}:D2:K1", "term:phí thử nghiệm") in dn
    assert (f"{GOC}:D2:K2", "term:người nộp phí") in dn
    text = "Điều 1. Phạm vi\nTrong Nghị định này, “tiền lương tháng” được hiểu là tiền lương theo tháng."
    doc = extract_metadata(text, doc_id="Y", title="Y")
    r = extract_edges(parse_text(text, "Y"), doc, lambda n, s: None)
    assert ("Y:D1", "term:tiền lương tháng") in {(e.src, e.dst) for e in r.edges}
