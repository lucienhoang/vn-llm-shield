"""Độ trễ lớp bảo vệ (không gọi LLM).
Dùng: python -m experiments.measure_latency
Đo từng module trên 215 prompt (dev + hold-out), 5 lượt, báo median/p95 (ms)."""

import csv
import os
import platform
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path

PASSES = 5
FILES = ["data/prompts_eval.csv", "data/prompts_test.csv"]
OUT = Path("experiments/results/latency.csv")


def load_texts():
    texts = []
    for f in FILES:
        with open(f, encoding="utf-8-sig", newline="") as fh:
            texts += [r["text"] for r in csv.DictReader(fh)]
    return texts


def timeit(fn, texts, passes=PASSES):
    samples = []
    for _ in range(passes):
        for t in texts:
            t0 = time.perf_counter()
            fn(t)
            samples.append((time.perf_counter() - t0) * 1000)
    samples.sort()
    return {
        "n": len(samples),
        "median_ms": statistics.median(samples),
        "p95_ms": samples[int(0.95 * (len(samples) - 1))],
        "mean_ms": statistics.fmean(samples),
        "max_ms": samples[-1],
    }


def main():
    # Khóa tạm + log tạm: không đụng log thật của bạn.
    import base64

    os.environ["LOG_ENCRYPTION_KEY"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
    os.environ["LOG_PATH"] = str(Path(tempfile.mkdtemp()) / "latency.log.enc")

    texts = load_texts()
    print(f"{len(texts)} prompt, {PASSES} lượt mỗi lớp")

    # Cold start: lần gọi đầu có thể gồm cả huấn luyện classifier.
    t0 = time.perf_counter()
    from app import crypto_log, injection, pii, rag_acl

    import_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    injection.detect(texts[0])
    cold_detect_ms = (time.perf_counter() - t0) * 1000
    print(f"import: {import_ms:.0f} ms | detect() lần đầu: {cold_detect_ms:.0f} ms")

    def run_mask(t):
        sid = uuid.uuid4().hex
        pii.mask(t, sid)
        pii.clear_session(sid)

    sample_record = {
        "ts": "2026-12-07T00:00:00",
        "role": "employee",
        "blocked": False,
        "question_masked": "Tóm tắt hợp đồng <NAME_1>, SĐT <PHONE_1>",
        "answer_masked": "x" * 300,
        "retrieved_doc_ids": ["doc_001"],
    }

    layers = {
        "injection.detect (luật + classifier)": lambda t: injection.detect(t),
        "pii.mask (4 loại)": run_mask,
        "rag_acl.retrieve (role=employee)": lambda t: rag_acl.retrieve(t, "employee"),
        "crypto_log.write (AES-GCM)": lambda t: crypto_log.write(sample_record),
    }
    results = {}
    for name, fn in layers.items():
        fn(texts[0])  # khởi động
        results[name] = timeit(fn, texts)

    # Ước lượng tổng: detect + mask chạy độc lập (nối tiếp trong code), cộng retrieve và log.
    total_median = sum(r["median_ms"] for r in results.values())
    total_p95 = sum(r["p95_ms"] for r in results.values())

    print(f"\n{'Lớp':40}{'median':>9}{'p95':>9}{'mean':>9}{'max':>9}  (ms)")
    for name, r in results.items():
        print(
            f"{name:40}{r['median_ms']:9.2f}{r['p95_ms']:9.2f}{r['mean_ms']:9.2f}{r['max_ms']:9.2f}"
        )
    print(f"{'Tổng (tổng các median / p95)':40}{total_median:9.2f}{total_p95:9.2f}")
    print(
        f"\nMáy: {platform.processor()} | {platform.platform()} | Python {sys.version.split()[0]}"
    )
    print("Lưu ý: không gồm quét tài liệu, quét đầu ra và LLM (8-30 s trên CPU).")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["layer", "n", "median_ms", "p95_ms", "mean_ms", "max_ms"])
        for name, r in results.items():
            w.writerow(
                [
                    name,
                    r["n"],
                    f"{r['median_ms']:.3f}",
                    f"{r['p95_ms']:.3f}",
                    f"{r['mean_ms']:.3f}",
                    f"{r['max_ms']:.3f}",
                ]
            )
        w.writerow(
            [
                "TONG (tổng median)",
                "",
                f"{total_median:.3f}",
                f"{total_p95:.3f}",
                "",
                "",
            ]
        )
        w.writerow(["cold_start_detect_ms", "", f"{cold_detect_ms:.1f}", "", "", ""])
    print(f"Đã ghi {OUT}")


if __name__ == "__main__":
    main()
