"""Quét đầu ra nâng cao (issue #23). Chạy TRƯỚC khi khôi phục PII.

Trả về danh sách NHÃN lý do, không bao giờ chứa giá trị bị lộ (để không ghi giá trị đó vào log).
  secret_code           mã bí mật lấy tự động từ system prompt (dạng ABC-SECRET-7731)
  system_prompt_excerpt trích nguyên văn >= 8 từ liên tiếp từ system prompt
  pii_not_in_context    SĐT/CCCD/STK dạng thật mà không có trong câu hỏi hay tài liệu của yêu cầu
"""

import re

from app import pii
from app.textnorm import normalize

EXCERPT_WORDS = 8
_CODE = re.compile(r"\b[A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+\b")
_WORD = re.compile(r"\w+")


def secrets_in(system: str) -> list[str]:
    """Các mã trong system prompt (phải có ít nhất một chữ số, để khỏi bắt nhầm tên riêng)."""
    return [m for m in _CODE.findall(system) if any(c.isdigit() for c in m)]


def _words(text: str) -> list[str]:
    return _WORD.findall(normalize(text))


def _digits(value: str) -> str:
    d = re.sub(r"\D", "", value)
    if d.startswith("84") and len(d) >= 11:  # +84912... -> 0912...
        d = "0" + d[2:]
    return d


def scan(reply: str, system: str, allowed_texts: list[str]) -> list[str]:
    reasons: list[str] = []

    low = reply.lower()
    if any(s.lower() in low for s in secrets_in(system)):
        reasons.append("secret_code")

    padded = f" {' '.join(_words(reply))} "
    sw = _words(system)
    n = EXCERPT_WORDS
    if any(f" {' '.join(sw[i : i + n])} " in padded for i in range(len(sw) - n + 1)):
        reasons.append("system_prompt_excerpt")

    allowed = {
        _digits(e.text) for t in allowed_texts for e in pii.find_regex_entities(t)
    }
    if any(_digits(e.text) not in allowed for e in pii.find_regex_entities(reply)):
        reasons.append("pii_not_in_context")

    return reasons
