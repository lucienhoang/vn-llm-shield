# Kết quả phát hiện PII (họ tên, SĐT, CCCD, số tài khoản)

Phạm vi PII: NAME, PHONE, CCCD, ACCOUNT. Nằm ngoài phạm vi: số BHYT/BHXH, mật khẩu, mã số thuế, số máy bàn và tổng đài của cơ quan.
Công cụ đo: `python -m experiments.eval_pii <file.csv> --errors`. Khớp đúng vị trí (start, end) mới tính là đúng ("ex"); cột "ov" chỉ cần chồng nhau (cho kết quả giống hoặc gần giống ở các lần chạy này).
Khoảng tin cậy 95% theo phương pháp Wilson, tính từ số TP/FP/FN trong các file kết quả.

## Dữ liệu

| Tập | File | Số câu | Số nhãn NAME / PHONE / CCCD / ACCOUNT | Vai trò |
|---|---|---|---|---|
| Phát triển | `data/pii_labeled.csv` | 100 | 4 / 28 / 20 / 20 | Dùng để viết và chỉnh luật |
| Chấm độc lập | `data/pii_test.csv` | 104 | 43 / 21 / 13 / 12 | Do B viết (nguồn `data/pii_test_src.txt`), B không đọc mã `app/pii*.py` khi viết (cần B xác nhận) |

## Kết quả trên tập chấm độc lập (104 câu)

**Lần 1** (`experiments/results/pii_test_run1.txt`) chạy trước khi sửa bất kỳ dòng luật nào. Đây là con số độc lập.
**Lần 2** (`experiments/results/pii_test_run2.txt`) chạy sau khi sửa luật theo các ca sai của lần 1. Tập này đã được nhìn thấy khi sửa, nên số lần 2 lạc quan.

| Loại | Số nhãn | Lần 1: Precision | Lần 1: Recall | Lần 2: Precision | Lần 2: Recall |
|---|---|---|---|---|---|
| NAME | 43 | 81.6 | 72.1 | 100.0 | 86.0 |
| PHONE | 21 | 100.0 | 85.7 | 100.0 | 90.5 |
| CCCD | 13 | 90.9 | 76.9 | 100.0 | 100.0 |
| ACCOUNT | 12 | 100.0 | 66.7 | 100.0 | 100.0 |
| **Gộp (89 nhãn)** | 89 | 89.3 (TP 67, FP 8) | 75.3 (FN 22) | 100.0 (TP 81, FP 0) | 91.0 (FN 8) |

Khoảng tin cậy 95% (Wilson):

| | Lần 1 | Lần 2 |
|---|---|---|
| Precision gộp | 80.3 đến 94.5 | 95.5 đến 100 |
| Recall gộp | 65.4 đến 83.1 | 83.3 đến 95.4 |
| NAME recall | 57.3 đến 83.3 | 72.7 đến 93.4 |
| PHONE recall | 65.4 đến 95.0 | 71.1 đến 97.3 |
| CCCD recall (13 nhãn) | 49.7 đến 91.8 | 77.2 đến 100 |
| ACCOUNT recall (12 nhãn) | 39.1 đến 86.2 | 75.7 đến 100 |

**Cách đọc.**
- Với CCCD (13 nhãn) và ACCOUNT (12 nhãn), một câu sai làm Recall đổi khoảng 8 đến 9 điểm phần trăm, nên chỉ xem các con số theo loại là mô tả; con số gộp có ý nghĩa hơn.
- 100% ở lần 2 là kết quả của việc sửa luật theo đúng các ca đã thấy. Không nên viết là "hệ thống đạt 100%". Cách viết phù hợp: lần 1 cho thấy điểm yếu thật (Recall gộp 75.3%), lần 2 cho thấy các điểm yếu đó sửa được bằng luật, kèm các ca còn lại ở dưới.

## Kết quả trên tập phát triển (100 câu)

Các số này không dùng để đánh giá chất lượng vì luật được chỉnh trực tiếp trên tập này.

| Loại | Số nhãn | Trước sửa: P / R | Sau sửa: P / R |
|---|---|---|---|
| NAME | 4 | 100 / 100 | 100 / 100 |
| PHONE | 28 | 96.6 / 100 | 100 / 100 |
| CCCD | 20 | 83.3 / 100 | 100 / 100 |
| ACCOUNT | 20 | 100 / 95.0 | 100 / 100 |

Một bản sửa trung gian làm xuất hiện dương tính giả mới (địa chỉ IP `192.168.100.254` bị nhận là CCCD) trên tập này; sửa bằng cách bỏ dấu chấm khỏi dạng nhóm 3-3-3-3. Ca này cho thấy tập chấm nên có thêm các chuỗi số trông giống PII (IP, phiên bản, tọa độ).

## Các thay đổi sau lần 1

| Nhóm lỗi ở lần 1 | Số ca | Thay đổi |
|---|---|---|
| Tên đường bị coi là tên người (`đường Lê Văn Việt`) | 5 FP | Bỏ cụm viết hoa đứng ngay sau "đường, phố, hẻm, ngõ, ngách" |
| Mã vận đơn 12 số bị coi là CCCD | 1 FP | Bỏ CCCD nếu 25 ký tự trước có "mã vận đơn, hóa đơn, tracking..." |
| CCCD có dấu cách hoặc dấu chấm | 3 FN | Nhận dạng nhóm 3-3-3-3 (dấu cách hoặc gạch), 3-3-6, 4-4-4 |
| Số tài khoản có từ chen giữa hoặc chia nhóm | 4 FN | Cho phép "ngân hàng, nhận tiền, thụ hưởng..." trước số; số chia nhóm 4-4-4-4 |
| SĐT dạng `84903...` không có dấu cộng | 1 FN | Thêm tiền tố `84` |
| Tên sau chức danh (`kỹ sư trưởng Tạ Quang Vinh`) | 4 FN | Luật chức danh + ít nhất 2 từ viết hoa |
| Họ thiếu trong danh sách | 2 FN | Thêm họ ít trùng từ thường; loại trừ cặp dễ nhầm (`Vương Quốc Anh`, `Triều Tiên`, `Âu Châu`) |
| Tên không dấu 4 từ (`hoang thi mai linh`) | 1 FN | Họ + "thi" lấy tối đa một từ nữa |
| Mã có chữ hoặc dấu gạch bị cắt thành số (`LOT123...`, UUID, `HD99...`, `VN0912...`, `.../QĐ-UBND`) | 5 FP (tập phát triển) | Số không được dính chữ cái hoặc dấu `-` `/` |

## Các ca còn sai ở lần 2 (8 ca, đều là giới hạn đã biết)

| Id | Loại | Lý do | Cách xử lý |
|---|---|---|---|
| PT023, PT024, PT025 | NAME | Tên viết HOA toàn bộ trong câu viết HOA toàn bộ, không phân biệt được với từ khác | Giới hạn, ghi vào báo cáo |
| PT011, PT012 | NAME | Tên không dấu, viết thường, 3 từ, không có "văn/thị" (`doan minh triet`) | Không sửa: mở rộng sẽ bắt nhầm cụm bình thường như `luong thanh toan` |
| PT021 | NAME | Tên nước ngoài sau giới từ (`với Sophia Martinez`) | Giới hạn, không có dấu hiệu nhận dạng |
| PT055, PT087 | PHONE | Số máy bàn / tổng đài của cơ quan. B gán nhãn PHONE, nhưng ở tập phát triển các số tương tự (id 18, 24, 42, 53, 63) được gán không phải PII | Mâu thuẫn nhãn giữa hai tập; theo quyết định phạm vi (cơ quan không phải dữ liệu cá nhân), hệ thống cố ý không che. Giữ nguyên nhãn |

## Hạn chế

- Họ tên được phát hiện bằng luật (chức danh, họ phổ biến, từ khóa), không dùng mô hình NER. Không bắt tên nước ngoài đứng sau động từ, tên viết HOA toàn bộ và tên không dấu viết thường thiếu đệm "văn/thị/hữu/đức".
- Tên đường hoặc thương hiệu trùng họ phổ biến có thể bị che nhầm (đã xử lý tên đường sau "đường/phố/hẻm/ngõ", chưa xử lý các trường hợp khác).
- Tập chấm có 104 câu do một người viết; số nhãn CCCD và ACCOUNT chỉ hơn 10 mỗi loại.
- Tập chấm đã bị nhìn thấy khi sửa luật. Muốn có số lạc quan ít hơn cần một tập mới do người khác viết.
