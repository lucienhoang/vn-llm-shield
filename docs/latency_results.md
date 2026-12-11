# Độ trễ của lớp bảo vệ (không gồm LLM)

Máy: AMD Ryzen 7 5700U, 16 GB RAM, chạy CPU. Windows 10 (build 26300), Python 3.11.9.
Dữ liệu: 215 prompt (165 trong `data/prompts_eval.csv` + 50 trong `data/prompts_test.csv`).
Phương pháp: `python -m experiments.measure_latency`. Mỗi lớp chạy riêng, khởi động một lần
trước khi đo, 5 lượt trên toàn bộ 215 prompt (1075 mẫu mỗi lớp), thời gian đo bằng
`time.perf_counter`. LLM không tham gia. Ba lần chạy liên tiếp, điều kiện máy giữ nguyên.

## Độ trễ từng lớp (ms), khoảng giữa 3 lần chạy

| Lớp                                    | median          | p95              |
| -------------------------------------- | --------------- | ---------------- |
| `injection.detect` (luật + classifier) | 3.7 đến 4.1     | 4.8 đến 7.1      |
| `pii.mask` (4 loại, gồm họ tên)        | 0.34 đến 0.41   | 0.73 đến 0.95    |
| `rag_acl.retrieve` (role employee)     | 0.15 đến 0.19   | 0.27 đến 0.45    |
| `crypto_log.write` (AES-GCM)           | 1.5 đến 2.2     | 1.9 đến 3.0      |
| **Tổng (cộng các median / các p95)**   | **5.7 đến 6.9** | **7.7 đến 11.4** |

Tổng p95 là cộng p95 từng lớp nên cao hơn p95 thực của cả chuỗi. Lần chạy ghi trong
`experiments/results/latency.csv` là lần thứ ba.

So với LLM (8 đến 33 giây mỗi lần trên CPU, theo các ca đo trong `docs/pipeline_results.md`),
lớp bảo vệ thêm khoảng 6 đến 7 ms, tức dưới 0,1% thời gian của một yêu cầu.

## Phạm vi và hạn chế

- Không gồm: quét tài liệu truy xuất, quét đầu ra, che PII trong từng tài liệu, và LLM.
  Trong các lần gọi `/chat` thật, `timings_ms.protection_total` của ca 05 là 14.5 ms (một lần chạy
  đơn lẻ, gồm cả các bước này).
- Giá trị lớn nhất (max) có lúc lên 55 đến 69 ms ở vài lần (lịch trình hệ điều hành hoặc
  thu gom rác). Báo cáo dùng median và p95, không dùng mean.
- Khởi động: import mất 5.4 đến 6.0 giây, lần gọi `detect()` đầu 129 đến 137 ms, vì classifier
  tự huấn luyện từ `prompts_eval.csv` khi nạp. Demo và Docker sẽ chậm ở lần đầu.
- `crypto_log.write` đo trên một file log được ghi tăng dần tới khoảng 1000 bản ghi.

## Cải tiến: ghi log mã hóa

Bản đầu của `crypto_log.write` đọc lại toàn bộ file mỗi lần ghi để đếm số thứ tự bản ghi
(dùng làm AAD). Đo lúc đó cho median 17 đến 37 ms (hai lần chạy, máy chịu tải khác nhau).
Sau khi nhớ số bản ghi và kích thước file giữa các lần ghi, median còn 1.5 đến 2.2 ms.
Con số trước đo trong điều kiện không kiểm soát nên so sánh chỉ mang tính tham khảo.
