"""Encrypted append-only audit log using AES-256-GCM.

Mitigates T10 (log eavesdropping) and T11 (log tampering, reordering, and deletion).

File format: one record per line, ``base64(nonce 12B || ciphertext || tag 16B)``.
Each record is authenticated with AAD = ``_AAD_PREFIX || seq (8B) || prev_tag (16B)``:

- ``seq`` binds the record to its position -> detects deleting/reordering lines
  in the middle of the file.
- ``prev_tag`` chains it to the previous record's GCM tag -> detects splicing
  records from another log file that was encrypted with the same key.

Known limitation: deleting the *last* N records (tail truncation) or replacing the
whole file cannot be detected from the file alone. That needs an external anchor
(e.g. storing the latest record count/tag somewhere the attacker cannot write).
"""

import base64
import binascii
import functools
import json
import os
import threading
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv

# Nạp biến môi trường từ file .env (tương tự llm_client.py)
load_dotenv()

_NONCE_SIZE = 12  # 96-bit nonce chuẩn khuyến nghị cho AES-GCM
_TAG_SIZE = 16    # GCM auth tag 128-bit
_KEY_SIZE = 32    # 256-bit key
_AAD_PREFIX = b"vn-llm-shield/log/v1|"
_GENESIS_TAG = b"\x00" * _TAG_SIZE  # "tag trước đó" của bản ghi đầu tiên
_DEFAULT_LOG_PATH = "logs/chat.log.enc"
_KEY_GEN_CMD = (
    'python -c "import os, base64; '
    'print(base64.urlsafe_b64encode(os.urandom(32)).decode())"'
)

# Khóa đồng bộ đa luồng cho cả thao tác đọc/ghi file và trạng thái chuỗi bản ghi.
# Chỉ an toàn trong MỘT tiến trình: nhiều worker cùng ghi một file sẽ làm hỏng chuỗi seq.
_LOCK = threading.Lock()

# Bộ nhớ đệm trạng thái cuối file: path -> (kích thước file, seq kế tiếp, tag cuối).
# Giúp write() là O(1) thay vì đọc lại toàn bộ file mỗi lần ghi.
_tail_cache: dict[Path, tuple[int, int, bytes]] = {}


class LogTamperedError(Exception):
    """Ném ra khi file log bị chỉnh sửa, xóa/đảo dòng, hỏng định dạng hoặc giải mã sai khóa."""


def _find_project_root() -> Path:
    """Tự động dò ngược lên các thư mục cha để tìm thư mục gốc dự án."""
    current = Path(__file__).resolve().parent
    for parent in [current, *current.parents]:
        if (
            (parent / "pyproject.toml").exists()
            or (parent / "requirements.txt").exists()
            or (parent / ".git").exists()
        ):
            return parent
    return Path.cwd()


@functools.lru_cache(maxsize=4)
def _cipher_for_key(raw_key: str) -> AESGCM:
    """Giải mã và kiểm tra khóa; cache theo giá trị khóa để không parse lại mỗi lần ghi."""
    try:
        # validate=True: từ chối ký tự rác thay vì âm thầm bỏ qua chúng
        key_bytes = base64.b64decode(raw_key.encode("ascii"), altchars=b"-_", validate=True)
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise RuntimeError(
            "LOG_ENCRYPTION_KEY không đúng định dạng base64 urlsafe. "
            f"Hãy sinh lại khóa hợp lệ bằng lệnh:\n{_KEY_GEN_CMD}"
        ) from exc

    if len(key_bytes) != _KEY_SIZE:
        raise RuntimeError(
            f"LOG_ENCRYPTION_KEY phải giải mã ra đúng {_KEY_SIZE} byte "
            f"(hiện tại: {len(key_bytes)} byte). "
            f"Hãy sinh lại khóa bằng lệnh:\n{_KEY_GEN_CMD}"
        )

    return AESGCM(key_bytes)


def _get_cipher() -> AESGCM:
    """Đọc khóa LOG_ENCRYPTION_KEY từ biến môi trường."""
    raw_key = os.getenv("LOG_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        raise RuntimeError(
            "Thiếu biến môi trường LOG_ENCRYPTION_KEY. "
            f"Hãy tạo khóa 32-byte và thêm vào .env bằng lệnh:\n{_KEY_GEN_CMD}"
        )
    return _cipher_for_key(raw_key)


def _get_log_path() -> Path:
    """Lấy đường dẫn file log từ LOG_PATH (mặc định logs/chat.log.enc)."""
    raw_path = os.getenv("LOG_PATH", "").strip() or _DEFAULT_LOG_PATH
    path = Path(raw_path)
    if not path.is_absolute():
        path = _find_project_root() / path
    return path.resolve()


def _make_aad(seq: int, prev_tag: bytes) -> bytes:
    return _AAD_PREFIX + seq.to_bytes(8, "big") + prev_tag


def _decode_line(raw_line: bytes, seq: int) -> bytes:
    """base64-decode một dòng và kiểm tra độ dài tối thiểu (nonce + tag)."""
    line = raw_line.rstrip(b"\r\n")
    if not line:
        raise LogTamperedError(f"Phát hiện dòng trống bất thường tại vị trí {seq} trong file log.")
    try:
        blob = base64.b64decode(line, validate=True)
    except binascii.Error as exc:
        raise LogTamperedError(f"Dòng log thứ {seq} bị hỏng định dạng base64.") from exc
    if len(blob) < _NONCE_SIZE + _TAG_SIZE:
        raise LogTamperedError(f"Dòng log thứ {seq} bị cắt cụt dữ liệu.")
    return blob


def _scan_tail(log_path: Path) -> tuple[int, int, bytes]:
    """Đọc file để lấy (kích thước, seq kế tiếp, tag của bản ghi cuối)."""
    if not log_path.exists():
        return 0, 0, _GENESIS_TAG

    seq = 0
    last_line = b""
    with log_path.open("rb") as f:
        for raw_line in f:
            seq += 1
            last_line = raw_line
        size = f.tell()

    if seq == 0:
        return size, 0, _GENESIS_TAG
    if not last_line.endswith(b"\n"):
        # Ghi tiếp vào đây sẽ dính vào dòng dở dang và làm hỏng cả hai bản ghi.
        raise LogTamperedError(
            "Dòng cuối file log không kết thúc bằng xuống dòng (ghi dở hoặc bị sửa); "
            "từ chối ghi tiếp."
        )
    return size, seq, _decode_line(last_line, seq - 1)[-_TAG_SIZE:]


def write(record: dict[str, Any]) -> None:
    """Mã hóa bản ghi bằng AES-256-GCM và ghi nối vào cuối file log (thread-safe)."""
    cipher = _get_cipher()
    log_path = _get_log_path()
    plaintext = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    with _LOCK:
        log_path.parent.mkdir(parents=True, exist_ok=True)

        # Dùng cache nếu file không bị ai khác thay đổi kể từ lần ghi trước;
        # nếu kích thước lệch (file bị xóa/cắt/ghi ngoài), quét lại từ đầu.
        current_size = log_path.stat().st_size if log_path.exists() else 0
        cached = _tail_cache.get(log_path)
        if cached is not None and cached[0] == current_size:
            _, seq, prev_tag = cached
        else:
            _, seq, prev_tag = _scan_tail(log_path)

        # Sinh nonce 12-byte ngẫu nhiên mới cho mỗi bản ghi
        nonce = os.urandom(_NONCE_SIZE)
        ciphertext_with_tag = cipher.encrypt(nonce, plaintext, _make_aad(seq, prev_tag))
        line = base64.b64encode(nonce + ciphertext_with_tag) + b"\n"

        with log_path.open("ab") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())  # log kiểm toán: đảm bảo bản ghi đã xuống đĩa
            new_size = f.tell()

        _tail_cache[log_path] = (new_size, seq + 1, ciphertext_with_tag[-_TAG_SIZE:])


def read_all() -> list[dict[str, Any]]:
    """Đọc và giải mã toàn bộ bản ghi từ file log.

    Ném LogTamperedError nếu bất kỳ dòng nào bị sửa, sai khóa, bị xóa giữa chừng,
    đảo thứ tự hoặc bị chèn từ file log khác. Không phát hiện được việc cắt bớt cuối file.
    """
    cipher = _get_cipher()
    log_path = _get_log_path()

    with _LOCK:
        if not log_path.exists():
            return []

        records: list[dict[str, Any]] = []
        prev_tag = _GENESIS_TAG
        with log_path.open("rb") as f:
            for seq, raw_line in enumerate(f):
                blob = _decode_line(raw_line, seq)
                nonce, ciphertext_with_tag = blob[:_NONCE_SIZE], blob[_NONCE_SIZE:]

                try:
                    plaintext = cipher.decrypt(nonce, ciphertext_with_tag, _make_aad(seq, prev_tag))
                except InvalidTag as exc:
                    raise LogTamperedError(
                        f"Xác thực AES-GCM thất bại tại dòng thứ {seq}: log đã bị chỉnh sửa, "
                        "xóa/đảo thứ tự/chèn dòng hoặc giải mã sai khóa."
                    ) from exc

                try:
                    record = json.loads(plaintext.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise LogTamperedError(
                        f"Nội dung giải mã tại dòng thứ {seq} không phải JSON hợp lệ."
                    ) from exc

                if not isinstance(record, dict):
                    raise LogTamperedError(f"Bản ghi tại dòng thứ {seq} không phải đối tượng dict.")

                records.append(record)
                prev_tag = ciphertext_with_tag[-_TAG_SIZE:]

        return records
