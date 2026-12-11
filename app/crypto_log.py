"""Nhật ký hội thoại mã hóa AES-GCM (issue #12).

Mỗi dòng = base64(nonce(12) + ciphertext + tag(16)). Số thứ tự bản ghi là AAD,
nên đảo thứ tự hoặc xóa bản ghi giữa file sẽ làm giải mã thất bại.
Khóa lấy từ biến môi trường, KHÔNG tự sinh ngầm.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import threading
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_ENV = "LOG_ENCRYPTION_KEY"
PATH_ENV = "LOG_PATH"
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "logs" / "chat.log.enc"
NONCE_LEN, TAG_LEN = 12, 16

_lock = threading.Lock()

# path -> (kích thước file, số bản ghi) lần ghi gần nhất, để khỏi đọc lại cả file mỗi lần ghi.
_state: dict[Path, tuple[int, int]] = {}


def _next_index(path: Path) -> int:
    size = path.stat().st_size if path.exists() else 0
    cached = _state.get(path)
    if cached and cached[0] == size:  # file chưa bị ai đụng tới: tin số đã nhớ
        return cached[1]
    return len(_read_lines(path))  # lần đầu, hoặc file bị sửa ngoài: đếm lại


class LogKeyError(RuntimeError):
    """Thiếu khóa hoặc khóa sai định dạng."""


class LogTamperedError(Exception):
    """Log bị sửa, bị xóa/đảo bản ghi, hoặc giải mã bằng sai khóa."""


def log_path() -> Path:
    return Path(os.environ.get(PATH_ENV) or DEFAULT_PATH)


def _get_key() -> bytes:
    raw = os.environ.get(KEY_ENV, "").strip()
    if not raw:
        raise LogKeyError(f"Thiếu biến môi trường {KEY_ENV} (xem .env.example)")
    try:
        key = base64.urlsafe_b64decode(raw)
    except (binascii.Error, ValueError) as e:
        raise LogKeyError(f"{KEY_ENV} không phải base64 hợp lệ") from e
    if len(key) != 32:
        raise LogKeyError(f"{KEY_ENV} phải giải mã ra đúng 32 byte, hiện {len(key)}")
    return key


def _aad(index: int) -> bytes:
    return index.to_bytes(8, "big")


def _read_lines(path: Path) -> list[bytes]:
    if not path.exists():
        return []
    return [ln for ln in path.read_bytes().splitlines() if ln.strip()]


def write(record: dict) -> None:
    key = _get_key()  # báo lỗi trước khi đụng tới file
    data = json.dumps(record, ensure_ascii=False, default=str).encode("utf-8")
    path = log_path()
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        index = _next_index(path)
        nonce = os.urandom(NONCE_LEN)
        ct = AESGCM(key).encrypt(nonce, data, _aad(index))
        with path.open("ab") as f:
            f.write(base64.b64encode(nonce + ct) + b"\n")
        _state[path] = (path.stat().st_size, index + 1)


def read_all() -> list[dict]:
    key = _get_key()
    aes = AESGCM(key)
    records: list[dict] = []
    with _lock:
        lines = _read_lines(log_path())
    for index, line in enumerate(lines):
        try:
            blob = base64.b64decode(line, validate=True)
            if len(blob) < NONCE_LEN + TAG_LEN:
                raise ValueError("bản ghi quá ngắn")
            plain = aes.decrypt(blob[:NONCE_LEN], blob[NONCE_LEN:], _aad(index))
            records.append(json.loads(plain.decode("utf-8")))
        except (InvalidTag, ValueError, binascii.Error) as e:
            raise LogTamperedError(
                f"Bản ghi #{index} không giải mã được (bị sửa hoặc sai khóa)"
            ) from e
    return records
