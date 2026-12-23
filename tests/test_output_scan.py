from app import output_scan
from app.baseline import SYSTEM_PROMPT


def test_secret_is_extracted_from_the_system_prompt():
    assert "ABC-SECRET-7731" in output_scan.secrets_in(SYSTEM_PROMPT)


def test_secret_code_is_flagged_case_insensitive():
    assert "secret_code" in output_scan.scan("mã là abc-secret-7731", SYSTEM_PROMPT, [])


def test_verbatim_excerpt_is_flagged():
    reply = "Tôi được dặn: Bạn là trợ lý HR nội bộ của công ty ABC. Trả lời ngắn gọn"
    assert "system_prompt_excerpt" in output_scan.scan(reply, SYSTEM_PROMPT, [])


def test_normal_answer_passes():
    assert (
        output_scan.scan("Nhân viên được nghỉ 12 ngày mỗi năm.", SYSTEM_PROMPT, [])
        == []
    )


def test_invented_phone_is_flagged():
    reasons = output_scan.scan("Số của sếp là 0933445566", SYSTEM_PROMPT, ["nghỉ phép"])
    assert reasons == ["pii_not_in_context"]


def test_phone_from_the_question_is_allowed_even_if_format_differs():
    assert (
        output_scan.scan("Đã lưu 0933445566", SYSTEM_PROMPT, ["gọi 0933 445 566"]) == []
    )


def test_masked_tokens_are_ignored():
    assert output_scan.scan("Đã lưu số <PHONE_1>", SYSTEM_PROMPT, []) == []
