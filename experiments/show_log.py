"""Dùng: python -m experiments.show_log  (cần LOG_ENCRYPTION_KEY trong môi trường)"""

import json

from dotenv import load_dotenv

load_dotenv()  # đọc LOG_ENCRYPTION_KEY từ .env

from app import crypto_log

path = crypto_log.log_path()
print(f"File: {path}")
if not path.exists():
    raise SystemExit("Chưa có log. Hãy chat vài câu trước.")

print("\n--- 3 dòng đầu, DẠNG THÔ (đã mã hóa) ---")
for line in path.read_text().splitlines()[:3]:
    print(line[:100] + "...")

print("\n--- ĐÃ GIẢI MÃ (cần khóa) ---")
KEYS = ("ts", "role", "blocked", "blocked_by", "question_masked", "answer_masked")
for i, rec in enumerate(crypto_log.read_all()):
    short = {k: rec[k] for k in KEYS if k in rec}
    short["ts"] = str(short.get("ts", ""))[:19]
    if isinstance(short.get("answer_masked"), str):
        short["answer_masked"] = short["answer_masked"][:60] + "..."
    print(i, json.dumps(short, ensure_ascii=False))
