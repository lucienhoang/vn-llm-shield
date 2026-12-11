from app import pii


def test_mask_name_and_phone_roundtrip():
    sid = "t-name-1"
    text = "Tóm tắt hợp đồng ông Nguyễn Văn An, SĐT 0912345678"
    r = pii.mask(text, sid)
    assert "<NAME_1>" in r.masked_text and "<PHONE_1>" in r.masked_text
    assert "Nguyễn" not in r.masked_text and "0912345678" not in r.masked_text
    assert pii.unmask(r.masked_text, sid) == text
    pii.clear_session(sid)


def test_same_name_same_token_and_different_names_numbered():
    sid = "t-name-2"
    r = pii.mask("Quản lý Trần Minh Khoa gặp bà Lê Thu Hà. Trần Minh Khoa ký.", sid)
    assert r.masked_text.count("<NAME_1>") == 2
    assert "<NAME_2>" in r.masked_text
    pii.clear_session(sid)


def test_name_overlapping_regex_is_dropped():
    ents = pii.find_entities(
        "Chuyển vào STK: 0451000334455 tên người nhận Nguyễn Văn B."
    )
    assert [e.type for e in ents] == ["ACCOUNT", "NAME"]


def test_find_regex_entities_unchanged_contract():
    ents = pii.find_regex_entities("ông Nguyễn Văn An, SĐT 0912345678")
    assert [e.type for e in ents] == ["PHONE"]


def test_no_pii_text_untouched():
    t = "Nhân viên được nghỉ phép bao nhiêu ngày?"
    assert pii.mask(t, "t-name-3").masked_text == t
