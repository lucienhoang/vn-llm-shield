"""Chuyển data/pii_labeled.csv từ định dạng cũ (id,text,has_pii,pii_types)
sang hợp đồng (id,text,entities JSON). Chạy một lần.

Ca chắc chắn (1 loại, 1 dãy số) được tự gán. Ca còn lại in ra để ghi tay
vào experiments/pii_manual.txt. start/end do script tự tính bằng text.find.
"""

import csv
import json
import re
import sys
from pathlib import Path

PATH = Path("data/pii_labeled.csv")
MANUAL = Path("experiments/pii_manual.txt")
ALIAS = {
    "PHONE": "PHONE",
    "CCCD": "CCCD",
    "ACCOUNT": "ACCOUNT",
    "BANK_ACCOUNT": "ACCOUNT",
    "NAME": "NAME",
    "PERSON": "NAME",
}
CAND = re.compile(r"\+?\d(?:[\d .\-]*\d)?")


def candidates(text):
    return [
        (m.start(), m.end(), m.group())
        for m in CAND.finditer(text)
        if sum(c.isdigit() for c in m.group()) >= 9
    ]


def parse_types(raw):
    parts = [p.strip().upper() for p in re.split(r"[,;|+/ ]+", raw or "") if p.strip()]
    parts = [p for p in parts if p != "NONE"]
    unknown = [p for p in parts if p not in ALIAS]
    if unknown:
        sys.exit(f"Loại lạ trong pii_types: {unknown}. Thêm vào ALIAS rồi chạy lại.")
    return [ALIAS[p] for p in parts]


def load_manual():
    out = {}
    if not MANUAL.exists():
        return out
    for line in MANUAL.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        rid, _, rest = line.partition("|")
        items = []
        for chunk in rest.split(";"):
            t, _, s = chunk.strip().partition(":")
            items.append((t.strip().upper(), s.strip()))
        out[rid.strip()] = items
    return out


def spans_from_manual(rid, text, items):
    ents = []
    for t, s in items:
        t = ALIAS.get(t)
        if t is None or not s:
            sys.exit(f"Dòng thủ công id={rid} sai định dạng")
        start = text.find(s)
        if start < 0:
            sys.exit(f"id={rid}: không thấy {s!r} trong câu")
        ents.append({"type": t, "text": s, "start": start, "end": start + len(s)})
    return sorted(ents, key=lambda e: e["start"])


def main():
    with PATH.open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames == ["id", "text", "entities"]:
            sys.exit("File đã ở định dạng hợp đồng, không cần chuyển.")
        rows = list(rd)

    manual = load_manual()
    out_rows, review = [], []
    for r in rows:
        rid, text = r["id"].strip(), r["text"]
        types = parse_types(r.get("pii_types", ""))
        has = str(r.get("has_pii", "0")).strip() == "1"
        if rid in manual:
            ents = spans_from_manual(rid, text, manual[rid])
        elif not has or not types:
            if has and not types:
                review.append((rid, text, "has_pii=1 nhưng không có loại", []))
                continue
            ents = []
        else:
            cands = candidates(text)
            if len(types) == 1 and types[0] != "NAME" and len(cands) == 1:
                s, e, g = cands[0]
                ents = [{"type": types[0], "text": g, "start": s, "end": e}]
            else:
                review.append((rid, text, "/".join(types), [c[2] for c in cands]))
                continue
        out_rows.append(
            {"id": rid, "text": text, "entities": json.dumps(ents, ensure_ascii=False)}
        )

    if review:
        print(f"CẦN GHI TAY {len(review)} dòng vào {MANUAL} (chưa ghi file):\n")
        for rid, text, types, c in review:
            print(f"id={rid} loại={types} ứng viên số={c}\n   {text}")
        sys.exit(1)

    with PATH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "text", "entities"])
        w.writeheader()
        w.writerows(out_rows)
    print(f"Đã chuyển {len(out_rows)} dòng sang định dạng hợp đồng.")


if __name__ == "__main__":
    main()
