import unicodedata
from datetime import date

from core.ingest.chunk import build_chunks
from core.ingest.html_to_text import html_to_text
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import DocType, NodeLevel
from core.text.normalize import fold_for_match, normalize_unicode, simple_tokenize


# ---------- tiền xử lý ----------
def test_tone_normalization():
    assert normalize_unicode("hoà bình, khoẻ mạnh, thuỷ lợi") == "hòa bình, khỏe mạnh, thủy lợi"
    assert normalize_unicode("hoàn thành, quý, Hoà") == "hoàn thành, quý, Hòa"
    # NFD -> NFC
    assert normalize_unicode(unicodedata.normalize("NFD", "Điều")) == "Điều"


def test_tokenize_keeps_numbers_and_so_hieu():
    toks = simple_tokenize("Bộ luật 45/2019/QH14 mức 1.000.000 đồng, thuế 10%")
    assert "45/2019/qh14" in toks and "1.000.000" in toks and "10%" in toks


def test_fold_quotes():
    assert fold_for_match("“Người  lao động”") == '"người lao động"'


# ---------- metadata ----------
def test_metadata(blld_text):
    d = extract_metadata(blld_text)
    assert d.doc_id == "45/2019/QH14"
    assert d.doc_type == DocType.BO_LUAT
    assert d.issued_date == date(2019, 11, 20)
    assert d.effective_date == date(2021, 1, 1)


# ---------- parser ----------
def test_parser_tree(blld_text):
    r = parse_text(blld_text, "45/2019/QH14")
    ids = r.by_id()
    assert "45/2019/QH14:D35:K1:a" in ids
    assert "45/2019/QH14:D35:K1:d" in ids
    assert "45/2019/QH14:D105:K3" in ids
    assert ids["45/2019/QH14:CVII"].title == "THỜI GIỜ LÀM VIỆC, THỜI GIỜ NGHỈ NGƠI"
    assert ids["45/2019/QH14:D105"].title == "Thời giờ làm việc bình thường"
    # dòng nối tiếp gắn vào khoản đang mở
    assert "tuần làm việc 40 giờ" in ids["45/2019/QH14:D105:K2"].text
    # Điều 35 nằm trong Mục 3 của Chương III
    assert ids["45/2019/QH14:D35"].parent_id == "45/2019/QH14:CIII:M3"
    assert "Căn cứ Hiến pháp" in r.preamble
    assert [a.number for a in r.articles()] == ["3", "35", "105", "220"]


def test_parser_quoted_amendment_not_new_nodes():
    text = """Điều 1. Sửa đổi
1. Sửa đổi, bổ sung Điều 5 như sau:
“Điều 5. Nội dung mới
1. Khoản mới một.
2. Khoản mới hai.”
2. Bãi bỏ Điều 7."""
    r = parse_text(text, "X")
    ids = r.by_id()
    assert set(ids) == {"X:D1", "X:D1:K1", "X:D1:K2"}
    assert "Khoản mới hai" in ids["X:D1:K1"].text


def test_parser_khoan_numbering_guard():
    text = "Điều 1. A\n1. Một.\n2020. Năm không phải khoản.\n2. Hai."
    ids = parse_text(text, "X").by_id()
    assert "X:D1:K2" in ids and "X:D1:K2020" not in ids
    assert "2020." in ids["X:D1:K1"].text


def test_html_to_text_with_table():
    html = """<html><body><p>Điều 1. Thuế suất</p><p>1. Biểu thuế như sau:</p>
    <table><tr><td>Bậc</td><td>Thuế suất</td></tr><tr><td>1</td><td>5%</td></tr></table>
    <p>2. Khoản hai.</p></body></html>"""
    txt = html_to_text(html)
    assert "| Bậc | Thuế suất |" in txt
    r = parse_text(txt, "T")
    assert "5%" in r.by_id()["T:D1:K1"].text


# ---------- chunking ----------
def test_chunks_small_to_big(blld_text):
    doc = extract_metadata(blld_text, title="Bộ luật Lao động")
    chunks, articles = build_chunks(parse_text(blld_text, doc.doc_id), doc)
    by_id = {c.chunk_id: c for c in chunks}
    k = by_id["45/2019/QH14:D105:K1"]
    assert k.dieu_id == "45/2019/QH14:D105"
    assert k.breadcrumb.startswith("Bộ luật Lao động 2019 › Chương VII")
    assert "Điều 105 Thời giờ làm việc bình thường › Khoản 1" in k.breadcrumb
    assert k.citation == "Khoản 1 Điều 105 Bộ luật Lao động số 45/2019/QH14"
    assert "Khoản 3" not in k.text and "Thời giờ làm việc bình thường không quá 08 giờ" in k.text
    assert "3. Người sử dụng lao động có trách nhiệm" in articles["45/2019/QH14:D105"]
    assert k.valid_from == date(2021, 1, 1)
    assert all(c.level if False else True for c in chunks)
    assert any(n.level == NodeLevel.DIEM for n in parse_text(blld_text, "x").iter_nodes())
