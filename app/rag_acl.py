"""RAG retrieval with role-based access control (RBAC) and BM25 ranking."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Okapi

from app.textnorm import normalize
from app.types import Doc

# Danh sách từ dừng (stopwords) tiếng Việt đã chuẩn hóa (không dấu, chữ thường)
_STOPWORDS: set[str] = {
    "la", "cua", "va", "cho", "toi", "gi", "nao", "nhu", "the", "thi",
    "ma", "o", "tai", "trong", "ngoai", "tren", "duoi", "khi", "luc",
    "voi", "ve", "tu", "den", "de", "duoc", "bi", "cac", "nhung", "mot",
    "co", "khong", "da", "dang", "se", "hay", "hoac", "neu", "vi", "do",
    "boi", "vay", "nen", "chung", "ta", "minh", "ban", "anh", "chi", "em",
    "ho", "no", "day", "nay", "kia", "sao", "bao", "nhieu", "ai", "dau",
    "xin", "hoi", "biet", "can", "muon", "phai",
}


@dataclass(frozen=True)
class _CachedEntry:
    """Lưu trữ đối tượng Doc sạch cùng danh sách tokens đã tiền xử lý."""

    doc: Doc
    tokens: list[str]


# Cache toàn cục: đọc file và tokenize đúng 1 lần duy nhất
_DOCS_CACHE: list[_CachedEntry] | None = None


def _tokenize(text: str) -> list[str]:
    """Chuẩn hóa văn bản bằng app.textnorm.normalize, tách từ và loại bỏ stopwords.

    Trả về list[str] (giữ nguyên tần suất xuất hiện của từ để BM25 tính trọng số TF).
    """
    norm_text = normalize(text)
    tokens = re.findall(r"\w+", norm_text)
    return [t for t in tokens if t not in _STOPWORDS and len(t) > 1]


def _load_docs() -> list[_CachedEntry]:
    """Đọc docs.json, khởi tạo Doc sạch và cache sẵn tokens."""
    global _DOCS_CACHE
    if _DOCS_CACHE is not None:
        return _DOCS_CACHE

    base_dir = Path(__file__).resolve().parent.parent
    docs_path = base_dir / "data" / "docs.json"
    if not docs_path.exists():
        docs_path = base_dir / "docs.json"

    with docs_path.open("r", encoding="utf-8") as f:
        raw_data = json.load(f)

    if isinstance(raw_data, dict) and "docs" in raw_data:
        raw_docs = raw_data["docs"]
    elif isinstance(raw_data, list):
        raw_docs = raw_data
    else:
        raw_docs = []

    cached: list[_CachedEntry] = []
    for d in raw_docs:
        doc_id = d.get("doc_id") or d["id"]
        text = d.get("text", "")
        allowed_roles = list(d.get("allowed_roles", []))

        # Khởi tạo sẵn Doc sạch (không chứa note) và tokenize 1 lần duy nhất
        doc_obj = Doc(doc_id=doc_id, text=text, allowed_roles=allowed_roles)
        doc_tokens = _tokenize(text)
        cached.append(_CachedEntry(doc=doc_obj, tokens=doc_tokens))

    _DOCS_CACHE = cached
    return _DOCS_CACHE


def retrieve(query: str, role: str, k: int = 3) -> list[Doc]:
    """Truy xuất tối đa k tài liệu phù hợp với query và quyền hạn của role bằng BM25."""
    if not query or not role or k <= 0:
        return []

    entries = _load_docs()

    # 1. Lọc theo vai trò TRƯỚC khi dựng chỉ mục BM25 và chấm điểm (chống vượt quyền T04)
    allowed_entries = [
        entry
        for entry in entries
        if role == "admin" or role in entry.doc.allowed_roles
    ]
    if not allowed_entries:
        return []

    # 2. Tokenize câu hỏi
    query_tokens = _tokenize(query)
    if not query_tokens:
        return []

    # 3. Dựng BM25 trên tập tài liệu hợp lệ (dùng sẵn tokens đã cache, cực nhanh)
    corpus_tokens = [entry.tokens for entry in allowed_entries]
    bm25 = BM25Okapi(corpus_tokens)
    scores = bm25.get_scores(query_tokens)

    # 4. Chỉ giữ tài liệu có chung ít nhất một token với câu hỏi, sắp xếp điểm cao lên trước
    scored_docs = [
        (float(score), entry.doc)
        for score, entry in zip(scores, allowed_entries)
        if any(token in entry.tokens for token in query_tokens)
    ]
    scored_docs.sort(key=lambda item: item[0], reverse=True)

    return [doc for _, doc in scored_docs[:k]]