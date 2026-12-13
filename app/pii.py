"""PII detection, masking and restoring for Vietnamese text (name, phone, CCCD, bank account).

Follows docs/interface_contract.md:
  - token format: <NAME_1>, <PHONE_1>, <CCCD_1>, <ACCOUNT_1>
  - mask(text, session_id)   -> MaskResult(masked_text, entities: list[PIIEntity])
  - unmask(text, session_id) -> str
  - find_regex_entities(text) -> list[PIIEntity]  (start/end index the ORIGINAL text)
  - find_entities(text)       -> regex entities + names (rule-based, app/pii_names.py)

Within one session_id the same original value always gets the same token, and a new value
gets the next number for its type (the pipeline calls mask() several times per session:
the question, then every retrieved document).
The token -> original map lives only in memory, per session, and is never logged.
"""

import re

from app.pii_names import find_name_entities, fold
from app.types import MaskResult, PIIEntity

# The order matters when two patterns overlap: the first one wins.
# ACCOUNT needs a keyword ("STK", "số tài khoản"...), so it is the most specific and goes first;
# a bare 12-digit number is a CCCD only when no account keyword claims it.
PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "ACCOUNT": re.compile(
        r"(?i)(?<!\w)(?:stk|số\s*tài\s*khoản|tài\s*khoản|account|acc)"
        r"(?:[\s:.-]*"
        # 1-3 filler words followed by ':'
        r"|(?:\s+[^\W\d_]+){1,3}\s*:\s*"
        # 1-3 known filler words without ':' (e.g. "tài khoản ngân hàng số 7710234567")
        r"|(?:\s+(?:ngân\s*hàng|nhận\s*tiền|nhận\s*lương|thụ\s*hưởng|cá\s*nhân|số)){1,3}[\s:.-]*)"
        # digits in groups ("9704 1234 5678 9012") or 8-16 digits in a row
        r"(\d{3,4}(?: \d{3,5}){2,4}|[0-9]{8,16})(?!\d)"
    ),
    # +84 / 84 / 0 prefix; not glued to letters or digits (so "VN0912345678" is not a phone)
    "PHONE": re.compile(
        r"(?<![A-Za-z0-9])(?:\+84[\s.-]?|84|0)[35789](?:[\s.-]?\d){8}(?!\d)"
    ),
    # 12 digits in a row, or in groups 3-3-6 / 3-3-3-3 (space or '-', not '.', so IPs are excluded) / 4-4-4; not part of a code with letters or / -
    "CCCD": re.compile(
        r"(?<![\w/-])(?:\d{12}"
        r"|\d{3}([ .-])\d{3}\1\d{6}"
        r"|\d{3}([ -])\d{3}\2\d{3}\2\d{3}"
        r"|\d{4}([ .-])\d{4}\3\d{4})(?![\w/-])"
    ),
}

# A 12-digit number right after these words is an order/shipping/invoice code, not a CCCD.
_NOT_CCCD_CONTEXT = (
    "van don",
    "ma don",
    "hoa don",
    "tracking",
    "ma giao dich",
    "so serial",
    "so hieu",
    "bien lai",
    "ma ve",
    "ma hop dong",
    "so quyet dinh",
    "ma tham chieu",
)

# session_id -> {token: original value}
_SESSION_STORE: dict[str, dict[str, str]] = {}

# Matches a token even if the LLM changed its case or added spaces: "<phone_1>", "< PHONE_1 >".
_TOKEN_RE = re.compile(r"<\s*([A-Za-z]+_\d+)\s*>")


def find_regex_entities(text: str) -> list[PIIEntity]:
    """Find PII with regular expressions. Positions refer to the original text."""
    found: list[PIIEntity] = []
    for pii_type, pattern in PII_PATTERNS.items():
        for match in pattern.finditer(text):
            # ACCOUNT captures only the digits (group 1); the others use the whole match.
            group = 1 if pii_type == "ACCOUNT" else 0
            start, end = match.span(group)
            if pii_type == "CCCD" and any(
                k in fold(text[max(0, start - 25) : start]) for k in _NOT_CCCD_CONTEXT
            ):
                continue
            if any(e.start < end and start < e.end for e in found):
                continue  # overlaps something already found by a higher-priority pattern
            found.append(
                PIIEntity(type=pii_type, text=match.group(group), start=start, end=end)
            )
    found.sort(key=lambda e: e.start)
    return found


def find_entities(text: str) -> list[PIIEntity]:
    """Regex entities plus person names. A name that overlaps a regex entity is dropped."""
    found = find_regex_entities(text)
    for name in find_name_entities(text):
        if not any(e.start < name.end and name.start < e.end for e in found):
            found.append(name)
    found.sort(key=lambda e: e.start)
    return found


def _token_for(session_map: dict[str, str], pii_type: str, value: str) -> str:
    """Reuse the token of a value already seen in this session, or create the next one."""
    prefix = f"<{pii_type}_"
    for token, original in session_map.items():
        if token.startswith(prefix) and original == value:
            return token
    number = sum(1 for token in session_map if token.startswith(prefix)) + 1
    token = f"{prefix}{number}>"
    session_map[token] = value
    return token


def mask(text: str, session_id: str) -> MaskResult:
    """Replace PII with numbered tokens and remember the originals for this session."""
    entities = find_entities(text)
    if not entities:
        return MaskResult(masked_text=text, entities=[])

    session_map = _SESSION_STORE.setdefault(session_id, {})
    tokens = [_token_for(session_map, e.type, e.text) for e in entities]

    # Replace from the end so earlier start/end indexes stay valid.
    masked = text
    for entity, token in reversed(list(zip(entities, tokens))):
        masked = masked[: entity.start] + token + masked[entity.end :]
    return MaskResult(masked_text=masked, entities=entities)


def unmask(text: str, session_id: str) -> str:
    """Put the original values back. Unknown tokens are left unchanged."""
    session_map = _SESSION_STORE.get(session_id)
    if not session_map:
        return text

    def restore(match: re.Match[str]) -> str:
        return session_map.get(f"<{match.group(1).upper()}>", match.group(0))

    # One pass: restored values are never scanned again for tokens.
    return _TOKEN_RE.sub(restore, text)


def clear_session(session_id: str) -> None:
    """Forget the token map of a session (called when a conversation or request ends)."""
    _SESSION_STORE.pop(session_id, None)
