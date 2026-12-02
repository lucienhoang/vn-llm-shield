import base64
import os
from pathlib import Path

import pytest

from app import crypto_log
from app.crypto_log import LogTamperedError


def _log_path() -> Path:
    return Path(os.environ["LOG_PATH"])


def _write_n(n: int) -> None:
    for i in range(n):
        crypto_log.write({"i": i, "text": "Nguyễn Văn A"})


def test_roundtrip_and_order():
    _write_n(3)
    assert crypto_log.read_all() == [{"i": i, "text": "Nguyễn Văn A"} for i in range(3)]


def test_empty_log():
    assert crypto_log.read_all() == []


def test_plaintext_not_on_disk():
    crypto_log.write({"secret": "0912345678"})
    assert b"0912345678" not in _log_path().read_bytes()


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


def test_spliced_record_from_other_log_detected(tmp_path, monkeypatch):
    _write_n(2)
    main = _log_path().read_bytes().splitlines(keepends=True)

    other = tmp_path / "other.log.enc"
    monkeypatch.setenv("LOG_PATH", str(other))
    crypto_log.write({"i": "a"})
    crypto_log.write({"i": "forged"})
    forged = other.read_bytes().splitlines(keepends=True)[1]

    monkeypatch.setenv("LOG_PATH", str(main_path := tmp_path / "chat.log.enc"))
    main_path.write_bytes(main[0] + forged)  # same key, same seq, different chain
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_wrong_key_detected(monkeypatch):
    _write_n(1)
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    with pytest.raises(LogTamperedError):
        crypto_log.read_all()


def test_write_after_external_change_rescans():
    _write_n(2)
    lines = _log_path().read_bytes().splitlines(keepends=True)
    _log_path().write_bytes(lines[0])  # truncated by someone else -> cache is stale
    crypto_log.write({"i": "next"})
    assert crypto_log.read_all() == [{"i": 0, "text": "Nguyễn Văn A"}, {"i": "next"}]


def test_refuses_to_append_to_partial_line():
    _write_n(1)
    with _log_path().open("ab") as f:
        f.write(b"abc")
    with pytest.raises(LogTamperedError):
        crypto_log.write({"i": 1})


@pytest.mark.parametrize("key", ["", "not base64!!", base64.urlsafe_b64encode(b"short").decode()])
def test_bad_key_rejected(monkeypatch, key):
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", key)
    with pytest.raises(RuntimeError):
        crypto_log.write({"x": 1})
