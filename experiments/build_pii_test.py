"""Dựng data/pii_test.csv từ data/pii_test_src.txt.
Mỗi dòng nguồn:  câu || LOẠI:chuỗi ; LOẠI:chuỗi   (liệt kê theo thứ tự xuất hiện)
Câu không có PII: chỉ viết câu, bỏ phần sau '||'. Dòng bắt đầu bằng # bị bỏ qua."""

import csv
import json
import sys
from pathlib import Path

SRC, OUT = Path("data/pii_test_src.txt"), Path("data/pii_test.csv")
TYPES = {"NAME", "PHONE", "CCCD", "ACCOUNT"}

rows = []
for n, line in enumerate(SRC.read_text(encoding="utf-8-sig").splitlines(), 1):
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    text, _, rest = line.partition("||")
    text, ents, cursor = text.strip(), [], 0
    for chunk in filter(str.strip, rest.split(";")):
        t, _, s = chunk.strip().partition(":")
        t, s = t.strip().upper(), s.strip()
        if t not in TYPES or not s:
            sys.exit(f"Dòng {n}: sai định dạng {chunk!r}")
        start = text.find(s, cursor)
        if start < 0:
            sys.exit(f"Dòng {n}: không thấy {s!r} (liệt kê theo thứ tự xuất hiện)")
        ents.append({"type": t, "text": s, "start": start, "end": start + len(s)})
        cursor = start + len(s)
    rows.append((f"PT{len(rows) + 1:03d}", text, json.dumps(ents, ensure_ascii=False)))

with OUT.open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "text", "entities"])
    w.writerows(rows)
print(f"Đã ghi {len(rows)} dòng vào {OUT}")
