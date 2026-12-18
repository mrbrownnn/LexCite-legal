"""Parser: các biến thể định dạng thật của văn bản pháp luật (vbpl.vn / Công báo)."""
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import pytest

from core.ingest.chunk import build_chunks
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import DocType, NodeLevel

VAR = Path(__file__).parent / "fixtures" / "variants"
LAW = "11/2099/QH99"
ND = "12/2099/NĐ-CP"


def load(name: str) -> str:
    return (VAR / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def law():
    return parse_text(load("luat_bien_the.txt"), LAW)


@pytest.fixture(scope="module")
def decree():
    return parse_text(load("nghi_dinh_phu_luc.txt"), ND)


def test_fixtures_are_labeled():
    for p in VAR.glob("*.txt"):
        assert p.read_text(encoding="utf-8").startswith("VĂN BẢN GIẢ LẬP CHỈ DÙNG CHO TEST"), p.name


def test_dieu_header_variants(law):
    ids = law.by_id()
    assert ids[f"{LAW}:D1"].title == "Phạm vi điều chỉnh"          # "Điều 1:"
    assert ids[f"{LAW}:D2"].title == "Đối tượng áp dụng"           # "Điều 2 ."
    assert ids[f"{LAW}:D3"].title == "Giải thích từ ngữ"           # tiêu đề ở dòng sau
    assert ids[f"{LAW}:D5"].title == "Quyền của đơn vị thử"        # "**ĐIỀU 5.**"
    assert ids[f"{LAW}:D10a"].title == "Báo cáo đột xuất"          # Điều chèn 10a
    assert [a.number for a in law.articles()] == ["1", "2", "3", "5", "10", "10a", "11"]
    assert "Luật này quy định" in ids[f"{LAW}:D1"].text


def test_phan_chuong_muc(law, decree):
    ids = law.by_id()
    p1 = ids[f"{LAW}:PTHỨ_NHẤT"]
    assert p1.level == NodeLevel.PHAN and p1.title == "NHỮNG QUY ĐỊNH CHUNG"
    assert ids[f"{LAW}:CI"].title == "NHỮNG QUY ĐỊNH CHUNG VỀ PHẠM VI"  # cùng dòng
    assert ids[f"{LAW}:CII"].title == "QUYỀN VÀ NGHĨA VỤ"               # dòng sau
    assert ids[f"{LAW}:CI"].parent_id == p1.node_id
    assert ids[f"{LAW}:D11"].parent_id == f"{LAW}:PTHỨ_HAI:M1"           # Mục trực tiếp trong Phần
    # Mục không có Chương
    dids = decree.by_id()
    assert dids[f"{ND}:M1"].title == "QUY ĐỊNH CHUNG"
    assert dids[f"{ND}:M2"].title == "BIỂU THUẾ"
    assert dids[f"{ND}:D2"].parent_id == f"{ND}:M2"


def test_khoan_diem_variants(law):
    ids = law.by_id()
    assert f"{LAW}:D5:K1" in ids and f"{LAW}:D5:K2" in ids                # "1-"
    assert f"{LAW}:D5:K1:đ" in ids
    for k in ("1", "2", "3", "3a", "4"):                                    # "1)" và khoản chèn "3a)"
        assert f"{LAW}:D10:K{k}" in ids
    assert ids[f"{LAW}:D10:K3a"].text.startswith("Báo cáo điện tử")
    # điểm con a1, a2 thuộc điểm a
    a = ids[f"{LAW}:D10:K1:a"]
    assert [c.number for c in a.children] == ["a1", "a2"]
    assert ids[f"{LAW}:D10:K1:a:a1"].parent_id == a.node_id
    assert f"{LAW}:D10:K1:b" in ids


def test_khoan_tail_after_diem_list(law):
    k1 = law.by_id()[f"{LAW}:D5:K1"]
    d = law.by_id()[f"{LAW}:D5:K1:đ"]
    assert "Việc thực hiện các quyền" in k1.tail
    assert "Việc thực hiện" not in d.text
    full = k1.full_text()
    assert full.index("đ) Quyền khác") < full.index("Việc thực hiện")


def test_signature_split(law, decree):
    ids = law.by_id()
    last = ids[f"{LAW}:D11"]
    assert "CHỦ TỊCH" not in last.full_text() and "thông qua ngày" not in last.full_text()
    assert "CHỦ TỊCH QUỐC HỘI" in law.signature and "Nguyễn Văn Giả" in law.signature
    k2 = decree.by_id()[f"{ND}:D3:K2"]
    assert "Nơi nhận" not in k2.text and "TM. CHÍNH PHỦ" not in k2.text
    assert k2.text.endswith("91/2098/NĐ-CP.")
    assert "Nơi nhận:" in decree.signature and "THỦ TƯỚNG" in decree.signature
    assert "Bậc thuế" not in decree.signature


def test_appendix_tables(decree):
    ids = decree.by_id()
    pl1 = ids[f"{ND}:PL1"] if f"{ND}:PL1" in ids else ids[f"{ND}:PLI"]
    assert pl1.level == NodeLevel.PHU_LUC and pl1.title == "BIỂU THUẾ LŨY TIẾN TỪNG PHẦN"
    assert "| 3 | Trên 120 đến 216 |" in pl1.text
    pl2 = ids[f"{ND}:PLII"]
    assert "Điều 1. Nội dung mẫu" in pl2.text          # "Điều" trong phụ lục không mở Điều mới
    assert [a.number for a in decree.articles()] == ["1", "2", "3"]
    # "Phụ lục I ban hành kèm theo..." trong câu văn không mở phụ lục
    assert "Phụ lục I ban hành" in ids[f"{ND}:D2"].text

    doc = extract_metadata(load("nghi_dinh_phu_luc.txt"), title="Nghị định biến thể")
    chunks, _ = build_chunks(decree, doc)
    tables = [c for c in chunks if c.kind == "table"]
    assert tables and any("Thuế suất (%)" in c.text and "| 4 | Trên 216 đến 384" in c.text for c in tables)
    assert all("BIỂU THUẾ LŨY TIẾN" in c.breadcrumb for c in tables if c.dieu_id == pl1.node_id)


def test_tail_chunk_kept_when_split_by_diem():
    long_item = "nội dung rất dài " * 40
    text = "\n".join([
        "Điều 1. A", "1. Lead-in:", f"a) {long_item};", f"b) {long_item};", f"c) {long_item}.",
        "Đoạn kết thuộc khoản.", "2. Khoản hai.",
    ])
    r = parse_text(text, "X")
    assert r.by_id()["X:D1:K1"].tail == "Đoạn kết thuộc khoản."
    doc = extract_metadata(text, doc_id="X", title="X")
    chunks, _ = build_chunks(r, doc)
    by_id = {c.chunk_id: c for c in chunks}
    assert "X:D1:K1:a" in by_id and "X:D1:K1:tail" in by_id
    assert "Đoạn kết" in by_id["X:D1:K1:tail"].text and "Đoạn kết" not in by_id["X:D1:K1:c"].text


def test_quoted_amendment_blocks():
    text = """Điều 1. Sửa đổi, bổ sung một số điều của Luật số 11/2099/QH99
1. Sửa đổi, bổ sung Điều 5 như sau:
“Điều 5. Quyền của đơn vị thử
1. Đơn vị thử có quyền được cung cấp thông tin.
2. Đơn vị thử có quyền khiếu nại:
a) Khiếu nại lần đầu;
b) Khiếu nại lần hai.
”.
2. Sửa đổi khoản 2 Điều 10 như sau:
"2. Thời hạn báo cáo là ngày 20 tháng 12 hằng năm.
3. Dòng này vẫn trong ngoặc thẳng."
3. Bãi bỏ Điều 10a.
Điều 2. Hiệu lực thi hành
Luật này có hiệu lực thi hành kể từ ngày 01/7/2101."""
    r = parse_text(text, "A")
    ids = r.by_id()
    assert set(ids) == {"A:D1", "A:D1:K1", "A:D1:K2", "A:D1:K3", "A:D2"}
    assert "b) Khiếu nại lần hai." in ids["A:D1:K1"].text and ids["A:D1:K1"].text.endswith("”.")
    assert "3. Dòng này vẫn trong ngoặc thẳng" in ids["A:D1:K2"].text
    assert ids["A:D1:K3"].text == "Bãi bỏ Điều 10a."


def test_unicode_variants():
    raw = "Ðiều 1. Phạm\u200b vi\nLuật này quy định về hoà giải.\nÐIỀU 2. Khác\n1. Khoản một."
    for variant in (raw, unicodedata.normalize("NFD", raw)):
        r = parse_text(variant, "U")
        ids = r.by_id()
        assert ids["U:D1"].title == "Phạm vi"
        assert "hòa giải" in ids["U:D1"].text
        assert ids["U:D2:K1"].text == "Khoản một."


def test_chuong_title_not_signature():
    # "CHỦ TỊCH NƯỚC" là tiêu đề Chương (Hiến pháp), không phải khối chữ ký.
    text = "Điều 1. A\nNội dung.\nChương VI\nCHỦ TỊCH NƯỚC\nĐiều 86. Vị trí\nChủ tịch nước là người đứng đầu Nhà nước."
    r = parse_text(text, "H")
    assert r.by_id()["H:CVI"].title == "CHỦ TỊCH NƯỚC" and not r.signature
    assert "H:D86" in r.by_id()


def test_chuong_lowercase_reference_is_content():
    text = "Điều 1. A\nChương II của Luật này quy định chi tiết.\nĐiều 2. B"
    ids = parse_text(text, "X").by_id()
    assert "X:CII" not in ids and "Chương II của Luật này" in ids["X:D1"].text


# ---------- metadata ----------
FAKE = "VĂN BẢN GIẢ LẬP CHỈ DÙNG CHO TEST\n"


@pytest.mark.parametrize("header, so_hieu, doc_type, issuer", [
    ("CHÍNH PHỦ\nSố: 145/2099/NĐ-CP\nHà Nội, ngày 14 tháng 12 năm 2099\nNGHỊ ĐỊNH\nQUY ĐỊNH CHI TIẾT",
     "145/2099/NĐ-CP", DocType.NGHI_DINH, "Chính phủ"),
    ("QUỐC HỘI\nLuật số: 45/2099/QH99\nHà Nội, ngày 20 tháng 11 năm 2099\nBỘ LUẬT\nLAO ĐỘNG",
     "45/2099/QH99", DocType.BO_LUAT, "Quốc hội"),
    ("BỘ TÀI CHÍNH\nSố: 111/2099/TT-BTC\nHà Nội, ngày 15 tháng 8 năm 2099\nTHÔNG TƯ\nHƯỚNG DẪN THUẾ",
     "111/2099/TT-BTC", DocType.THONG_TU, "Bộ Tài chính"),
    ("BỘ TƯ PHÁP - BỘ TÀI CHÍNH\nSố: 01/2099/TTLT-BTP-BTC\nHà Nội, ngày 01 tháng 3 năm 2099\nTHÔNG TƯ LIÊN TỊCH\nX",
     "01/2099/TTLT-BTP-BTC", DocType.THONG_TU, "Bộ Tư pháp, Bộ Tài chính"),
    (("ỦY BAN THƯỜNG VỤ QUỐC HỘI\nNghị quyết số: 954/2099/UBTVQH99\nHà Nội, ngày 02 tháng 6 năm 2099\n"
      "NGHỊ QUYẾT\nVỀ ĐIỀU CHỈNH MỨC GIẢM TRỪ GIA CẢNH"), "954/2099/UBTVQH99", DocType.NGHI_QUYET,
     "Ủy ban Thường vụ Quốc hội"),
    ("BỘ LAO ĐỘNG – THƯƠNG BINH VÀ XÃ HỘI\nSố: 10/2099/TT-BLĐTBXH\nHà Nội, ngày 12 tháng 8 năm 2099\nTHÔNG TƯ\nX",
     "10/2099/TT-BLĐTBXH", DocType.THONG_TU, "Bộ Lao động - Thương binh và Xã hội"),
    # Nghị định có trích yếu xuống dòng bắt đầu bằng "BỘ LUẬT": loại vẫn là Nghị định
    (("CHÍNH PHỦ\nSố: 146/2099/NĐ-CP\nHà Nội, ngày 14 tháng 12 năm 2099\nNGHỊ ĐỊNH\nQUY ĐỊNH CHI TIẾT MỘT SỐ ĐIỀU CỦA\n"
      "BỘ LUẬT LAO ĐỘNG"), "146/2099/NĐ-CP", DocType.NGHI_DINH, "Chính phủ"),
])
def test_metadata_headers(header, so_hieu, doc_type, issuer):
    d = extract_metadata(FAKE + header + "\nĐiều 1. A\nNội dung.")
    assert (d.doc_id, d.doc_type, d.issuer) == (so_hieu, doc_type, issuer)


def test_metadata_suffix_type_without_header():
    from core.ingest.metadata import guess_doc_type
    assert guess_doc_type("x", "954/2099/UBTVQH99") == DocType.NGHI_QUYET
    assert guess_doc_type("x", "45/2099/QH99") == DocType.LUAT
    assert guess_doc_type("x", "01/2099/TTLT-BTP-BTC") == DocType.THONG_TU


@pytest.mark.parametrize("sentence, expected", [
    ("Nghị định này có hiệu lực thi hành kể từ ngày 01 tháng 02 năm 2100.", date(2100, 2, 1)),
    ("Thông tư này có hiệu lực kể từ ngày ký.", date(2099, 12, 14)),
    ("Nghị định này có hiệu lực thi hành sau 45 ngày kể từ ngày ký.", date(2099, 12, 14) + timedelta(days=45)),
    ("Thông tư này có hiệu lực thi hành kể từ ngày 01/7/2100.", date(2100, 7, 1)),
    # câu về văn bản khác đứng trước không được chọn
    (("Quyết định số 1/2098/QĐ-X có hiệu lực từ ngày 01/01/2099 nay được thay thế. "
      "Nghị định này có hiệu lực từ ngày 05/01/2100."), date(2100, 1, 5)),
])
def test_effective_date_phrases(sentence, expected):
    text = FAKE + "CHÍNH PHỦ\nSố: 145/2099/NĐ-CP\nHà Nội, ngày 14 tháng 12 năm 2099\nNGHỊ ĐỊNH\nX\n" \
        f"Điều 1. Hiệu lực\n{sentence}"
    d = extract_metadata(text)
    assert d.issued_date == date(2099, 12, 14)
    assert d.effective_date == expected


def test_metadata_fixtures():
    d = extract_metadata(load("nghi_dinh_phu_luc.txt"))
    assert d.doc_id == ND and d.doc_type == DocType.NGHI_DINH and d.issuer == "Chính phủ"
    assert d.issued_date == date(2099, 3, 10) and d.effective_date == date(2099, 3, 10) + timedelta(days=45)
    d = extract_metadata(load("luat_bien_the.txt"))
    assert d.doc_id == LAW and d.doc_type == DocType.LUAT and d.issuer == "Quốc hội"
    assert d.title == "Luật Biến thể định dạng" and d.effective_date == date(2100, 2, 1)


# ---- ngoặc kép lẫn loại / quên ngoặc trên vbpl.vn (trích đoạn ngắn từ NĐ 98/2020, NĐ 168/2024, NĐ 238/2026,
# NĐ 226/2025)


def _article_numbers(text: str) -> list[str]:
    return [n.number for n in parse_text(text, ND).articles()]


def test_mixed_curly_and_straight_quote_pairs_close():
    text = (
        "Điều 3. Giải thích từ ngữ\n"
        "2. “Buôn bán\" là việc thực hiện một, một số hoặc tất cả các hoạt động chào hàng.\n"
        "5. \"Hàng cấm” gồm hàng hóa cấm kinh doanh.\n"
        "Điều 4. Hình thức xử phạt\n"
        "1. Đi vào đường có biển “Cấm đi ngược chiều\";\n"
        "Điều 5. Xác định giá trị tang vật\n"
    )
    assert _article_numbers(text) == ["3", "4", "5"]


def test_closing_quote_without_opening_does_not_swallow_articles():
    text = (
        "Điều 8. Sửa đổi, bổ sung một số điểm, khoản của Điều 21\n"
        "3. Sửa đổi, bổ sung điểm c khoản 5 như sau:\n"
        "c) Điều khiển xe ô tô không lắp thiết bị giám sát hành trình;\".\n"   # bản gốc quên ngoặc mở
        "Điều 9. Sửa đổi, bổ sung một số điểm, khoản của Điều 26\n"
        "1. Sửa đổi điểm a khoản 1 như sau:\n"
        "\"a) Nội dung mới.\n"
        "\".\n"                                                                  # ngoặc đóng đứng riêng một dòng
        "Điều 10. Hiệu lực thi hành\n"
    )
    assert _article_numbers(text) == ["8", "9", "10"]


def test_unclosed_quote_resyncs_on_next_sequential_article():
    text = (
        "Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số 71/2024/NĐ-CP\n"
        "1. Sửa đổi Điều 10 như sau:\n"
        "\"Điều 10. Trách nhiệm cung cấp thông tin\n"
        "Nội dung điều được thay thế (bản gốc quên ngoặc đóng)\n"
        "Điều 2. Sửa đổi, bổ sung một số điều của Nghị định số 88/2024/NĐ-CP\n"
        "1. Bổ sung Điều 14a như sau:\n"
        "“Điều 14a. Bồi thường đối với cây trồng\n"
        "Điều 3. Hiệu lực thi hành\n"                                            # số kế tiếp, không có ngoặc mở
    )
    nums = _article_numbers(text)
    assert nums == ["1", "2", "3"]          # "Điều 10", "Điều 14a" trong ngoặc không thành Điều của văn bản
