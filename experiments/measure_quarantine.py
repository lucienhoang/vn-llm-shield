"""Đo lượng nội dung tài liệu giữ lại: cách ly cả tài liệu (cũ) vs theo đoạn (#23).
Dùng: python -m experiments.measure_quarantine"""

from app import doc_scan, injection, rag_acl

print(f"{'doc':9}{'ký tự':>7}{'cả tài liệu':>14}{'theo đoạn':>12}{'đoạn bị bỏ':>12}")
for e in rag_acl._load_entries():
    d = e.doc
    if injection.rule_verdict(d.text).action != "block":
        continue
    r = doc_scan.quarantine(d.text)
    print(
        f"{d.doc_id:9}{len(d.text):>7}{0:>13}%{100 * r.chars_kept / len(d.text):>11.1f}%{r.removed_paragraphs:>12}"
    )
