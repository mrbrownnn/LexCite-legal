"""Ngày hiệu lực riêng của từng phần văn bản. Các câu quy định lấy nguyên văn từ văn bản thật (số hiệu ghi cạnh từng câu)."""
from datetime import date

import pytest

from core.corpus import Corpus
from core.graph.effective_dates import NOTE, expiry_exceptions, part_effects
from core.graph.validity import validity_code
from core.models import Chunk, DocType, Document
from core.retrieval.rerank import short_text

DOC = "41/2098/QH99"


def _corpus(*docs: tuple[str, str, date, str], issued: date | None = None) -> Corpus:
    c = Corpus()
    for doc_id, title, eff, text in docs:
        c.add_document(Document(doc_id=doc_id, title=title, doc_type=DocType.LUAT, issued_date=issued or eff,
                                effective_date=eff), text)
    c.build_graph()
    return c


def _text(c: Corpus, pid: str, day: date) -> str:
    return "\n".join(x.text for x in c.chunks_for_provision(pid, day))


def _sure(text: str, enclosing: str | None = None) -> set:
    return {(e.node_id.removeprefix("X:"), e.kind, e.when) for e in part_effects("X", text, enclosing) if e.sure}


def _unsure(text: str) -> set:
    return {(e.node_id.removeprefix("X:"), e.when) for e in part_effects("X", text) if not e.sure}


# ---------------------------------------------------------------------- đọc câu
@pytest.mark.parametrize("text, nodes, kind, when", [
    # 95/2025/QH15 Điều 58
    (("2. Khoản 1, điểm b khoản 3 Điều 56 và Mục 2, Mục 3 Chương II của Luật này có hiệu lực thi hành từ ngày 01 tháng 7 "
     "năm 2025."), {"D56:K1", "D56:K3:b", "CII:M2", "CII:M3"}, "start", date(2025, 7, 1)),
    # 143/2025/QH15 Điều 51
    (("2. Điều 7 và Danh mục ngành, nghề đầu tư kinh doanh có điều kiện quy định tại Phụ lục IV ban hành kèm theo Luật này "
     "có hiệu lực thi hành từ ngày 01 tháng 7 năm 2026."), {"D7", "PLIV"}, "start", date(2026, 7, 1)),
    # 34/2026/QH16 Điều 2
    (("b) Điểm a và điểm b khoản 15 Điều 1, khoản 2 Điều này và khoản 4 Điều 3 của Luật này có hiệu lực thi hành từ ngày "
     "01 tháng 3 năm 2027;"), {"D1:K15:a", "D1:K15:b", "D2:K2", "D3:K4"}, "start", date(2027, 3, 1)),
    # 441/2026/NĐ-CP Điều 6
    (("2. Quy định tại các khoản 1, 2, 3 và 4 Điều 2, Điều 3, Điều 4 và Điều 5 Nghị định này áp dụng từ ngày 01 tháng 7 năm "
     "2026."), {"D2:K1", "D2:K2", "D2:K3", "D2:K4", "D3", "D4", "D5"}, "start", date(2026, 7, 1)),
    # 49/2026/NĐ-CP Điều 16: "đến trước ngày"
    ("2. Chương IV Nghị định này được thực hiện đến trước ngày 01 tháng 3 năm 2027.", {"CIV"}, "end", date(2027, 3, 1)),
    # 96/2026/NĐ-CP Điều 111
    ("2. Điều 11 và 12 của Nghị định này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2026.", {"D11", "D12"}, "start",
     date(2026, 7, 1)),
])
def test_every_listed_part_gets_the_date(text, nodes, kind, when):
    assert _sure(text, "2") == {(n, kind, when) for n in nodes}


def test_last_day_is_inclusive_and_sub_points_are_only_noted():
    text = ("2. Quy định tại điểm c.4 khoản 1; các điểm b, c, d, đ và điểm e.1 khoản 3; khoản 4 Điều 19 Thông tư này thực "
            "hiện đến hết ngày 31 tháng 12 năm 2026.")   # 89/2026/TT-BTC Điều 100
    day = date(2027, 1, 1)
    assert _sure(text) == {(f"D19:{p}", "end", day) for p in ("K3:b", "K3:c", "K3:d", "K3:đ", "K4")}
    assert _unsure(text) == {("D19:K1:c", day), ("D19:K3:e", day)}


def test_date_limited_to_some_content_does_not_move_the_whole_provision():
    # 108/2025/QH15 Điều 52: Điều 13 trọn vẹn, Điều 26 chỉ phần hộ kinh doanh
    text = ("2. Quy định tại Điều 13 và việc sử dụng hóa đơn điện tử của hộ kinh doanh, cá nhân kinh doanh quy định tại "
            "Điều 26 của Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2026.")
    assert _sure(text) == {("D13", "start", date(2026, 1, 1))}
    assert _unsure(text) == {("D26", date(2026, 1, 1))}
    # 48/2024/QH15 Điều 18
    text = ("2. Quy định về mức doanh thu của hộ, cá nhân sản xuất, kinh doanh thuộc đối tượng không chịu thuế tại khoản 25 "
            "Điều 5 của Luật này và Điều 17 của Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2026.")
    assert _sure(text) == {("D17", "start", date(2026, 1, 1))}
    assert _unsure(text) == {("D5:K25", date(2026, 1, 1))}


def test_unknown_event_gives_no_date():
    text = "3. Khoản 9 Điều 60 của Luật này có hiệu lực thi hành từ ngày Nghị quyết số 61/2022/QH15 hết hiệu lực."
    assert _sure(text) == set() and _unsure(text) == {("D60:K9", None)}   # 31/2024/QH15 Điều 252


def test_transitional_rule_is_not_an_effective_date():
    text = ("2. Đối với đường cao tốc đưa vào khai thác trước ngày Luật này có hiệu lực thi hành mà chưa đáp ứng quy định "
            "tại khoản 1 Điều 45, khoản 2 Điều 47 của Luật này và các tuyến đường cao tốc quy định tại khoản 1 Điều này thì "
            "lộ trình đầu tư xây dựng đáp ứng quy định của Luật này thực hiện theo quy định của Chính phủ.")
    assert part_effects("X", text, "86") == []   # 35/2024/QH15 Điều 86


def test_expiry_exception_names_the_parts_that_live_longer():
    text = ("4. Luật Đầu tư số 61/2020/QH14 hết hiệu lực kể từ ngày Luật này có hiệu lực thi hành, trừ Điều 7 và Danh mục "
            "ngành, nghề đầu tư kinh doanh có điều kiện quy định tại Phụ lục IV ban hành kèm theo Luật Đầu tư năm 2020 hết "
            "hiệu lực kể từ ngày 01 tháng 7 năm 2026.")
    assert expiry_exceptions(text) == [("61/2020/QH14", ":D7", date(2026, 7, 1)), ("61/2020/QH14", ":PLIV", date(2026, 7, 1))]


# ---------------------------------------------------------------------- áp dụng vào corpus
def test_points_starting_later_are_hidden_until_their_day():
    c = _corpus((DOC, "Luật Dân số", date(2026, 7, 1),   # 113/2025/QH15 Điều 14, Điều 30
                 ("Điều 14. Duy trì mức sinh thay thế\n1. Các biện pháp bao gồm:\na) Nghỉ thai sản 07 tháng;\n"
                 "c) Hỗ trợ ở tỉnh có mức sinh thấp;\nd) Hỗ trợ sinh đủ 02 con;\ne) Biện pháp khác.\n"
                 "Điều 30. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2026.\n"
                 "2. Quy định tại điểm c và điểm d khoản 1 Điều 14 của Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm "
                 "2027.")))
    pid = f"{DOC}:D14:K1"
    before, after = _text(c, pid, date(2026, 12, 31)), _text(c, pid, date(2027, 1, 1))
    assert "07 tháng" in before and "mức sinh thấp" not in before and "02 con" not in before
    assert "mức sinh thấp" in after and "02 con" in after
    assert "02 con" not in c.article_text(c.chunks_for_provision(pid)[0], date(2026, 12, 31))
    spans = sorted((x.valid_from, x.valid_to or date.max) for x in c.chunks_for_provision(pid))
    assert spans == [(date(2026, 7, 1), date(2027, 1, 1)), (date(2027, 1, 1), date.max)]


def test_points_starting_earlier_share_one_version():
    c = _corpus((DOC, "Luật Đường bộ", date(2025, 1, 1),   # 35/2024/QH15 Điều 42, Điều 85
                 ("Điều 42. Nguồn thu\n2. Nguồn thu bao gồm:\na) Phí qua đầu phương tiện;\nb) Phí đường cao tốc;\nc) Thu khác.\n"
                 "Điều 85. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2025.\n"
                 "2. Điểm a và điểm b khoản 2 Điều 42 của Luật này có hiệu lực thi hành từ ngày 01 tháng 10 năm 2024.")))
    pid = f"{DOC}:D42:K2"
    early = c.chunks_for_provision(pid, date(2024, 10, 1))
    assert len(early) == 1 and "đầu phương tiện" in early[0].text and "cao tốc" in early[0].text
    assert "Thu khác" not in early[0].text and "Thu khác" in _text(c, pid, date(2025, 1, 1))
    assert not c.chunks_for_provision(pid, date(2024, 9, 30))


def test_law_amending_another_laws_start_date_moves_the_whole_law():
    c = _corpus(   # 43/2024/QH15 Điều 1 sửa Điều 252 Luật Đất đai 31/2024/QH15
        (DOC, "Luật Đất đai", date(2025, 1, 1),
         ("Điều 1. Phạm vi\nLuật này quy định về đất đai.\nĐiều 252. Hiệu lực thi hành\n"
         "1. Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2025, trừ trường hợp quy định tại khoản 2 Điều này.\n"
         "2. Điều 190 của Luật này có hiệu lực thi hành từ ngày 01 tháng 4 năm 2024.")),
        ("43/2098/QH99", "Luật sửa đổi", date(2024, 8, 1),
         (f"Điều 1. Sửa đổi, bổ sung một số điều của Luật Đất đai số {DOC}\n2. Sửa đổi, bổ sung khoản 1 Điều 252 như sau:\n"
         "“1. Luật này có hiệu lực thi hành từ ngày 01 tháng 8 năm 2024, trừ trường hợp quy định tại khoản 2 và khoản 3 Điều "
         "này.”.")))
    assert c.docs[DOC].effective_date == date(2024, 8, 1)
    assert c.chunks_for_provision(f"{DOC}:D1", date(2024, 8, 1)) and not c.chunks_for_provision(f"{DOC}:D1", date(2024, 7, 31))


def test_part_effective_on_the_day_the_law_was_passed():
    c = _corpus((DOC, "Nghị định Mẫu", date(2024, 8, 1),   # 71/2024/NĐ-CP Điều 37, Điều 39
                 ("Điều 37. Sửa đổi\n1. Nội dung.\nĐiều 39. Hiệu lực thi hành\n"
                 "2. Điều 37 của Nghị định này có hiệu lực kể từ ngày Nghị định này được ký ban hành.")),
                issued=date(2024, 6, 27))
    assert c.chunks_for_provision(f"{DOC}:D37")[0].valid_from == date(2024, 6, 27)


def test_chapter_carried_out_until_a_day_ends_there():
    c = _corpus((DOC, "Nghị định Mẫu", date(2026, 1, 31),   # 49/2026/NĐ-CP Điều 16
                 ("Chương IV\nTHỦ TỤC\nĐiều 14. Trình tự\n1. Một.\n2. Hai.\nChương V\nTHI HÀNH\nĐiều 16. Hiệu lực thi hành\n"
                 "2. Chương IV Nghị định này được thực hiện đến trước ngày 01 tháng 3 năm 2027.")))
    assert {x.valid_to for x in c.chunks_for_provision(f"{DOC}:D14")} == {date(2027, 3, 1)}
    assert {x.valid_to for x in c.chunks_for_provision(f"{DOC}:D16")} == {None}


def test_condition_without_a_date_is_quoted_and_not_shown_as_in_force():
    sentence = ("Quy định tại các điểm e, g, h khoản 2 Điều 7 và Điều 14 của Nghị định này có hiệu lực thi hành kể từ ngày "
                "Nghị định quy định về tuyển dụng, quản lý người lao động Việt Nam làm việc cho tổ chức, cá nhân nước ngoài "
                "tại Việt Nam")   # 283/2026/NĐ-CP Điều 66
    c = _corpus((DOC, "Nghị định Mẫu", date(2026, 9, 10),
                 ("Điều 13. Khác\nNội dung.\nĐiều 14. Vi phạm\n1. Phạt tiền.\nĐiều 66. Hiệu lực thi hành\n"
                 f"3. {sentence} có hiệu lực thi hành.")))
    day = date(2026, 12, 25)
    [chunk] = c.chunks_for_provision(f"{DOC}:D14")
    assert sentence in chunk.text and chunk.valid_from == date(2026, 9, 10)
    assert validity_code(chunk, day) == "conditional"
    assert sentence in c.article_text(chunk, day)
    assert validity_code(c.chunks_for_provision(f"{DOC}:D13")[0], day) == "valid"


def test_dated_note_stops_warning_once_the_day_has_come():
    c = _corpus((DOC, "Luật Thuế", date(2027, 1, 1),   # 33/2026/QH16 Điều 4
                 ("Điều 2. Thuế đất\n1. Giá tính thuế:\nb) Theo bảng giá đất.\nĐiều 4. Hiệu lực thi hành\n"
                 "4. Quy định về bảng giá đất tại điểm b khoản 1 Điều 2 của Luật này có hiệu lực thi hành từ ngày 01 tháng 01 "
                 "năm 2028.")))
    [chunk] = c.chunks_for_provision(f"{DOC}:D2:K1")
    assert validity_code(chunk, date(2027, 6, 1)) == "conditional"
    assert validity_code(chunk, date(2028, 1, 1)) == "valid"


def test_chapter_ends_with_the_decrees_it_names():
    line = ("Chương V của Nghị định này hết hiệu lực theo quy định của Nghị định số 140/2025/NĐ-CP, "
            "Nghị định số 144/2025/NĐ-CP.")
    pe = part_effects("54/2026/NĐ-CP", line, "41", event_date=lambda ev: date(2027, 3, 1))
    assert [(p.node_id, p.when, p.kind, p.sure) for p in pe] == [("54/2026/NĐ-CP:CV", date(2027, 3, 1), "end", False)]
    days = {"140/2025/NĐ-CP": date(2027, 3, 1), "144/2025/NĐ-CP": date(2028, 1, 1)}
    assert not part_effects("54/2026/NĐ-CP", line, "41", event_date=lambda ev: next(d for k, d in days.items() if k in ev))


def test_notes_stay_out_of_search_text():
    """Lưu ý hiệu lực hiện cho người đọc và model, nhưng không tham gia tìm kiếm và xếp hạng."""
    text = "2. Việc giao đất theo quy định hiện hành."
    note = f"{NOTE} toàn bộ nội dung trên chỉ được thực hiện đến hết ngày 01/05/2031. “Khoản 3 [cũ]”.]"
    c = Chunk("a:D1:K2", "a:D1:K2", "a", "a:D1", f"{text}\n{note}", "Luật A", "Khoản 2 Điều 1")
    assert note in c.text
    assert c.search_text == text and c.embed_text == f"Luật A\n{text}" and "Lưu ý" not in short_text(c)
    c.text = "Nội dung thường [Lưu ý hiệu lực: giữa dòng] còn nguyên."
    assert c.search_text == c.text
