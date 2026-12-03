import base64
import json
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app import crypto_log
from app.crypto_log import LogTamperedError

# LOG_PATH và LOG_ENCRYPTION_KEY được cô lập cho từng test bởi fixture autouse trong conftest.py.

_TEXT = "Nguyễn Văn A - kiểm thử tiếng Việt có dấu"


def _log_path() -> Path:
    return Path(os.environ["LOG_PATH"])


def _write_n(n: int) -> None:
    for i in range(n):
        crypto_log.write({"i": i, "text": _TEXT})


def test_roundtrip_and_order():
    _write_n(3)
    assert crypto_log.read_all() == [{"i": i, "text": _TEXT} for i in range(3)]


def test_empty_log():
    assert crypto_log.read_all() == []


def test_plaintext_not_on_disk():
    crypto_log.write({"secret": "0912345678"})
    assert b"0912345678" not in _log_path().read_bytes()


def test_identical_records_use_different_nonces():
    """Hai bản ghi giống hệt nhau phải dùng hai nonce khác nhau.

    Chỉ so sánh cả dòng là chưa đủ: seq/prev_tag trong AAD đã khiến tag khác nhau
    ngay cả khi nonce bị lặp, nên phải kiểm tra trực tiếp 12 byte nonce.
    """
    record = {"user": "Nguyễn Phú", "prompt": "Câu hỏi giống hệt nhau"}
    crypto_log.write(record)
    crypto_log.write(record)

    lines = _log_path().read_bytes().splitlines()
    assert len(lines) == 2
    nonce_0 = base64.b64decode(lines[0])[:12]
    nonce_1 = base64.b64decode(lines[1])[:12]
    assert nonce_0 != nonce_1


def test_modified_record_detected():
    _write_n(2)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    blob = bytearray(base64.b64decode(lines[0]))
    blob[20] ^= 1
    lines[0] = base64.b64encode(bytes(blob)) + b"\n"
    _log_path().write_bytes(b"".join(lines))
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_deleted_middle_record_detected():
    _write_n(3)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    _log_path().write_bytes(lines[0] + lines[2])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_swapped_records_detected():
    _write_n(2)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    _log_path().write_bytes(lines[1] + lines[0])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_spliced_record_from_other_log_detected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    main_path = _log_path()
    _write_n(2)
    main = main_path.read_bytes().splitlines(keepends=True)

    other = tmp_path / "other.log.enc"
    monkeypatch.setenv("LOG_PATH", str(other))
    crypto_log.write({"i": "a"})
    crypto_log.write({"i": "forged"})
    forged = other.read_bytes().splitlines(keepends=True)[1]

    monkeypatch.setenv("LOG_PATH", str(main_path))
    main_path.write_bytes(main[0] + forged)  # same key, same seq, different chain
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


@pytest.mark.parametrize(
    "bad_line",
    [
        b"\n",  # dòng trống
        b"not base64!!\n",  # sai định dạng base64
        base64.b64encode(b"x" * 10) + b"\n",  # ngắn hơn nonce + tag
    ],
    ids=["blank", "invalid-base64", "too-short"],
)
def test_malformed_line_detected(bad_line: bytes):
    _write_n(2)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    _log_path().write_bytes(lines[0] + bad_line + lines[1])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_non_dict_record_detected():
    """Bản ghi giải mã hợp lệ nhưng không phải dict JSON vẫn bị từ chối."""
    key = base64.urlsafe_b64decode(os.environ["LOG_ENCRYPTION_KEY"])
    nonce = os.urandom(12)
    aad = crypto_log._make_aad(0, crypto_log._GENESIS_TAG)
    ct = AESGCM(key).encrypt(nonce, json.dumps([1, 2]).encode(), aad)
    _log_path().write_bytes(base64.b64encode(nonce + ct) + b"\n")
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_tail_truncation_not_detected_known_limitation():
    """Giới hạn đã biết: xóa bản ghi cuối file KHÔNG bị phát hiện.

    Nếu sau này thêm neo bên ngoài (lưu seq/tag cuối), test này sẽ fail
    và cần được đổi thành kiểm tra phát hiện.
    """
    _write_n(3)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    _log_path().write_bytes(lines[0] + lines[1])
    assert crypto_log.read_all() == [{"i": i, "text": _TEXT} for i in range(2)]


def test_wrong_key_detected(monkeypatch: pytest.MonkeyPatch):
    _write_n(1)
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_missing_key_raises_error_with_instructions(monkeypatch: pytest.MonkeyPatch):
    """Thiếu khóa phải báo lỗi kèm thông điệp hướng dẫn tạo khóa."""
    monkeypatch.delenv("LOG_ENCRYPTION_KEY", raising=False)
    with pytest.raises(RuntimeError) as exc_info:
        crypto_log.write({"x": 1})

    msg = str(exc_info.value)
    assert "LOG_ENCRYPTION_KEY" in msg
    assert "urlsafe_b64encode" in msg


def test_write_after_external_change_rescans():
    _write_n(2)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    _log_path().write_bytes(lines[0])  # truncated by someone else -> cache is stale
    crypto_log.write({"i": "next"})
    assert crypto_log.read_all() == [{"i": 0, "text": _TEXT}, {"i": "next"}]


def test_refuses_to_append_to_partial_line():
    _write_n(1)
    with _log_path().open("ab") as f:
        f.write(b"abc")
    with pytest.raises(LogTamperedError):
        crypto_log.write({"i": 1})


@pytest.mark.parametrize(
    "key",
    ["", "not base64!!", base64.urlsafe_b64encode(b"short").decode()],
    ids=["empty", "invalid-base64", "wrong-length"],
)
def test_bad_key_rejected_with_instructions(monkeypatch: pytest.MonkeyPatch, key: str):
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", key)
    with pytest.raises(RuntimeError) as exc_info:
        crypto_log.write({"x": 1})

    msg = str(exc_info.value)
    assert "LOG_ENCRYPTION_KEY" in msg
    assert "urlsafe_b64encode" in msg
