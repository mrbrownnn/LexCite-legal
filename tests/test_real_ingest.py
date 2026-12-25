"""Nạp dữ liệu thật: manifest có trường phụ, trang vbpl.vn (RSC payload), và các lỗi parser/graph gặp trên văn bản thật.

Các đoạn văn bản trong test là trích ngắn (đã rút gọn) từ văn bản quy phạm pháp luật công khai.
"""
import json
from datetime import date
from pathlib import Path

from core.corpus import Corpus
from core.graph.extract_edges import RE_AMENDED_LIST, _drop_amended_lists, fix_so_hieu_typos
from core.graph.manifest_edges import manifest_edges, reconcile
from core.ingest import vbpl
from core.ingest.cli import build_corpus, split_entry
from core.ingest.html_to_text import html_to_text
from core.ingest.parse_structure import parse_text
from core.models import DocType, Document, Edge, EdgeType, ValidityStatus

FIX = Path(__file__).parent / "fixtures"


def _doc(doc_id: str, title: str, dtype=DocType.LUAT, issued=None, eff=None, **kw) -> Document:
    return Document(doc_id=doc_id, title=title, doc_type=dtype, issued_date=issued, effective_date=eff, **kw)


def _law(n: int, title: str, body: str) -> str:
    return f"QUỐC HỘI\nLuật số: {n}\nLUẬT\n{title.upper()}\n{body}"


# ------------------------------------------------------------------ manifest -> Document.extra


def test_split_entry_keeps_extra_keys_and_marks_official_fields():
    entry = {"path": "raw/x.html", "doc_id": "1/2020/QH14", "title": "Luật A", "doc_type": "Luật",
             "status": "Hết hiệu lực một phần", "effective_date": "2021-01-01", "fetch_url": "https://vbpl.vn/x",
             "notes": "ghi chú", "verified_from": ["https://vbpl.vn/x"], "unverified": True,
             "amended_by": ["2/2021/QH15"], "guides": []}
    kw, extra = split_entry(entry)
    assert kw["status"] is ValidityStatus.HET_HIEU_LUC_MOT_PHAN and kw["doc_type"] is DocType.LUAT
    assert kw["effective_date"] == date(2021, 1, 1)
    assert "fetch_url" not in kw and "path" not in extra
    assert extra["fetch_url"] == "https://vbpl.vn/x" and extra["unverified"] is True
    assert extra["amended_by"] == ["2/2021/QH15"]
    assert extra["official_fields"] == ["status", "effective_date"]


BASE = _law(1, "Luật Thử nghiệm", "Điều 1. Phạm vi\nLuật này quy định thử nghiệm.\nĐiều 2. Mức\n1. Mức một.\n2. Mức hai.")
NEW = _law(2, "Luật Thử nghiệm", "Điều 1. Phạm vi\nLuật này quy định thử nghiệm mới.\nĐiều 2. Hiệu lực\n"
           "Luật này có hiệu lực từ ngày 01 tháng 01 năm 2030.")
GUIDE = ("CHÍNH PHỦ\nSố: 3/2025/NĐ-CP\nNGHỊ ĐỊNH\nQuy định chi tiết\nĐiều 1. Phạm vi\n"
         "Nghị định này quy định một số nội dung.")


def _write_manifest(tmp_path: Path, rows: list[tuple[str, str, dict]]) -> Path:
    (tmp_path / "raw").mkdir()
    lines = []
    for name, text, entry in rows:
        (tmp_path / "raw" / name).write_text(text, encoding="utf-8")
        lines.append(json.dumps({"path": f"raw/{name}", **entry}, ensure_ascii=False))
    lines.append(json.dumps({"path": "raw/missing.html", "doc_id": "9/2020/QH14", "title": "Không tải được"}))
    m = tmp_path / "manifest.jsonl"
    m.write_text("\n".join(lines), encoding="utf-8")
    return m


def test_build_corpus_manifest_relations_and_official_metadata(tmp_path):
    m = _write_manifest(tmp_path, [
        ("a.txt", BASE, {"doc_id": "1/2020/QH14", "title": "Luật Thử nghiệm", "issued_date": "2020-01-01",
                         "effective_date": "2020-07-01", "status": "Hết hiệu lực", "expiry_date": "2029-12-31",
                         "replaced_by": ["2/2029/QH15"], "notes": "x", "fetch_url": "https://vbpl.vn/a"}),
        ("b.txt", NEW, {"doc_id": "2/2029/QH15", "title": "Luật Thử nghiệm", "issued_date": "2029-06-01",
                        "effective_date": "2030-01-01", "status": "Còn hiệu lực", "replaces": ["1/2020/QH14"]}),
        ("c.txt", GUIDE, {"doc_id": "3/2025/NĐ-CP", "title": "Nghị định hướng dẫn", "effective_date": "2025-01-01",
                          "guides": ["1/2020/QH14", "404/2000/QH10"]}),
    ])
    c = build_corpus(m)
    assert set(c.docs) == {"1/2020/QH14", "2/2029/QH15", "3/2025/NĐ-CP"}  # dòng thiếu file bị bỏ qua
    old = c.docs["1/2020/QH14"]
    assert old.extra["fetch_url"] == "https://vbpl.vn/a" and old.extra["notes"] == "x"
    # Cạnh từ manifest: một cạnh THAY_THE (replaced_by và replaces không bị nhân đôi), một HUONG_DAN.
    man = {(e.src, e.dst, e.type) for e in c.edges if e.method == "manifest"}
    assert man == {("2/2029/QH15", "1/2020/QH14", EdgeType.THAY_THE), ("3/2025/NĐ-CP", "1/2020/QH14", EdgeType.HUONG_DAN)}
    # Ngày hết hiệu lực chính thức (31/12/2029) không bị ghi đè bằng ngày hiệu lực văn bản mới (01/01/2030).
    assert old.expiry_date == date(2029, 12, 31) and old.status == ValidityStatus.HET_HIEU_LUC
    assert not c.chunks_for_provision("1/2020/QH14:D2", date(2029, 12, 31))
    # Lưu/đọc giữ extra; corpus cũ không có trường extra vẫn đọc được.
    out = tmp_path / "corpus.json"
    c.save(out)
    c2 = Corpus.load(out)
    assert c2.docs["1/2020/QH14"].extra["replaced_by"] == ["2/2029/QH15"]
    assert c2.docs["1/2020/QH14"].is_official("expiry_date")
    data = json.loads(out.read_text(encoding="utf-8"))
    for d in data["docs"]:
        d.pop("extra")
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert Corpus.load(out).docs["1/2020/QH14"].extra == {}


def test_manifest_edges_skip_existing_regex_edges_and_amendments():
    docs = {
        "1/2020/QH14": _doc("1/2020/QH14", "A", extra={"replaced_by": ["2/2029/QH15"], "amended_by": ["5/2022/QH15"]}),
        "2/2029/QH15": _doc("2/2029/QH15", "B"),
        "5/2022/QH15": _doc("5/2022/QH15", "C", extra={"amends": ["1/2020/QH14"]}),
    }
    existing = [Edge("2/2029/QH15", "1/2020/QH14", EdgeType.THAY_THE)]
    assert manifest_edges(docs, existing) == []  # regex đã có; amends/amended_by không thành cạnh doc-level


def test_reconcile_moves_contradicted_whole_doc_edges_to_uncertain():
    docs = {
        "45/2019/QH14": _doc("45/2019/QH14", "Bộ luật Lao động", status=ValidityStatus.HET_HIEU_LUC_MOT_PHAN,
                             extra={"official_fields": ["status"]}),
        "41/2024/QH15": _doc("41/2024/QH15", "Luật BHXH", eff=date(2025, 7, 1)),
        "65/2013/NĐ-CP": _doc("65/2013/NĐ-CP", "NĐ 65", extra={"replaced_by": ["253/2026/NĐ-CP"]}),
        "87/2026/TT-BTC": _doc("87/2026/TT-BTC", "TT 87", eff=date(2026, 7, 1)),
    }
    bad1 = Edge("41/2024/QH15", "45/2019/QH14", EdgeType.THAY_THE)
    bad2 = Edge("87/2026/TT-BTC", "65/2013/NĐ-CP", EdgeType.THAY_THE)
    ok = Edge("87/2026/TT-BTC", "111/2013/TT-BTC", EdgeType.THAY_THE)
    guide = Edge("65/2013/NĐ-CP", "109/2025/QH15", EdgeType.HUONG_DAN, confidence=0.6)
    docs["65/2013/NĐ-CP"].extra["guides"] = ["04/2007/QH12"]
    keep, unc = reconcile(docs, [bad1, bad2, ok], [guide], today=date(2026, 12, 16))
    assert keep == [ok]
    assert {(e.src, e.dst) for e in unc} == {(bad1.src, bad1.dst), (bad2.src, bad2.dst)}
    assert all(e.confidence <= 0.3 for e in unc)


# ------------------------------------------------------------------ vbpl.vn (Next.js RSC payload)


def test_vbpl_flight_decoding_metadata_and_body():
    html = (FIX / "vbpl_synthetic.html").read_text(encoding="utf-8")
    assert vbpl.is_next_flight(html)
    flight = vbpl.decode_flight(html)
    meta = vbpl.metadata(flight)
    assert meta["docNum"] == "999/2099/NĐ-CP" and meta["effStatus"]["name"] == "Còn hiệu lực"
    rows = vbpl.text_rows(flight)
    assert rows["12"] == "(function(){return 1;})();\n"  # dòng T theo sau là dòng khác không có "\n" ngăn cách
    body, _ = vbpl.extract(html)
    assert body.startswith("<html>") and body.rstrip().endswith("</html>")  # độ dài tính theo byte UTF-8


def test_vbpl_html_to_text_and_parse():
    text = html_to_text((FIX / "vbpl_synthetic.html").read_text(encoding="utf-8"))
    assert "Đang tải dữ liệu" not in text
    lines = text.splitlines()
    assert "Điều 2. Mức hỗ trợ" in lines and "a) Có hợp đồng lao động;" in lines
    assert "| 2 | 10 |" in lines and "Quy định thử nghiệm về trích xuất" in lines
    pr = parse_text(text, "999/2099/NĐ-CP")
    ids = pr.by_id()
    assert [a.number for a in pr.articles()] == ["1", "2", "3"]
    assert "| 1 | 5 |" in ids["999/2099/NĐ-CP:D2:K1"].text  # bảng thuộc khoản 1, không thành khoản "1"/"2"
    assert ids["999/2099/NĐ-CP:D2:K2:b"].text == "Đã đóng bảo hiểm."


def test_generic_html_layout_tables_and_known_content_frame():
    html = ("<html><body><table><tr><td><p>Trang chủ</p><p>Hà Nội 17°</p></td></tr></table>"
            "<div id='block_detail'><table class='layout'><tr><td>"
            "<table><tr><td><p>QUỐC HỘI</p></td><td><p>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</p></td></tr></table>"
            + "".join(f"<p>Điều {i}. Tên điều {i}</p><p>Nội dung {i}.</p>" for i in range(1, 30))
            + "</td></tr></table></div></body></html>")
    lines = html_to_text(html).splitlines()
    assert "Trang chủ" not in lines  # chỉ lấy khung toàn văn
    assert lines[0] == "| QUỐC HỘI | CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM |"  # bảng lá thành markdown
    assert "Điều 29. Tên điều 29" in lines  # bảng dàn trang không bị gộp thành một dòng


# ------------------------------------------------------------------ parser regressions (văn bản thật)


def test_parser_accepts_dieu_typo():
    # Luật BHXH 41/2024/QH15 trên vbpl.vn: "Điêu 38." (sai dấu)
    pr = parse_text("Điều 37. A\nNội dung.\nĐiêu 38. Chậm đóng bảo hiểm xã hội\n1. Chưa đóng.\nĐiều 39. C\nX.", "41/2024/QH15")
    assert [a.number for a in pr.articles()] == ["37", "38", "39"]


# ------------------------------------------------------------------ graph regressions (văn bản thật)


def test_amended_list_is_not_replaced():
    s = ("Luật Bảo hiểm xã hội số 58/2014/QH13 đã được sửa đổi, bổ sung một số điều theo Luật số 84/2015/QH13 , "
         "Luật số 35/2018/QH14 , Bộ luật số 45/2019/QH14 (sau đây gọi chung là Luật số 58/2014/QH13 ) và "
         "Nghị quyết số 93/2015/QH13 ngày 22 tháng 6 năm 2015 hết hiệu lực")
    kept = _drop_amended_lists(s)
    assert "45/2019/QH14" not in kept and "84/2015/QH13" not in kept
    assert "58/2014/QH13" in kept and "93/2015/QH13" in kept
    assert RE_AMENDED_LIST.search("đã được sửa đổi, bổ sung theo Pháp lệnh số 07/2025/UBTVQH15 hết")


def test_fix_so_hieu_typo_only_when_confirmed():
    c = Corpus()
    c.docs["45/2019/QH14"] = _doc("45/2019/QH14", "Bộ luật Lao động", DocType.BO_LUAT)
    t = "Sửa đổi khoản 1 Điều 139 của Bộ luật Lao động số 49/2019/QH14 như sau:"
    assert "số 45/2019/QH14" in fix_so_hieu_typos(t, c.resolve_doc, ["45/2019/QH14"])
    assert fix_so_hieu_typos(t, c.resolve_doc, []) == t
    assert fix_so_hieu_typos(t.replace("2019", "2018"), c.resolve_doc, ["45/2019/QH14"]) == t.replace("2019", "2018")


BLLD = ("QUỐC HỘI\nBộ luật số: 45/2019/QH14\nBỘ LUẬT\nLAO ĐỘNG\nĐiều 112. Nghỉ lễ, tết\n"
        "1. Người lao động được nghỉ làm việc trong những ngày lễ, tết sau đây:\na) Tết Dương lịch: 01 ngày;\n"
        "e) Ngày Giỗ Tổ Hùng Vương: 01 ngày.\n2. Lao động là người nước ngoài được nghỉ thêm.\n"
        "3. Thủ tướng Chính phủ quyết định cụ thể ngày nghỉ.\n"
        "Điều 139. Nghỉ thai sản\n1. Lao động nữ được nghỉ thai sản 06 tháng.\n2. Khác.")
SUA_BLLD = ("QUỐC HỘI\nLuật số: 52/2026/QH16\nLUẬT\nSỬA ĐỔI, BỔ SUNG MỘT SỐ ĐIỀU CỦA BỘ LUẬT LAO ĐỘNG\n"
            "Điều 1. Sửa đổi, bổ sung một số điều của Bộ luật Lao động\n"
            "1. Sửa đổi, bổ sung một số điểm, khoản của Điều 112 như sau:\n"
            "a) Bổ sung điểm g vào sau điểm e khoản 1 như sau:\n“g) Ngày Văn hóa Việt Nam: 01 ngày.”;\n"
            "b) Sửa đổi, bổ sung khoản 3 như sau:\n“3. Thủ tướng Chính phủ quyết định cụ thể ngày nghỉ hằng năm.”.\n"
            "Điều 2. Hiệu lực thi hành\nLuật này có hiệu lực thi hành từ ngày 01 tháng 3 năm 2027.")
DAN_SO = ("QUỐC HỘI\nLuật số: 113/2025/QH15\nLUẬT\nDÂN SỐ\nĐiều 29. Sửa đổi, bổ sung một số điều của các luật có liên quan\n"
          "1. Sửa đổi, bổ sung khoản 1 Điều 139 của Bộ luật Lao động số 49/2019/QH14 như sau:\n"
          "“1. Lao động nữ được nghỉ thai sản 06 tháng; sinh con thứ hai được nghỉ 07 tháng.”.\n"
          "Điều 30. Hiệu lực thi hành\nLuật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2026.")


def _corpus(*items) -> Corpus:
    c = Corpus()
    for doc, text in items:
        c.add_document(doc, text)
    c.build_graph()
    return c


def test_container_amendment_and_typo_so_hieu():
    blld = _doc("45/2019/QH14", "Bộ luật Lao động", DocType.BO_LUAT, date(2019, 11, 20), date(2021, 1, 1))
    sua = _doc("52/2026/QH16", "Luật sửa đổi, bổ sung một số điều của Bộ luật Lao động", issued=date(2026, 11, 21),
               eff=date(2027, 3, 1), extra={"amends": ["45/2019/QH14"]})
    ds = _doc("113/2025/QH15", "Luật Dân số", issued=date(2025, 12, 10), eff=date(2026, 7, 1),
              extra={"amends": ["45/2019/QH14"]})
    c = _corpus((blld, BLLD), (sua, SUA_BLLD), (ds, DAN_SO))
    amend = {(e.src, e.dst) for e in c.edges if e.type == EdgeType.SUA_DOI_BO_SUNG}
    assert ("52/2026/QH16:D1:K1", "45/2019/QH14:D112") not in amend  # khối chứa không sửa cả Điều
    assert ("52/2026/QH16:D1:K1:a", "45/2019/QH14:D112:K1:g") in amend
    assert ("52/2026/QH16:D1:K1:b", "45/2019/QH14:D112:K3") in amend
    assert ("113/2025/QH15:D29:K1", "45/2019/QH14:D139:K1") in amend  # 49/2019 -> 45/2019
    k1 = [x.text for x in c.chunks_for_provision("45/2019/QH14:D112:K1", date(2027, 3, 2))]
    assert len(k1) == 1 and "g) Ngày Văn hóa Việt Nam" in k1[0] and "a) Tết Dương lịch" in k1[0]
    assert [x.text for x in c.chunks_for_provision("45/2019/QH14:D112:K2", date(2027, 3, 2))] == [
        "2. Lao động là người nước ngoài được nghỉ thêm."]
    (k139,) = c.chunks_for_provision("45/2019/QH14:D139:K1", date(2026, 12, 16))
    assert "07 tháng" in k139.text


def test_passive_amendment_title_without_colon_and_pre_effective_amendment():
    old = ("QUỐC HỘI\nLuật số: 04/2007/QH12\nLUẬT\nTHUẾ THU NHẬP CÁ NHÂN\nĐiều 19. Giảm trừ gia cảnh\n"
           "1. Mức giảm trừ là 4 triệu đồng/tháng.\n2. Khác.")
    sua_old = ("QUỐC HỘI\nLuật số: 26/2012/QH13\nLUẬT\nSỬA ĐỔI THUẾ THU NHẬP CÁ NHÂN\n"
               "Điều 1. Sửa đổi, bổ sung một số điều của Luật Thuế thu nhập cá nhân:\n"
               "1. Khoản 1 Điều 19 được sửa đổi, bổ sung như sau:\n\"1. Mức giảm trừ là 9 triệu đồng/tháng.\"\n"
               "Điều 2. Hiệu lực\nLuật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2013.")
    new = ("QUỐC HỘI\nLuật số: 109/2025/QH15\nLUẬT\nTHUẾ THU NHẬP CÁ NHÂN\nĐiều 7. Thu nhập được miễn\n"
           "1. Doanh thu từ 500 triệu đồng trở xuống không phải nộp thuế.\n2. Khác.")
    sua_new = ("QUỐC HỘI\nLuật số: 09/2026/QH16\nLUẬT\nSỬA ĐỔI CÁC LUẬT THUẾ\n"
               "Điều 1. Sửa đổi, bổ sung khoản 1 Điều 7 của Luật Thuế thu nhập cá nhân\n"
               "“1. Doanh thu từ mức quy định của Chính phủ trở xuống không phải nộp thuế.”.\n"
               "Điều 2. Sửa đổi, bổ sung khoản 1 Điều 7 của Luật Thuế giá trị gia tăng\n“1. Khác.”.")
    t = "Luật Thuế thu nhập cá nhân"
    c = _corpus(
        (_doc("04/2007/QH12", t, issued=date(2007, 11, 21), eff=date(2009, 1, 1)), old),
        (_doc("26/2012/QH13", "Luật sửa đổi Luật Thuế TNCN", issued=date(2012, 11, 22), eff=date(2013, 7, 1),
              extra={"amends": ["04/2007/QH12"]}), sua_old),
        (_doc("109/2025/QH15", t, issued=date(2025, 12, 10), eff=date(2026, 7, 1)), new),
        (_doc("09/2026/QH16", "Luật sửa đổi các luật thuế", issued=date(2026, 4, 24), eff=date(2026, 4, 24),
              extra={"amends": ["109/2025/QH15"]}), sua_new),
    )
    amend = {(e.src, e.dst) for e in c.edges if e.type == EdgeType.SUA_DOI_BO_SUNG}
    assert ("26/2012/QH13:D1:K1", "04/2007/QH12:D19:K1") in amend
    assert ("09/2026/QH16:D1", "109/2025/QH15:D7:K1") in amend
    # Luật Thuế GTGT không có trong corpus: cạnh trỏ tới id giữ chỗ, không rơi về văn bản khác
    assert {dst for src, dst in amend if src == "09/2026/QH16:D2"} == {"ext/Luật Thuế giá trị gia tăng:D7:K1"}
    assert [x.text for x in c.chunks_for_provision("04/2007/QH12:D19:K1", date(2014, 1, 1))] == [
        "1. Mức giảm trừ là 9 triệu đồng/tháng."]
    # Sửa trước khi luật gốc có hiệu lực: bản gốc không bao giờ áp dụng, không có hai phiên bản song song.
    at = [x for x in c.chunks_for_provision("109/2025/QH15:D7:K1", date(2026, 12, 16))]
    assert len(at) == 1 and "mức quy định của Chính phủ" in at[0].text and at[0].valid_from == date(2026, 7, 1)


def test_tiet_amendment_is_uncertain_and_partial_repeal_of_annex_is_not_whole_doc():
    tt = ("BỘ TÀI CHÍNH\nSố: 111/2013/TT-BTC\nTHÔNG TƯ\nHướng dẫn\nĐiều 25. Khấu trừ thuế\n1. Khấu trừ thuế:\n"
          "b) Khấu trừ đối với bảo hiểm:\nb.4) Nội dung cũ.\nc) Đại lý: nội dung cũ.")
    sua = ("BỘ TÀI CHÍNH\nSố: 92/2015/TT-BTC\nTHÔNG TƯ\nHướng dẫn sửa đổi\n"
           "Điều 20. Sửa đổi, bổ sung Điều 25 Thông tư số 111/2013/TT-BTC như sau:\n"
           "1. Sửa đổi, bổ sung tiết b.4 điểm b khoản 1 Điều 25\n“b.4) Nội dung mới b4.”\n"
           "2. Sửa đổi, bổ sung điểm c khoản 1 Điều 25\n“c) Đại lý: nội dung mới.”\n"
           "3. Bãi bỏ quy định về lệ phí tại Phụ lục số 01 ban hành kèm theo Luật Phí và lệ phí số 97/2015/QH13.\n"
           "Điều 21. Hiệu lực\nThông tư này có hiệu lực thi hành từ ngày 30 tháng 7 năm 2015.")
    c = _corpus((_doc("111/2013/TT-BTC", "Thông tư 111", DocType.THONG_TU, date(2013, 8, 15), date(2013, 10, 1)), tt),
                (_doc("92/2015/TT-BTC", "Thông tư 92", DocType.THONG_TU, date(2015, 6, 15), date(2015, 7, 30)), sua))
    amend = {(e.src, e.dst, e.method) for e in c.edges if e.type == EdgeType.SUA_DOI_BO_SUNG}
    assert amend == {("92/2015/TT-BTC:D20:K2", "111/2013/TT-BTC:D25:K1:c", "regex"),
                     ("92/2015/TT-BTC:D20:K3", "97/2015/QH13:PL1", "amend_appendix")}
    assert ("92/2015/TT-BTC:D20:K1", "111/2013/TT-BTC:D25:K1:b") in {(e.src, e.dst) for e in c.uncertain_edges}
    assert not [e for e in c.edges if e.type == EdgeType.BAI_BO and e.dst == "97/2015/QH13"]
    text = " ".join(x.text for x in c.chunks_for_provision("111/2013/TT-BTC:D25", date(2016, 1, 1)))
    assert "c) Đại lý: nội dung mới." in text and "b.4) Nội dung cũ." in text
    assert "Sửa đổi, bổ sung" not in text  # câu dẫn không lọt vào nội dung sau sửa đổi


def test_resolve_doc_prefers_amends_then_older_doc():
    c = Corpus()
    t = "Luật Thuế thu nhập cá nhân"
    c.docs["04/2007/QH12"] = _doc("04/2007/QH12", t, issued=date(2007, 11, 21))
    c.docs["109/2025/QH15"] = _doc("109/2025/QH15", t, issued=date(2025, 12, 10))
    assert c.resolve_doc(t, None) == "109/2025/QH15"  # mặc định: văn bản mới nhất
    assert c.resolve_doc(t, None, before=date(2013, 6, 27)) == "04/2007/QH12"
    assert c.resolve_doc(t, None, prefer=["04/2007/QH12"], before=date(2026, 1, 1)) == "04/2007/QH12"
