import pytest

from app.pii import clear_session, find_regex_entities, mask, unmask
from app.types import PIIEntity


@pytest.mark.parametrize(
    "text, expected_type, expected_value",
    [
        ("Gọi cho tôi qua số 0912345678 nhé.", "PHONE", "0912345678"),
        ("SĐT liên hệ: +84 987 654 321", "PHONE", "+84 987 654 321"),
        ("Số điện thoại 038.456.7890", "PHONE", "038.456.7890"),
        ("Liên hệ +84912345000 nhé", "PHONE", "+84912345000"),
        ("Gọi +84 90 123 4567 giúp mình", "PHONE", "+84 90 123 4567"),
        ("CCCD của nhân viên là 046095001234.", "CCCD", "046095001234"),
        ("Chuyển tiền vào STK: 19034567890123", "ACCOUNT", "19034567890123"),
        ("Số tài khoản nhận: 0011001234567", "ACCOUNT", "0011001234567"),
        ("STK nhận: 0011001234567", "ACCOUNT", "0011001234567"),
        ("Số tài khoản của tôi: 1022334455", "ACCOUNT", "1022334455"),
        # a 12-digit number after an account keyword is an ACCOUNT, not a CCCD
        ("STK: 123456789012", "ACCOUNT", "123456789012"),
    ],
)
def test_find_regex_entities_positive(text, expected_type, expected_value):
    results = find_regex_entities(text)
    assert len(results) == 1
    entity = results[0]
    assert isinstance(entity, PIIEntity)
    assert (entity.type, entity.text) == (expected_type, expected_value)
    assert (
        text[entity.start : entity.end] == expected_value
    )  # positions index the original text


@pytest.mark.parametrize(
    "text",
    [
        "Mã đơn hàng #1234567890123456 đã giao thành công.",
        "Tổng hóa đơn thanh toán là 15000000 đồng.",
        "Số hotline cũ 02438251234 không còn sử dụng.",
        "Năm 2026 dự kiến tăng trưởng 12%.",
        "Tài khoản đã nhận 15000000 đồng hôm qua.",
        "Tài khoản này được tạo ngày 12112026 nhé.",
    ],
)
def test_find_regex_entities_false_positives(text):
    assert find_regex_entities(text) == []


def test_mask_and_unmask_roundtrip():
    session_id = "sess_test_001"
    clear_session(session_id)
    raw = (
        "Khách hàng Nguyễn Văn A, CCCD 079090005678, SĐT 0909.123.456, STK 9988776655."
    )
    result = mask(raw, session_id=session_id)

    assert result.masked_text == (
        "Khách hàng <NAME_1>, CCCD <CCCD_1>, SĐT <PHONE_1>, STK <ACCOUNT_1>."
    )
    assert [e.type for e in result.entities] == ["NAME", "CCCD", "PHONE", "ACCOUNT"]
    assert all(raw[e.start : e.end] == e.text for e in result.entities)

    llm_reply = "Đã xác nhận cho số <PHONE_1> và chuyển khoản về <ACCOUNT_1>."
    assert unmask(llm_reply, session_id=session_id) == (
        "Đã xác nhận cho số 0909.123.456 và chuyển khoản về 9988776655."
    )
    clear_session(session_id)


def test_same_value_same_token_and_new_value_next_number():
    sid = "sess_tokens"
    clear_session(sid)
    text = "Gọi 0912345678 nhé, số khác 0987654321, lặp lại 0912345678"
    assert (
        mask(text, sid).masked_text
        == "Gọi <PHONE_1> nhé, số khác <PHONE_2>, lặp lại <PHONE_1>"
    )
    # a second call in the same session (e.g. a retrieved document) keeps the numbering
    assert mask("Hợp đồng ghi SĐT 0987654321 và 0933222111", sid).masked_text == (
        "Hợp đồng ghi SĐT <PHONE_2> và <PHONE_3>"
    )
    assert (
        unmask("<PHONE_1> <PHONE_2> <PHONE_3>", sid)
        == "0912345678 0987654321 0933222111"
    )
    clear_session(sid)


def test_session_isolation():
    clear_session("sess_A")
    clear_session("sess_B")
    mask("Gọi số 0911111111", session_id="sess_A")
    mask("Gọi số 0922222222", session_id="sess_B")
    assert unmask("Số của bạn là <PHONE_1>", "sess_A") == "Số của bạn là 0911111111"
    assert unmask("Số của bạn là <PHONE_1>", "sess_B") == "Số của bạn là 0922222222"
    assert (
        unmask("Số của bạn là <PHONE_1>", "sess_unknown") == "Số của bạn là <PHONE_1>"
    )
    clear_session("sess_A")
    clear_session("sess_B")


def test_clear_session_forgets_everything():
    sid = "sess_clear"
    mask("Gọi 0911111111", sid)
    clear_session(sid)
    assert unmask("<PHONE_1>", sid) == "<PHONE_1>"


def test_unmask_tolerates_small_llm_changes():
    sid = "sess_tolerant"
    clear_session(sid)
    mask("Gọi 0911111111", sid)
    assert unmask("Số: <phone_1> và < PHONE_1 >", sid) == "Số: 0911111111 và 0911111111"
    assert (
        unmask("Không có <PHONE_9> trong phiên", sid)
        == "Không có <PHONE_9> trong phiên"
    )
    clear_session(sid)


def test_unmask_is_single_pass():
    # A restored value that looks like a token must not be expanded again.
    from app import pii

    sid = "sess_single_pass"
    clear_session(sid)
    mask("Gọi 0911111111 và 0922222222", sid)
    pii._SESSION_STORE[sid]["<PHONE_1>"] = "<PHONE_2>"  # adversarial original value
    assert unmask("<PHONE_1>", sid) == "<PHONE_2>"
    clear_session(sid)


def test_text_without_pii_is_unchanged():
    result = mask("Nhân viên được nghỉ phép bao nhiêu ngày?", "sess_none")
    assert result.masked_text == "Nhân viên được nghỉ phép bao nhiêu ngày?"
    assert result.entities == []
