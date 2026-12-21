"""Theo dõi điều khoản: chỉ báo thay đổi xảy ra SAU khi bắt đầu theo dõi."""
from datetime import date, datetime

from apps.api.routes.watches import provision_fingerprint, provision_info

AMENDED = "01/2090/QH99:D2:K1"      # bị sửa đổi bởi 02/2094/QH99 (hiệu lực 01/7/2094)
UNCHANGED = "45/2019/QH14:D35:K1"


def test_existing_amendment_is_not_a_change_for_new_watch(corpus):
    cit, changed, fp = provision_info(corpus, AMENDED)
    assert "Điều 2" in cit and not changed
    # Theo dõi tạo bây giờ: dấu vân tay lúc tạo = hiện tại -> chưa đổi (trước đây mọi chunk có '@' bị coi là đổi).
    assert provision_info(corpus, AMENDED, baseline=fp)[1] is False


def test_change_after_watch_is_reported(corpus):
    _, _, fp_now = provision_info(corpus, AMENDED)
    # Dấu vân tay lúc tạo theo dõi khác trạng thái hiện tại: có phiên bản mới sau khi theo dõi.
    base = [c for c in corpus.chunks.values() if c.provision_id == AMENDED and "@" not in c.chunk_id]
    old_fp = provision_fingerprint(base)
    assert old_fp != fp_now
    assert provision_info(corpus, AMENDED, baseline=old_fp)[1] is True


def test_legacy_watch_compares_dates(corpus):
    # Theo dõi cũ (chưa có dấu vân tay): so ngày thay đổi với ngày tạo.
    assert provision_info(corpus, AMENDED, since=datetime(2026, 12, 1))[1] is True     # sửa đổi hiệu lực 2094
    assert provision_info(corpus, AMENDED, since=date(2095, 1, 1))[1] is False          # đã có trước khi theo dõi
    assert provision_info(corpus, UNCHANGED, since=date(2000, 1, 1))[1] is False


def test_unknown_provision(corpus):
    assert provision_info(corpus, "99/9999/QH99:D1:K1") is None


def test_fingerprint_ignores_text():
    from dataclasses import replace

    from core.models import Chunk

    c = Chunk(chunk_id="x:D1:K1", provision_id="x:D1:K1", doc_id="x", dieu_id="x:D1", text="a", breadcrumb="b",
              citation="c")
    assert provision_fingerprint([c]) == provision_fingerprint([replace(c, text="a (sửa lỗi OCR)")])
    assert provision_fingerprint([c]) != provision_fingerprint([replace(c, valid_to=date(2030, 1, 1))])
