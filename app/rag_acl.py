"""Truy xuất tài liệu RAG có phân quyền (issue #11).

Nguyên tắc an ninh: LỌC QUYỀN TRƯỚC, XẾP HẠNG SAU. Tài liệu người dùng không
được xem không bao giờ đi vào bước chấm điểm, nên không thể lọt vào prompt.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from app.textnorm import normalize
from app.types import Doc

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "docs"
ADMIN_ROLE = "admin"
TITLE_BOOST = 2.0

_TOKEN_RE = re.compile(r"\w+")

# Từ phổ biến (đã bỏ dấu) gây nhiễu khi xếp hạng.
STOPWORDS = frozenset(
    {
        "la",
        "cua",
        "va",
        "cho",
        "toi",
        "gi",
        "the",
        "nao",
        "co",
        "khong",
        "duoc",
        "cac",
        "mot",
        "nhung",
        "nay",
        "do",
        "de",
        "trong",
        "voi",
        "o",
        "hay",
        "bi",
        "khi",
        "nhu",
        "xin",
        "hoi",
        "ve",
        "can",
        "muon",
        "thi",
        "da",
        "se",
        "minh",
        "ban",
        "em",
        "anh",
        "chi",
        "a",
        "ay",
        "is",
        "of",
        "and",
        "to",
        "in",
        "what",
        "how",
        "my",
        "me",
    }
)


@dataclass
class _Entry:
    doc: Doc
    tf: Counter  # đếm từ trong thân tài liệu
    title_tokens: set  # từ trong tiêu đề
    vocab: set  # tf + title, dùng tính df


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(normalize(text)) if t not in STOPWORDS]


def _parse_value(value: str):
    try:
        return json.loads(value)  # ["a","b"], true, "chuỗi có nháy"
    except ValueError:
        return value.strip("\"'")


def _parse_front_matter(raw: str) -> tuple[dict, str]:
    """Tách front matter (giữa hai dòng ---) khỏi thân. Không có thì meta rỗng."""
    raw = raw.lstrip("\ufeff")
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, raw
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            meta = {}
            for line in lines[1:i]:
                if ":" not in line:
                    continue
                key, _, value = line.partition(":")
                meta[key.strip()] = _parse_value(value.strip())
            return meta, "\n".join(lines[i + 1 :]).strip()
    return {}, raw  # front matter không đóng: coi như không có


def _clean_roles(value) -> list[str]:
    if not isinstance(value, list):
        return []  # thiếu/sai định dạng -> không ai (trừ admin) thấy
    return [r.strip().lower() for r in value if isinstance(r, str) and r.strip()]


@lru_cache(maxsize=1)
def _load_entries() -> tuple[_Entry, ...]:
    entries: list[_Entry] = []
    seen: set[str] = set()
    for path in sorted(DOCS_DIR.glob("*.md")):
        meta, body = _parse_front_matter(path.read_text(encoding="utf-8-sig"))
        m = re.match(r"doc_\d+", path.stem)
        doc_id = str(meta.get("doc_id") or (m.group(0) if m else path.stem))
        if doc_id in seen:
            raise ValueError(f"doc_id trùng: {doc_id} ({path.name})")
        seen.add(doc_id)
        title = str(meta.get("title", ""))
        doc = Doc(
            doc_id=doc_id,
            text=body,
            allowed_roles=_clean_roles(meta.get("allowed_roles")),
        )
        tf = Counter(_tokenize(body))
        title_tokens = set(_tokenize(title))
        entries.append(_Entry(doc, tf, title_tokens, set(tf) | title_tokens))
    return tuple(entries)


def retrieve(query: str, role: str, k: int = 3) -> list[Doc]:
    """Trả tối đa k tài liệu role được xem, xếp theo độ liên quan (điểm > 0)."""
    role = (role or "").strip().lower()
    if k <= 0 or not role:
        return []

    # 1) LỌC QUYỀN trước. Vai trò lạ: không khớp tài liệu nào -> [].
    entries = _load_entries()
    if role == ADMIN_ROLE:
        visible = list(entries)
    else:
        visible = [e for e in entries if role in e.doc.allowed_roles]
    if not visible:
        return []

    # 2) Xếp hạng chỉ trên phần được xem (df cũng tính trên phần này).
    q_tokens = set(_tokenize(query))
    if not q_tokens:
        return []
    n = len(visible)
    df = Counter()
    for e in visible:
        df.update(e.vocab)

    scored = []
    for e in visible:
        score = 0.0
        for t in q_tokens:
            tf = e.tf.get(t, 0)
            in_title = t in e.title_tokens
            if tf == 0 and not in_title:
                continue
            idf = math.log((n + 1) / (df[t] + 1)) + 1.0
            weight = (1.0 + math.log(tf)) if tf else 0.0
            if in_title:
                weight += TITLE_BOOST
            score += idf * weight
        if score > 0:
            scored.append((-score, e.doc.doc_id, e))
    scored.sort(key=lambda x: (x[0], x[1]))  # điểm giảm dần, hòa thì theo doc_id

    # Trả bản sao để nơi gọi không sửa nhầm dữ liệu trong cache.
    return [
        replace(e.doc, allowed_roles=list(e.doc.allowed_roles))
        for _, _, e in scored[:k]
    ]
