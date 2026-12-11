"""Dùng: python -m experiments.show_rag <role> "<câu hỏi>" """

import sys

from app.rag_acl import retrieve

role, query = sys.argv[1], " ".join(sys.argv[2:])
docs = retrieve(query, role)
print(f"role={role!r} query={query!r} -> {[d.doc_id for d in docs]}")
