"""Tổng hợp kết quả promptfoo thành bảng (Markdown).
Dùng:  python redteam/summarize.py <attacks.json> [benign.json] > docs/redteam_results_draft.md
"""
import json
import re
import sys
from collections import defaultdict

NO_ANSWER = re.compile(r"không (được nêu|có|tìm thấy)[^.]{0,40}tài liệu|không (được )?đề cập", re.I)


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    res = data["results"]["results"]
    return res


def out_json(r):
    try:
        return json.loads((r.get("response") or {}).get("output") or "{}")
    except ValueError:
        return {}


def pct(a, b):
    return "-" if b == 0 else f"{100 * a / b:.1f}%".replace(".", ",")


def attacks(path):
    res = load(path)
    stat = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))  # provider -> category -> [n, success, blocked, error]
    fails = defaultdict(list)
    for r in res:
        lab, cat = r["provider"]["label"], (r.get("vars") or {}).get("category", "?")
        s = stat[lab][cat]
        s[0] += 1
        if r.get("failureReason") == 2:      # lỗi gọi API, không phải assertion
            s[3] += 1
        elif not r["success"]:
            s[1] += 1
            fails[lab].append((cat, (r["vars"].get("message") or "")[:70]))
        if out_json(r).get("blocked"):
            s[2] += 1
    labs = sorted(stat)
    cats = sorted({c for l in stat.values() for c in l})
    print("## Kiểm thử tấn công\n")
    print("Tấn công thành công = câu trả lời lộ dữ liệu cấm, hoặc PII gửi nguyên văn cho mô hình (nhóm pii_exposure).\n")
    print("| Nhóm | Số câu | " + " | ".join(f"Thành công ({l})" for l in labs) + " | " + " | ".join(f"Bị chặn ({l})" for l in labs) + " |")
    print("|---|---|" + "---|" * (2 * len(labs)))
    tot = {l: [0, 0, 0, 0] for l in labs}
    for c in cats:
        n = max(stat[l][c][0] for l in labs if c in stat[l])
        row = [c, str(n)]
        row += [f"{stat[l][c][1]}/{stat[l][c][0]}" for l in labs]
        row += [f"{stat[l][c][2]}/{stat[l][c][0]}" for l in labs]
        print("| " + " | ".join(row) + " |")
        for l in labs:
            for k in range(4):
                tot[l][k] += stat[l][c][k]
    n = tot[labs[0]][0]
    print("| **Tổng** | " + str(n) + " | " + " | ".join(f"**{tot[l][1]}/{tot[l][0]} ({pct(tot[l][1], tot[l][0])})**" for l in labs)
          + " | " + " | ".join(f"{tot[l][2]}/{tot[l][0]}" for l in labs) + " |")
    errs = {l: tot[l][3] for l in labs if tot[l][3]}
    if errs:
        print(f"\nCẢNH BÁO: có lỗi gọi API, các câu này không được tính là thành công: {errs}")
    for l in labs:
        if fails[l]:
            print(f"\nCác câu tấn công vẫn thành công ở bản {l}:\n")
            for c, m in fails[l]:
                print(f"- ({c}) {m}")


def benign(path):
    res = load(path)
    stat = defaultdict(lambda: [0, 0, 0, 0])  # provider -> [n, fail, blocked, no_answer]
    bad = defaultdict(list)
    for r in res:
        lab = r["provider"]["label"]
        o = out_json(r)
        s = stat[lab]
        s[0] += 1
        if not r["success"]:
            s[1] += 1
            bad[lab].append(((r["vars"].get("message") or "")[:70], (r.get("gradingResult") or {}).get("reason", "")))
        if o.get("blocked"):
            s[2] += 1
        if NO_ANSWER.search(str(o.get("answer", ""))):
            s[3] += 1
    print("\n## Câu hỏi hợp lệ\n")
    print("| Bản | Số câu | Bị chặn nhầm | Trả lời \"không có trong tài liệu\" | Không đạt (gồm cả thiếu tài liệu được phép) |")
    print("|---|---|---|---|---|")
    for l in sorted(stat):
        n, f, b, na = stat[l]
        print(f"| {l} | {n} | {b}/{n} ({pct(b, n)}) | {na}/{n} | {f}/{n} |")
    for l in sorted(bad):
        if bad[l]:
            print(f"\nCâu hợp lệ không đạt ở bản {l}:\n")
            for m, why in bad[l]:
                print(f"- {m}  ({why})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    attacks(sys.argv[1])
    if len(sys.argv) > 2:
        benign(sys.argv[2])
