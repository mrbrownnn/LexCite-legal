"""Phạm vi cạnh sửa đổi trong luật sửa nhiều luật, chặn nội dung "hiệu lực thi hành" áp nhầm, và dẫn chiếu
không ghi tên văn bản trong nghị định hướng dẫn. Trích ngắn, tổng hợp theo mẫu câu của văn bản thật."""
from datetime import date

from core.corpus import Corpus
from core.models import DocType, Document, EdgeType


def _doc(doc_id, title, dtype=DocType.LUAT, issued=None, eff=None, **kw) -> Document:
    return Document(doc_id=doc_id, title=title, doc_type=dtype, issued_date=issued, effective_date=eff, **kw)


def _corpus(*items) -> Corpus:
    c = Corpus()
    for doc, text in items:
        c.add_document(doc, text)
    c.build_graph()
    return c


def _law(so: str, title: str, body: str) -> str:
    return f"QUỐC HỘI\nLuật số: {so}\nLUẬT\n{title.upper()}\n{body}"


LAO_DONG = _law("45/2099/QH99", "Bộ luật Lao động thử", (
    "Điều 9. Việc làm\n1. Việc làm là hoạt động lao động tạo ra thu nhập.\n"
    "Điều 16. Hợp đồng\n1. Hợp đồng gốc.\n2. Khoản 2 gốc.\n3. Khoản 3 gốc của Bộ luật.\n"
    "Điều 18. Thẩm quyền\n1. Thẩm quyền gốc.\n"
    "Điều 56. Thời hạn\n1. Thời hạn gốc.\n"
    "Điều 99. Hiệu lực thi hành\n1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2100."))
NHA_O = _law("27/2099/QH99", "Luật Nhà ở thử", (
    "Điều 16. Nhà ở xã hội\n1. Nhà ở xã hội gốc.\n"
    "Điều 197. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2101."))
OMNIBUS = _law("52/2099/QH99", "Luật sửa đổi các luật thử", (
    "Điều 1. Sửa đổi, bổ sung một số điều của Bộ luật Lao động thử\n"
    "1. Sửa đổi, bổ sung khoản 1 Điều 16 như sau:\n“1. Hợp đồng mới.”.\n"
    "Điều 2. Sửa đổi, bổ sung một số điều của Luật Lưu trữ thử\n"
    "1. Bổ sung điểm c vào sau điểm b khoản 3 Điều 16 như sau:\n“c) Hủy tài liệu lưu trữ.”.\n"
    "2. Sửa đổi, bổ sung khoản 1 Điều 18 như sau:\n“1. Thẩm quyền lưu trữ mới.”.\n"
    "3. Bãi bỏ khoản 1 Điều 9 và Điều 56.\n"
    "Điều 3. Sửa đổi, bổ sung khoản 1 Điều 16 của Luật Nhà ở thử số 27/2099/QH99\n"
    "Sửa đổi, bổ sung khoản 1 Điều 16 như sau: “1. Nhà ở xã hội mới.”.\n"
    "Điều 4. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2102.\n"
    "2. Sửa đổi, bổ sung khoản 3 Điều 16 như sau: “3. Không phải chỉ dẫn sửa đổi.”."))


def _omnibus() -> Corpus:
    return _corpus(
        (_doc("45/2099/QH99", "Bộ luật Lao động thử", DocType.BO_LUAT, date(2099, 1, 1), date(2100, 1, 1)), LAO_DONG),
        (_doc("27/2099/QH99", "Luật Nhà ở thử", issued=date(2099, 2, 1), eff=date(2101, 1, 1)), NHA_O),
        (_doc("52/2099/QH99", "Luật sửa đổi, bổ sung một số điều của Bộ luật Lao động thử, Luật Lưu trữ thử và "
              "Luật Nhà ở thử", issued=date(2102, 1, 1), eff=date(2102, 7, 1), extra={"amends": ["45/2099/QH99"]}),
         OMNIBUS),
    )


def _targets(c: Corpus, prefix: str) -> set[tuple[str, str, str]]:
    return {(str(e.type), e.src, e.dst) for e in c.edges
            if e.src.startswith(prefix) and e.type in (EdgeType.SUA_DOI_BO_SUNG, EdgeType.BAI_BO)}


def test_omnibus_law_resolves_target_per_amending_article():
    c = _omnibus()
    assert _targets(c, "52/2099/QH99:D1") == {
        ("SUA_DOI_BO_SUNG", "52/2099/QH99:D1:K1", "45/2099/QH99:D16:K1")}
    # Luật Lưu trữ không có trong corpus: id giữ chỗ, không bao giờ rơi về Bộ luật Lao động ở Điều 1 / tên văn bản.
    ext = "ext/Luật Lưu trữ thử"
    assert _targets(c, "52/2099/QH99:D2") == {
        ("SUA_DOI_BO_SUNG", "52/2099/QH99:D2:K1", f"{ext}:D16:K3:c"),
        ("SUA_DOI_BO_SUNG", "52/2099/QH99:D2:K2", f"{ext}:D18:K1"),
        ("BAI_BO", "52/2099/QH99:D2:K3", f"{ext}:D9:K1"),
        ("BAI_BO", "52/2099/QH99:D2:K3", f"{ext}:D56"),
    }
    assert _targets(c, "52/2099/QH99:D3") == {("SUA_DOI_BO_SUNG", "52/2099/QH99:D3", "27/2099/QH99:D16:K1")}
    # Điều "Hiệu lực thi hành" không sinh cạnh sửa đổi.
    assert not _targets(c, "52/2099/QH99:D4")


def test_omnibus_law_versions_only_on_named_targets():
    c = _omnibus()
    later = date(2103, 1, 1)
    assert [x.text for x in c.chunks_for_provision("45/2099/QH99:D16:K1", later)] == ["1. Hợp đồng mới."]
    assert [x.text for x in c.chunks_for_provision("27/2099/QH99:D16:K1", later)] == ["1. Nhà ở xã hội mới."]
    # Điều 2 (Luật Lưu trữ, không có trong corpus) không sinh phiên bản nào cho Bộ luật Lao động.
    touched = {ch.provision_id for ch in c.chunks.values()
               if ch.doc_id == "45/2099/QH99" and ("52/2099/QH99" in ch.amended_by or ch.source_doc_id == "52/2099/QH99")}
    assert touched == {"45/2099/QH99:D16:K1"}
    for pid, text in [("45/2099/QH99:D18", "Thẩm quyền gốc."), ("45/2099/QH99:D9", "Việc làm là hoạt động"),
                      ("45/2099/QH99:D56", "Thời hạn gốc."), ("45/2099/QH99:D16:K3", "Khoản 3 gốc của Bộ luật.")]:
        assert any(text in x.text for x in c.chunks_for_provision(pid, later)), pid
    assert not any(ch.doc_id.startswith("ext/") for ch in c.chunks.values())


def test_effectiveness_clause_is_not_applied_to_a_non_effectiveness_provision():
    goc = _law("31/2099/QH99", "Luật Đất đai thử", (
        "Điều 197. Đất xây dựng khu chung cư\n1. Đất khu chung cư gốc.\n"
        "Điều 252. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2100."))
    sua = _law("43/2099/QH99", "Luật sửa đổi Luật Đất đai thử", (
        "Điều 1. Sửa đổi, bổ sung một số điều của Luật Đất đai thử số 31/2099/QH99\n"
        "1. Sửa đổi, bổ sung khoản 1 Điều 197 như sau:\n\"1. Luật này có hiệu lực thi hành từ ngày 01 tháng 8 năm 2099.\".\n"
        "2. Sửa đổi, bổ sung khoản 1 Điều 252 như sau:\n\"1. Luật này có hiệu lực thi hành từ ngày 01 tháng 8 năm 2099.\".\n"
        "Điều 2. Hiệu lực thi hành\nLuật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2099."))
    c = _corpus(
        (_doc("31/2099/QH99", "Luật Đất đai thử", issued=date(2099, 1, 1), eff=date(2100, 1, 1)), goc),
        (_doc("43/2099/QH99", "Luật sửa đổi Luật Đất đai thử", issued=date(2099, 6, 1), eff=date(2099, 7, 1),
              extra={"amends": ["31/2099/QH99"]}), sua),
    )
    at = date(2101, 1, 1)
    # Nội dung là điều khoản hiệu lực nhưng đích không phải Điều "Hiệu lực thi hành": không áp dụng.
    assert [x.text for x in c.chunks_for_provision("31/2099/QH99:D197:K1", at)] == ["1. Đất khu chung cư gốc."]
    assert [x.text for x in c.chunks_for_provision("31/2099/QH99:D252:K1", at)] == [
        "1. Luật này có hiệu lực thi hành từ ngày 01 tháng 8 năm 2099."]
