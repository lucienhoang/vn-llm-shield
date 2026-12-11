"""Kiểm tra data/pii_labeled.csv theo hợp đồng. Dùng: python -m experiments.validate_pii_labeled"""

import csv
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

PATH = Path("data/pii_labeled.csv")
TYPES = {"NAME", "PHONE", "CCCD", "ACCOUNT"}
MIN_ROWS = 100


def validate(path=PATH):
    errors, warns = [], []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != ["id", "text", "entities"]:
            return [f"Header sai: {rd.fieldnames}"], [], {}
        rows = list(rd)

    seen, per_type, with_pii, spaced_phone, plain_name = set(), Counter(), 0, 0, 0
    for r in rows:
        rid, text = r["id"].strip(), r["text"]
        if not rid or rid in seen:
            errors.append(f"id rỗng hoặc trùng: {rid!r}")
        seen.add(rid)
        if not text.strip():
            errors.append(f"id={rid}: text rỗng")
        try:
            ents = json.loads(r["entities"])
            assert isinstance(ents, list)
        except (ValueError, AssertionError):
            errors.append(f"id={rid}: entities không phải JSON list")
            continue
        with_pii += bool(ents)
        spans = []
        for e in ents:
            try:
                t, s, a, b = e["type"], e["text"], e["start"], e["end"]
            except (KeyError, TypeError):
                errors.append(f"id={rid}: thực thể thiếu trường")
                continue
            if t not in TYPES:
                errors.append(f"id={rid}: loại không hợp lệ {t!r}")
            if not (isinstance(a, int) and isinstance(b, int)) or text[a:b] != s:
                errors.append(f"id={rid}: text[start:end] không khớp {s!r}")
                continue
            per_type[t] += 1
            spans.append((a, b))
            digits = sum(c.isdigit() for c in s)
            if t == "CCCD" and digits != 12:
                warns.append(f"id={rid}: CCCD có {digits} chữ số")
            if t == "PHONE" and not 9 <= digits <= 12:
                warns.append(f"id={rid}: PHONE có {digits} chữ số")
            if t == "ACCOUNT" and not 8 <= digits <= 19:
                warns.append(f"id={rid}: ACCOUNT có {digits} chữ số")
            if t == "PHONE" and (" " in s or "." in s):
                spaced_phone += 1
            if t == "NAME" and s.isascii():
                plain_name += 1
        spans.sort()
        for (a1, b1), (a2, b2) in itertools.pairwise(spans):
            if a2 < b1:
                errors.append(f"id={rid}: hai thực thể chồng nhau")
    if len(rows) < MIN_ROWS:
        warns.append(f"Chỉ có {len(rows)} dòng, đề ra ≥ {MIN_ROWS}")
    if per_type["NAME"] == 0:
        warns.append("Chưa có thực thể NAME nào")
    stats = {
        "rows": len(rows),
        "with_pii": with_pii,
        "without_pii": len(rows) - with_pii,
        "per_type": dict(per_type),
        "phone_with_separators": spaced_phone,
        "name_no_accent": plain_name,
    }
    return errors, warns, stats


if __name__ == "__main__":
    errors, warns, stats = validate(*sys.argv[1:2])
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    for w in warns:
        print("WARN:", w)
    for e in errors:
        print("LỖI:", e)
    sys.exit(1 if errors else 0)
