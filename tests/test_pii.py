"""Che PII trong câu hỏi trước khi gửi LLM (apps/api/pii.mask_for_llm)."""
import pytest

from apps.api.pii import mask_for_llm, mask_pii


@pytest.mark.parametrize("text, expected, kinds", [
    ("Số CCCD của tôi là 079095001234", "Số CCCD của tôi là [ID_NUMBER]", {"id": 1}),
    ("căn cước 0790 9500 1234 bị mất", "căn cước [ID_NUMBER] bị mất", {"id": 1}),
    ("CMND 123456789 hết hạn thì sao?", "CMND [ID_NUMBER] hết hạn thì sao?", {"id": 1}),
    ("gọi 0912 345 678 hoặc +84 912345678", "gọi [PHONE] hoặc [PHONE]", {"phone": 2}),
    ("0912.345.678 gọi tôi", "[PHONE] gọi tôi", {"phone": 1}),
    ("email nguyen.van.a@gmail.com", "email [EMAIL]", {"email": 1}),
    ("STK 0071000123456 Vietcombank bị khóa", "STK [BANK_ACCOUNT] Vietcombank bị khóa", {"bank": 1}),
    ("số tài khoản: 1234 5678 9012", "số tài khoản: [BANK_ACCOUNT]", {"bank": 1}),
    ("My bank account number is 19036789012345", "My bank account number is [BANK_ACCOUNT]", {"bank": 1}),
    ("thẻ 4111 1111 1111 1111 bị trừ tiền", "thẻ [BANK_ACCOUNT] bị trừ tiền", {"bank": 1}),
])
def test_masks_personal_numbers(text, expected, kinds):
    assert mask_for_llm(text) == (expected, kinds)


@pytest.mark.parametrize("text", [
    "Theo Điều 35 Bộ luật Lao động 45/2019/QH14, người lao động phải báo trước bao nhiêu ngày?",
    "Nghị định 145/2020/NĐ-CP quy định lương 10.000.000 đồng năm 2024 thế nào?",
    "Phạt 500000000 đồng có đúng không? Khoản 2 Điều 5, mức 5.000.000-10.000.000 đồng",
    "Mức phạt 5000000-10000000 đồng; lương 15000000 đồng/tháng",
    "Luật số 91/2015/QH13 ngày 24/11/2015, các năm 2019 2020 2021",
    "Thông tư 10/2020/TT-BLĐTBXH hướng dẫn Điều 12 khoản 3",
])
def test_keeps_legal_references_and_amounts(text):
    assert mask_for_llm(text) == (text, {})


def test_log_masking_unchanged():
    assert mask_pii("a@b.vn 079095001234 0912345678") == "[email] [cccd] [sđt]"


def test_rebuilt_history_is_masked():
    from apps.api.routes.chat import rebuild_state

    rows = [{"role": "user", "content": "CCCD 079095001234 của tôi", "payload": None},
            {"role": "assistant", "content": "Trả lời", "payload": {"citations": []}}]
    state = rebuild_state("c", rows, None)
    assert "079095001234" not in state.to_json() and "[ID_NUMBER]" in state.to_json()
