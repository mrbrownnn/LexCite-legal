"""Bãi bỏ theo danh sách, bãi bỏ / thay thế / sửa đổi phụ lục. Câu mẫu lấy nguyên văn từ NĐ 49/2026, 144/2026, 421/2026,
226/2025, 158/2025, 293/2025, 168/2024 và TT 87/2026, 89/2026, 92/2015, Luật 34/2026."""
from datetime import date

from core.corpus import Corpus
from core.graph.extract_edges import (
    _appendix_refs,
    _dash_repeals,
    _repeal_segments,
    appendix_successors,
    ended_docs,
    extract_edges,
)
from core.graph.validity import edit_row, repeal_lines
from core.ingest.metadata import extract_metadata
from core.ingest.parse_structure import parse_text
from core.models import DocType, Document, EdgeType

KNOWN = {"226/2025/NĐ-CP", "71/2024/NĐ-CP", "92/2015/TT-BTC", "111/2013/TT-BTC", "181/2025/NĐ-CP", "135/2020/NĐ-CP",
         "102/2024/NĐ-CP", "128/2025/NĐ-CP"}


def _resolve(name, so):
    return so if so in KNOWN else None


def _extract(text: str, doc_id: str = "49/2026/NĐ-CP", title: str = "Nghị định quy định chi tiết"):
    doc = extract_metadata(text, doc_id=doc_id, title=title)
    return extract_edges(parse_text(text, doc_id), doc, _resolve)


def _dsts(res, type_=EdgeType.BAI_BO, method=None):
    return {e.dst for e in res.edges if e.type == type_ and (method is None or e.method == method)}


def _doc(doc_id: str, title: str, eff: date, kind=DocType.NGHI_DINH) -> Document:
    return Document(doc_id=doc_id, title=title, doc_type=kind, issued_date=eff, effective_date=eff)


SUB_ITEMS = (
    "Điều 16. Hiệu lực thi hành\n1. Nghị định này có hiệu lực thi hành từ ngày 31 tháng 01 năm 2026.\n"
    "2. Các quy định sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực thi hành:\n"
    "đ) Các điều, khoản, điểm của Nghị định số 151/2025/NĐ-CP, bao gồm:\n"
    "đ2) Điều 5, trừ các điểm i khoản 1, điểm g khoản 2 và điểm d khoản 5;\n"
    "g) Các điều, khoản, điểm và Phụ lục của Nghị định số 226/2025/NĐ-CP, bao gồm:\n"
    "g1) Khoản 12 Điều 1; khoản 1 Điều 3; các khoản 3, 4, 7, 8 và điểm b khoản 9, khoản 11, 13 và 15 Điều 4; các khoản 1, 2 "
    "và 3, điểm a và điểm b khoản 4, khoản 5 Điều 6; gạch đầu dòng thứ 1, gạch đầu dòng thứ 7 điểm a khoản 2, điểm a khoản 4 "
    "Điều 7; các gạch đầu dòng thứ 4, 6, 8, 11 và 12 điểm a khoản 3, khoản 6 Điều 7;\n"
    "g2) Phụ lục IV.")


def test_sub_items_inherit_the_document_and_dash_lines_stay_partial():
    res = _extract(SUB_ITEMS)
    x = "226/2025/NĐ-CP:"
    expected = ("D1:K12 D3:K1 D4:K3 D4:K4 D4:K7 D4:K8 D4:K9:b D4:K11 D4:K13 D4:K15 D6:K1 D6:K2 D6:K3 D6:K4:a D6:K4:b D6:K5 "
                "D7:K4:a D7:K6 PLIV")
    assert _dsts(res) == {x + p for p in expected.split()}
    assert _dsts(res, EdgeType.SUA_DOI_BO_SUNG, "repeal_lines") == {x + "D7:K2:a", x + "D7:K3:a"}


def test_item_with_exceptions_is_left_for_review():
    res = _extract(SUB_ITEMS)
    assert not any(e.dst.startswith("151/2025") for e in res.edges)
    assert [e.src for e in res.uncertain if e.type == EdgeType.BAI_BO] == ["49/2026/NĐ-CP:D16:K2:đ:đ2"]


def test_repeal_list_heads_and_chapter_items():
    res = _extract("Điều 6. Hiệu lực thi hành\n3. Bãi bỏ quy định tại:\n"
                   "c) Chương III của Thông tư số 92/2015/TT-BTC ngày 15 tháng 6 năm 2015 của Bộ trưởng Bộ Tài chính hướng dẫn "
                   "thực hiện thuế giá trị gia tăng và thuế thu nhập cá nhân;", "87/2026/TT-BTC")
    assert _dsts(res) == {"92/2015/TT-BTC:CIII"}
    res = _extract("Điều 99. Hiệu lực thi hành\n3. Thông tư này bãi bỏ:\n"
                   "c) Thông tư số 92/2015/TT-BTC ngày 15 tháng 6 năm 2015 của Bộ trưởng Bộ Tài chính hướng dẫn thực hiện thuế "
                   "giá trị gia tăng và Nghị định số 12/2015/NĐ-CP ngày 12/02/2015 của Chính phủ;", "89/2026/TT-BTC")
    assert _dsts(res) == {"92/2015/TT-BTC"}


def test_repeal_limited_to_one_subject_does_not_close_the_article():
    text = ("Điều 25. Hiệu lực thi hành\n6. Bãi bỏ các nội dung liên quan đến thuế thu nhập cá nhân đối với cá nhân kinh doanh "
            "hướng dẫn tại Điều 7, Điều 8, Điều 9 Thông tư số 111/2013/TT-BTC ngày 15/8/2013.")
    res = _extract(text, "92/2015/TT-BTC")
    assert not _dsts(res)
    assert _dsts(res, EdgeType.SUA_DOI_BO_SUNG, "repeal_content") == {f"111/2013/TT-BTC:D{n}" for n in (7, 8, 9)}

    c = Corpus()
    c.add_document(_doc("111/2013/TT-BTC", "Thông tư hướng dẫn thuế thu nhập cá nhân", date(2013, 10, 1), DocType.THONG_TU),
                   "Điều 9. Các khoản giảm trừ\n1. Giảm trừ gia cảnh.\n2. Giảm trừ bảo hiểm.")
    c.add_document(_doc("92/2015/TT-BTC", "Thông tư hướng dẫn cá nhân kinh doanh", date(2015, 7, 30), DocType.THONG_TU), text)
    c.build_graph()
    live = "\n".join(x.text for x in c.chunks_for_provision("111/2013/TT-BTC:D9", date(2016, 1, 1)))
    assert "Giảm trừ gia cảnh" in live and "Giảm trừ bảo hiểm" in live and "bãi bỏ một phần từ 30/07/2015" in live


def test_every_line_of_a_list_item_is_read():
    res = _extract("Điều 44. Hiệu lực thi hành\n2. Các quy định sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực:\n"
                   "c) Khoản 2 Điều 3; khoản 1, khoản 3 Điều 7 và khoản 2 Điều 8 Nghị định số 135/2020/NĐ-CP;\n"
                   "Phụ lục III ban hành kèm theo Nghị định số 135/2020/NĐ-CP ngày 18 tháng 11 năm 2020;", "158/2025/NĐ-CP")
    x = "135/2020/NĐ-CP:"
    assert _dsts(res) == {x + "D3:K2", x + "D7:K1", x + "D7:K3", x + "D8:K2", x + "PLIII"}


def test_segments_before_the_article_number_belong_to_it():
    segs = _repeal_segments("khoản 1; điểm c khoản 2; điểm a, điểm đ khoản 3; khoản 7; điểm a khoản 8 Điều 12")
    assert [s.strip() for s in segs] == ["khoản 1 Điều 12", "điểm c khoản 2 Điều 12", "điểm a, điểm đ khoản 3 Điều 12",
                                         "khoản 7 Điều 12", "điểm a khoản 8 Điều 12"]


def test_whole_appendix_and_part_of_an_appendix():
    def refs(text, default="226/2025/NĐ-CP"):
        return [(a.dst.split(":")[1], a.whole) for a in _appendix_refs(text, "1/2026/NĐ-CP", default, _resolve)]

    assert refs("Bãi bỏ khoản 7 Điều 15 và Phụ lục I kèm theo của Nghị định số 128/2025/NĐ-CP ngày 11 tháng 6 năm 2025") == [
        ("PLI", True)]
    assert refs("Bãi bỏ mục 4 Phụ lục XVIII.") == [("PLXVIII", False)]
    assert refs("Mẫu số 05, 06, 07 của Phụ lục I.") == [("PLI", False)]
    assert refs("Bãi bỏ khoản 3 Điều 5, điểm o khoản 4 Điều 9, điểm a khoản 6 Mục III Phần IV Phụ lục I; Mẫu số 11 Phụ lục II.") \
        == [("PLI", False), ("PLII", False)]
    assert refs("Phụ lục I, II, III, VII;") == [("PLI", True), ("PLII", True), ("PLIII", True), ("PLVII", True)]
    assert refs("khoản 2 Điều 5 về hồ sơ quy định tại Phụ lục II Nghị định số 128/2025/NĐ-CP") == []
    assert refs("Phụ lục IV ban hành kèm theo Nghị định này") == []


def test_article_inside_an_appendix_is_not_an_article_of_the_document():
    text = ("Điều 12. Sửa đổi, bổ sung, thay thế một số cụm từ của Nghị định số 102/2024/NĐ-CP\n"
            "3. Thay thế đoạn “Văn bản này được lập thành 06 bản” tại Điều 9 của Phụ lục XI thành “Văn bản này được lập thành …bản”")
    res = _extract(text, "54/2026/NĐ-CP")
    assert _dsts(res, EdgeType.SUA_DOI_BO_SUNG) == {"102/2024/NĐ-CP:PLXI"}


def test_successor_appendix_is_read_from_the_sentence():
    assert appendix_successors("Thay thế Danh mục (Phụ lục I, Phụ lục II) ban hành kèm theo Nghị định số 181/2025/NĐ-CP thành Danh "
                               "mục (Phụ lục I, Phụ lục II) ban hành kèm theo Nghị định này.", "144/2026/NĐ-CP") == {
        "I": "144/2026/NĐ-CP:PLI", "II": "144/2026/NĐ-CP:PLII"}
    assert appendix_successors("Thay thế Phụ lục IV về Danh mục ngành, nghề đầu tư kinh doanh có điều kiện bằng Phụ lục ban hành "
                               "kèm theo Luật này.", "24/2026/QH16") == {"IV": "24/2026/QH16:PL1"}


def test_second_replacement_closes_the_appendix_that_replaced_the_original():
    c = Corpus()
    c.add_document(_doc("181/2025/NĐ-CP", "Nghị định thuế GTGT", date(2025, 7, 1)),
                   "Điều 1. Phạm vi\nQuy định chi tiết.\nPHỤ LỤC I\nDanh mục một cũ\nPHỤ LỤC II\nDanh mục hai cũ")
    c.add_document(_doc("144/2026/NĐ-CP", "Nghị định sửa đổi thuế GTGT", date(2026, 6, 20)),
                   "Điều 5. Thay thế Danh mục (Phụ lục I, Phụ lục II)\n"
                   "Thay thế Danh mục (Phụ lục I, Phụ lục II) ban hành kèm theo Nghị định số 181/2025/NĐ-CP thành Danh mục (Phụ lục "
                   "I, Phụ lục II) ban hành kèm theo Nghị định này.\nPHỤ LỤC I\nDanh mục một mới\nPHỤ LỤC II\nDanh mục hai mới")
    c.add_document(_doc("421/2026/NĐ-CP", "Nghị định thay phụ lục", date(2026, 11, 26)),
                   "Điều 1. Thay thế Phụ lục II\nThay thế Phụ lục II ban hành kèm theo Nghị định số 181/2025/NĐ-CP được sửa đổi, bổ "
                   "sung bởi Nghị định số 144/2026/NĐ-CP bằng Phụ lục II ban hành kèm theo Nghị định này.\n"
                   "PHỤ LỤC II\nDanh mục hai mới nhất")
    c.build_graph()

    def live(day):
        return {p for d in ("181/2025", "144/2026", "421/2026") for n in ("I", "II")
                if c.chunks_for_provision(p := f"{d}/NĐ-CP:PL{n}", day)}

    assert live(date(2026, 1, 1)) == {"181/2025/NĐ-CP:PLI", "181/2025/NĐ-CP:PLII"}
    assert live(date(2026, 7, 1)) == {"144/2026/NĐ-CP:PLI", "144/2026/NĐ-CP:PLII"}
    assert live(date(2026, 12, 1)) == {"144/2026/NĐ-CP:PLI", "421/2026/NĐ-CP:PLII"}


def test_form_edits_annotate_only_the_named_forms():
    c = Corpus()
    c.add_document(_doc("71/2024/NĐ-CP", "Nghị định quy định về giá đất", date(2024, 8, 1)),
                   "Điều 1. Phạm vi\nQuy định về giá đất.\nPHỤ LỤC I\nDanh mục: Mẫu số 04, Mẫu số 05, Mẫu số 06 và Mẫu số 08\n"
                   "| Xã | Mẫu số 04 |\n|---|---|\nBẢNG THỐNG KÊ\n| Huyện | Mẫu số 05 |\n|---|---|\nBẢNG TỔNG HỢP\n"
                   "| Tỉnh | Mẫu số 08 |\n|---|---|\nBẢNG GIÁ")
    c.add_document(_doc("226/2025/NĐ-CP", "Nghị định sửa đổi", date(2025, 8, 15)),
                   "Điều 7. Thay thế, bãi bỏ cụm từ tại các nghị định\n1. Sửa đổi tại Nghị định số 71/2024/NĐ-CP\n"
                   "c) Bãi bỏ các cụm từ, khoản và mẫu như sau:\n- Mẫu số 05 của Phụ lục I.")
    c.build_graph()
    texts = [x.text for x in c.chunks_for_provision("71/2024/NĐ-CP:PLI", date(2025, 9, 1))]
    noted = [t for t in texts if "[226/2025/NĐ-CP sửa đổi, bổ sung từ 15/08/2025" in t]
    assert len(noted) == 2 and "Mẫu số 05 |" in noted[0] and "TỔNG HỢP" in noted[1]
    assert not any("226/2025" in t for t in texts if "THỐNG KÊ" in t or "BẢNG GIÁ" in t)


ROWS = "STT\nNGÀNH, NGHỀ\n1\nSản xuất con dấu\n2\nKinh doanh công cụ hỗ trợ\n3\nKinh doanh các loại pháo"


def test_numbered_rows_are_edited_only_when_the_row_is_certain():
    row = lambda n, name: f"| {n} | {name} |\n|---|---|"
    out = edit_row(ROWS, "Sửa đổi, bổ sung số thứ tự 2 như sau:", row(2, "Kinh doanh thuốc lá"))
    assert out is not None and "2\nKinh doanh thuốc lá\n3\n" in out and "công cụ hỗ trợ" not in out
    out = edit_row(ROWS, "Bổ sung số thứ tự 4 vào sau số thứ tự 3 như sau:", row(4, "Kinh doanh dịch vụ định danh điện tử"))
    assert out is not None and out.endswith("4\nKinh doanh dịch vụ định danh điện tử")
    assert edit_row(ROWS, "Bổ sung số thứ tự 138 vào sau số thứ tự 137 như sau:", row(138, "X")) is None
    assert edit_row(ROWS, "Sửa đổi, bổ sung số thứ tự 2 như sau:", row(5, "X")) is None


def test_dash_lines_are_removed_by_position_or_not_at_all():
    text = "a) Thay thế các cụm từ như sau:\n- Một;\n- Hai;\n- Ba."
    assert repeal_lines(text, [1, 3]) == "a) Thay thế các cụm từ như sau:\n- Hai;"
    assert repeal_lines(text, [4]) is None
    plain, found = _dash_repeals("gạch đầu dòng thứ 1, gạch đầu dòng thứ 7 điểm a khoản 2, điểm a khoản 4 Điều 7")
    assert plain == "điểm a khoản 2, điểm a khoản 4 Điều 7" and [r for _, r in found] == [("7", "2", "a")]


def test_documents_named_in_a_title_are_not_replaced():
    whole, _ = ended_docs("Thông tư số 96/2015/TT-BTC ngày 22 tháng 6 năm 2015 sửa đổi, bổ sung một số điều của Thông tư số "
                          "78/2014/TT-BTC ngày 18 tháng 6 năm 2014, Thông tư số 119/2014/TT-BTC ngày 25 tháng 8 năm 2014, Thông tư số "
                          "151/2014/TT-BTC ngày 10 tháng 10 năm 2014", "20/2026/TT-BTC", _resolve)
    assert whole == ["96/2015/TT-BTC"]


def test_chi_tiet_is_not_a_tiet_reference():
    res = _extract("Điều 2. Bổ sung khoản 15 Điều 4 Nghị định số 181/2025/NĐ-CP quy định chi tiết một số điều của Luật Thuế\n"
                   "“15. Thu nhập của doanh nghiệp có tổng doanh thu năm từ 01 tỷ đồng trở xuống.”.", "141/2026/NĐ-CP")
    assert _dsts(res, EdgeType.SUA_DOI_BO_SUNG) == {"181/2025/NĐ-CP:D4:K15"}
