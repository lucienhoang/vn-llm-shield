import base64
import os

import pytest

from app import crypto_log
from app.crypto_log import LogKeyError, LogTamperedError


def _lines():
    return crypto_log.log_path().read_bytes().splitlines()


def _save(lines):
    crypto_log.log_path().write_bytes(b"\n".join(lines) + b"\n")


def test_roundtrip_vietnamese():
    recs = [{"q": "Lương của <NAME_1> là gì?", "n": 1}, {"q": "xin chào", "n": 2}]
    for r in recs:
        crypto_log.write(r)
    assert crypto_log.read_all() == recs


def test_empty_log_returns_empty_list():
    assert crypto_log.read_all() == []


def test_file_has_no_plaintext():
    crypto_log.write({"secret": "ABC-SECRET-7731", "q": "Nguyễn Văn An"})
    raw = crypto_log.log_path().read_bytes()
    assert b"ABC-SECRET" not in raw and b"Nguy" not in raw


def test_same_record_gives_different_ciphertext():
    crypto_log.write({"a": 1})
    crypto_log.write({"a": 1})
    l = _lines()
    assert l[0] != l[1]


def test_missing_key_raises(monkeypatch):
    monkeypatch.delenv("LOG_ENCRYPTION_KEY")
    with pytest.raises(LogKeyError):
        crypto_log.write({"a": 1})
    with pytest.raises(LogKeyError):
        crypto_log.read_all()


def test_bad_key_length_raises(monkeypatch):
    monkeypatch.setenv(
        "LOG_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"short").decode()
    )
    with pytest.raises(LogKeyError):
        crypto_log.write({"a": 1})


def test_wrong_key_raises(monkeypatch):
    crypto_log.write({"a": 1})
    monkeypatch.setenv(
        "LOG_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode()
    )
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_flipped_byte_detected():
    crypto_log.write({"a": 1})
    blob = bytearray(base64.b64decode(_lines()[0]))
    blob[-1] ^= 0x01
    _save([base64.b64encode(bytes(blob))])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_swapped_records_detected():
    for i in range(3):
        crypto_log.write({"i": i})
    l = _lines()
    _save([l[1], l[0], l[2]])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_deleted_middle_record_detected():
    for i in range(3):
        crypto_log.write({"i": i})
    l = _lines()
    _save([l[0], l[2]])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_garbage_line_detected():
    crypto_log.write({"a": 1})
    _save(_lines() + [b"khong-phai-base64!!!"])
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()
