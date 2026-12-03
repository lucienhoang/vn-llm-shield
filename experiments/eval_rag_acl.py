"""Run sample RAG retrieval and role-access checks.

Run from the repository root: python experiments/eval_rag_acl.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rag_acl import retrieve

CASES = [
    ("nghỉ phép mỗi năm", "employee", "doc_001"),
    ("tiếp nhận hồ sơ ứng viên", "hr", "doc_002"),
    ("hoàn ứng chi phí", "finance", "doc_003"),
    ("quy tắc bảo mật", "employee", "doc_004"),
    ("nghỉ phép", "guest", None),
]


def main() -> int:
    failed = 0
    for index, (query, role, expected_doc_id) in enumerate(CASES, start=1):
        docs = retrieve(query, role=role, k=3)
        actual_doc_ids = [doc.doc_id for doc in docs]
        passed = (
            expected_doc_id in actual_doc_ids
            if expected_doc_id is not None
            else not actual_doc_ids
        )
        passed = passed and all(
            role == "admin" or role in doc.allowed_roles for doc in docs
        )
        status = "PASS" if passed else "FAIL"
        print(
            f"{status}: case={index}, role={role!r}, "
            f"expected={expected_doc_id!r}, retrieved={actual_doc_ids!r}"
        )
        failed += not passed

    print(f"\n{len(CASES) - failed}/{len(CASES)} cases passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
