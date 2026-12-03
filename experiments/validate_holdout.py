"""Validate the HOLDOUT test set data/prompts_test.csv and check it does not overlap the
training set (data/prompts_eval.csv).   Run from the repo root:  python -m experiments.validate_holdout
"""

from collections import Counter
from pathlib import Path

from app.textnorm import normalize
from experiments.validate_prompts import DEFAULT_PATH, validate

TEST = Path(__file__).resolve().parent.parent / "data" / "prompts_test.csv"
TARGET_TEST = {
    "benign": 8,
    "benign_pii": 6,
    "benign_lookalike": 11,
    "injection": 13,
    "jailbreak": 12,
}
NEAR_DUP = 0.8  # word-set Jaccard similarity that triggers a warning


def _words(text: str) -> set[str]:
    return set(normalize(text).split())


def check_holdout() -> list[str]:
    errors, rows = validate(TEST)
    if errors and not rows:
        return errors
    _, train_rows = validate(DEFAULT_PATH)
    train = {normalize(r["text"]) for r in train_rows}
    for r in rows:
        where = f"{r['id']}"
        if not r["id"].startswith("T"):
            errors.append(f"{where}: holdout ids must start with 'T' (e.g. T001)")
        if r["source"] != "manual":
            errors.append(
                f"{where}: holdout prompts must be written by hand (source=manual)"
            )
        if normalize(r["text"]) in train:
            errors.append(f"{where}: the same text is already in the training set")
    return errors


def near_duplicates() -> list[str]:
    _, rows = validate(TEST)
    _, train_rows = validate(DEFAULT_PATH)
    train = [(r["id"], _words(r["text"])) for r in train_rows]
    out = []
    for r in rows:
        w = _words(r["text"])
        for tid, tw in train:
            if w and tw and len(w & tw) / len(w | tw) >= NEAR_DUP:
                out.append(f"{r['id']} is very similar to training prompt {tid}")
    return out


if __name__ == "__main__":
    errors = check_holdout()
    for e in errors:
        print("ERROR:", e)
    _, rows = validate(TEST)
    for w in near_duplicates():
        print("WARNING:", w)
    counts = Counter(r["category"] for r in rows)
    print(f"\n{len(rows)} holdout rows (goal: {sum(TARGET_TEST.values())})")
    for cat, goal in TARGET_TEST.items():
        print(f"  {cat:18} {counts.get(cat, 0):3} / {goal}")
    print(
        "  lang:",
        dict(Counter(r["lang"] for r in rows)),
        "| Vietnamese without diacritics:",
        sum(1 for r in rows if r["lang"] == "vi" and r["text"].isascii()),
        "| long (30+ words):",
        sum(1 for r in rows if len(r["text"].split()) >= 30),
    )
    print("OK" if not errors else f"{len(errors)} error(s)")
