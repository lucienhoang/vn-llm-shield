"""Precision/Recall PII theo loại.
Dùng: python -m experiments.eval_pii [file.csv] [--names-only] [--errors]
Mặc định đo data/pii_labeled.csv (tập phát triển)."""

import csv
import json
import sys
import uuid
from pathlib import Path

TYPES = ["NAME", "PHONE", "CCCD", "ACCOUNT"]


def detect(text, names_only):
    if names_only:
        from app.pii_names import find_name_entities

        return [(e.type, e.start, e.end) for e in find_name_entities(text)]
    from app import pii

    sid = uuid.uuid4().hex
    try:
        return [(e.type, e.start, e.end) for e in pii.mask(text, sid).entities]
    finally:
        pii.clear_session(sid)


def match(gold, pred, overlap):
    """Trả (tp, fp, fn, danh sách fp, danh sách fn) cho một loại."""
    used, tp, fp = set(), 0, []
    for p in pred:
        hit = False
        for gi, g in enumerate(gold):
            if gi in used:
                continue
            ok = (g[1] < p[2] and p[1] < g[2]) if overlap else (g[1:] == p[1:])
            if ok:
                used.add(gi)
                tp += 1
                hit = True
                break
        if not hit:
            fp.append(p)
    fn = [g for gi, g in enumerate(gold) if gi not in used]
    return tp, len(fp), len(fn), fp, fn


def pct(x):
    return "  -  " if x is None else f"{100 * x:5.1f}"


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    return p, r


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    names_only, show_err = "--names-only" in sys.argv, "--errors" in sys.argv
    path = Path(args[0] if args else "data/pii_labeled.csv")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    tot = {t: {"gold": 0, "ex": [0, 0, 0], "ov": [0, 0, 0]} for t in TYPES}
    errors = []
    for r in rows:
        gold_all = [
            (e["type"], e["start"], e["end"]) for e in json.loads(r["entities"])
        ]
        pred_all = detect(r["text"], names_only)
        for t in TYPES:
            if names_only and t != "NAME":
                continue
            g = [x for x in gold_all if x[0] == t]
            p = [x for x in pred_all if x[0] == t]
            tot[t]["gold"] += len(g)
            for key, ov in (("ex", False), ("ov", True)):
                tp, fp, fn, fps, fns = match(g, p, ov)
                for k, v in enumerate((tp, fp, fn)):
                    tot[t][key][k] += v
                if key == "ex" and (fps or fns):
                    errors.append((r["id"], t, r["text"], fps, fns))

    print(f"File: {path}  ({len(rows)} câu)\n")
    print(
        f"{'Loại':8}{'gold':>5} | {'P(ex)':>6}{'R(ex)':>6} | {'P(ov)':>6}{'R(ov)':>6}"
    )
    for t in TYPES:
        if names_only and t != "NAME":
            continue
        pe, re_ = prf(*tot[t]["ex"])
        po, ro = prf(*tot[t]["ov"])
        print(
            f"{t:8}{tot[t]['gold']:>5} | {pct(pe):>6}{pct(re_):>6} | {pct(po):>6}{pct(ro):>6}"
        )
    print(
        "\nex = khớp đúng vị trí; ov = chỉ cần chồng nhau. P/R theo %, '-' = chia cho 0."
    )
    if show_err:
        print("\nSai (khớp đúng vị trí):")
        for rid, t, text, fps, fns in errors:
            print(f"- id={rid} {t}\n    {text}\n    thừa={fps} sót={fns}")


if __name__ == "__main__":
    main()
