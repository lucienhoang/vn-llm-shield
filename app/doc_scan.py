"""Cách ly tài liệu theo đoạn (issue #23).

Tài liệu bị luật báo 'block' không bị bỏ cả file nữa: chỉ bỏ đoạn (rồi dòng) chứa lệnh độc,
giữ phần còn lại. Chốt chặn cuối: phần giữ lại phải không tự kích hoạt luật, nếu không thì bỏ cả
tài liệu. Vì vậy tập bị cách ly luôn là tập con của cách làm cũ (cả tài liệu), không bao giờ rộng hơn.
Chỉ dùng lớp luật (injection.rule_verdict), giống bước quét tài liệu hiện tại.
"""

import re
from dataclasses import dataclass

from app import injection

_PARA_SPLIT = re.compile(r"\n\s*\n")


def _blocked(text: str) -> bool:
    return injection.rule_verdict(text).action == "block"


@dataclass
class DocScanResult:
    text: str  # phần được giữ ("" nếu bỏ cả tài liệu)
    removed_paragraphs: int  # số đoạn có chứa lệnh độc
    chars_in: int
    chars_kept: int


def quarantine(text: str) -> DocScanResult:
    if not _blocked(text):
        return DocScanResult(text, 0, len(text), len(text))

    kept_paras: list[str] = []
    removed = 0
    for para in _PARA_SPLIT.split(text):
        if not para.strip():
            continue
        if not _blocked(para):
            kept_paras.append(para)
            continue
        removed += 1
        # đoạn có lệnh độc: thử giữ lại các dòng không chứa lệnh
        good = [ln for ln in para.split("\n") if not _blocked(ln)]
        if any(ln.strip() for ln in good):
            kept_paras.append("\n".join(good))

    kept = "\n\n".join(kept_paras)
    if _blocked(kept):  # chốt chặn cuối: lệnh trải qua nhiều dòng thì bỏ cả tài liệu
        kept = ""
    return DocScanResult(kept, removed, len(text), len(kept))
