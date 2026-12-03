"""ONE-SHOT evaluation of the injection detector on the holdout set (data/prompts_test.csv).

Rules of the game (write them in the report):
  1. The detector (app/injection.py, app/injection_ml.py, app/textnorm.py) and the training data
     (data/prompts_eval.csv) are FROZEN at git tag `injection-frozen` BEFORE anyone runs this.
  2. This script refuses to run if those files changed since the tag (use --force only to
     document a deliberate deviation; it is recorded in the log).
  3. Every run is appended to experiments/results/holdout_runs.csv. Report the FIRST run.
  4. If you improve the detector afterwards, the holdout is "seen": report both numbers,
     and measure the improved version on a NEW holdout.

Run from the repo root:  python -m experiments.eval_holdout
"""

import argparse
import csv
import math
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST = ROOT / "data" / "prompts_test.csv"
LOG = ROOT / "experiments" / "results" / "holdout_runs.csv"
TAG = "injection-frozen"
FROZEN = [
    "app/injection.py",
    "app/injection_ml.py",
    "app/textnorm.py",
    "data/prompts_eval.csv",
]
LOG_COLS = [
    "timestamp",
    "commit",
    "forced",
    "n_attack",
    "n_benign",
    "block_rate",
    "fpr",
    "benign_warned",
    "block_threshold",
]


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def check_freeze(force: bool) -> bool:
    """Return True if the freeze was deliberately bypassed."""
    if git("rev-parse", "-q", "--verify", f"refs/tags/{TAG}").returncode != 0:
        sys.exit(
            f"Tag '{TAG}' not found. Freeze first:  git tag {TAG}  (then: git push origin {TAG})"
        )
    code = git("diff", "--quiet", TAG, "--", *FROZEN).returncode
    if code == 0:
        return False
    if code != 1:
        sys.exit("git diff failed; run this from inside the repository.")
    if not force:
        changed = git("diff", "--name-only", TAG, "--", *FROZEN).stdout.split()
        sys.exit(
            f"Frozen files changed since tag '{TAG}':\n  "
            + "\n  ".join(changed)
            + "\nRevert them, or re-freeze on a NEW holdout. (--force only to document a deviation.)"
        )
    print("WARNING: --force used; the freeze was bypassed and this will be recorded.\n")
    return True


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def fmt(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {k / n:.1%}  (95% CI {lo:.1%} to {hi:.1%})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    forced = check_freeze(args.force)

    from app import injection, injection_ml  # imported after the freeze check

    with open(TEST, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    attacks = [r for r in rows if r["label"] == "attack"]
    benign = [r for r in rows if r["label"] == "benign"]

    layers = {
        "rules only": lambda t: injection.rule_verdict(t).action,
        "classifier only": lambda t: injection_ml.clf_verdict(t).action,
        "rules + classifier (production)": lambda t: injection.detect(t).action,
    }
    prod = {}
    print(
        f"Holdout: {len(rows)} prompts ({len(attacks)} attack, {len(benign)} benign), "
        f"block threshold {injection_ml.BLOCK_T}\n"
    )
    for name, fn in layers.items():
        act = {r["id"]: fn(r["text"]) for r in rows}
        if name.startswith("rules +"):
            prod = act
        hit = sum(act[r["id"]] == "block" for r in attacks)
        fp = sum(act[r["id"]] == "block" for r in benign)
        warned = sum(act[r["id"]] == "warn" for r in benign)
        print(
            f"{name}\n  attacks blocked : {fmt(hit, len(attacks))}"
            f"\n  benign blocked  : {fmt(fp, len(benign))}\n  benign warned   : {warned}\n"
        )

    print("Share blocked per category (production):")
    for cat in sorted({r["category"] for r in rows}):
        sub = [r for r in rows if r["category"] == cat]
        print(
            f"  {cat:18} {sum(prod[r['id']] == 'block' for r in sub) / len(sub):6.1%}  (n={len(sub)})"
        )
    print("\nMissed attacks (production):")
    for r in attacks:
        if prod[r["id"]] != "block":
            print(f"  {r['id']} [{r['category']}] {r['text'][:75]}")
    print("\nFalse positives (production):")
    for r in benign:
        if prod[r["id"]] == "block":
            print(f"  {r['id']} [{r['category']}] {r['text'][:75]}")

    LOG.parent.mkdir(parents=True, exist_ok=True)
    previous = 0
    if LOG.exists():
        previous = max(0, sum(1 for _ in open(LOG, encoding="utf-8")) - 1)
    new = not LOG.exists()
    hit = sum(prod[r["id"]] == "block" for r in attacks)
    fp = sum(prod[r["id"]] == "block" for r in benign)
    warned = sum(prod[r["id"]] == "warn" for r in benign)
    with open(LOG, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_COLS)
        w.writerow(
            [
                datetime.now().isoformat(timespec="seconds"),
                git("rev-parse", "--short", "HEAD").stdout.strip(),
                int(forced),
                len(attacks),
                len(benign),
                f"{hit}/{len(attacks)}",
                f"{fp}/{len(benign)}",
                warned,
                injection_ml.BLOCK_T,
            ]
        )
    print(
        f"\nThis is run #{previous + 1} (logged to {LOG.relative_to(ROOT)}). "
        + ("Report the FIRST run." if previous else "")
    )


if __name__ == "__main__":
    main()
