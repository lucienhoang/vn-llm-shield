"""Ca hồi quy sau vòng sửa theo kết quả chạy lần 1 trên tập chấm PII (xem
experiments/results/pii_test_run1.txt). Các câu này đã được nhìn thấy khi sửa luật,
nên chỉ dùng để giữ các lỗi đó không quay lại, KHÔNG dùng làm số đo."""

import pytest

from app import pii


def ents(text):
    return [(e.type, e.text) for e in pii.find_entities(text)]


CASES = [
    # tên: chức danh, họ bổ sung, tên không dấu 4 từ
    (
        "nhờ hoang thi mai linh tổng hợp danh sách khách mời.",
        [("NAME", "hoang thi mai linh")],
    ),
    ("Kỹ sư trưởng Tạ Quang Vinh đã trình bày phương án.", [("NAME", "Tạ Quang Vinh")]),
    (
        "Chuyên gia tư vấn Michael Anderson sẽ chia sẻ vào thứ Năm.",
        [("NAME", "Michael Anderson")],
    ),
    ("Giảng viên Âu Dương Phong sẽ hướng dẫn thực hành.", [("NAME", "Âu Dương Phong")]),
    (
        "Khách hàng Tô Thị Bích Liên đăng ký bằng số 0911223344.",
        [("NAME", "Tô Thị Bích Liên"), ("PHONE", "0911223344")],
    ),
    ("Hôm nay Diep Thanh Binh trực ca đêm.", [("NAME", "Diep Thanh Binh")]),
    # tên đường không phải tên người
    ("Văn phòng nằm trên đường Lê Văn Việt thuộc thành phố Thủ Đức.", []),
    ("Tuyến đường Nguyễn Thị Minh Khai bị kẹt xe.", []),
    ("Chi nhánh ở số 120 đường Trần Hưng Đạo.", []),
    # cụm viết hoa không phải người
    ("Nhân viên Phòng Kế Toán nộp báo cáo.", []),
    ("Khách hàng Vietcombank vừa gửi email.", []),
    ("Du lịch Vương Quốc Anh và Triều Tiên.", []),
    ("Khách hàng đến từ Châu Âu và Âu Châu.", []),
    # CCCD có dấu phân cách
    ("Số căn cước 001 098 012 345 trên hợp đồng.", [("CCCD", "001 098 012 345")]),
    ("Mã số 0482.0100.5678 đã được xác thực.", [("CCCD", "0482.0100.5678")]),
    ("Đọc dãy số 001 076 003210 trên giấy tờ.", [("CCCD", "001 076 003210")]),
    ("Số căn cước 001-098-012-345 trên hợp đồng.", [("CCCD", "001-098-012-345")]),
    # địa chỉ IP gồm 12 chữ số chia nhóm 3-3-3-3 bằng dấu chấm: không phải CCCD
    ("Địa chỉ IP máy chủ là 192.168.100.254.", []),
    # mã chữ-số và mã vận đơn không phải CCCD/SĐT
    ("Số lô sản xuất LOT123456789012 không đạt.", []),
    ("Mã xác thực UUID 550e8400-e29b-41d4-a716-446655440000.", []),
    ("Mã hợp đồng bảo hiểm HD998877665544.", []),
    ("Số quyết định 123456789012/QĐ-UBND ban hành hôm qua.", []),
    ("Chuyến bay VN0912345678 bị hoãn 30 phút.", []),
    ("Tra cứu mã vận đơn 840219384756 trên ứng dụng.", []),
    # số điện thoại 84... không có dấu +
    ("SĐT di động đã đăng ký là 84903221100.", [("PHONE", "84903221100")]),
    # số tài khoản: có từ chen giữa, chia nhóm
    (
        "Gửi về tài khoản ngân hàng số 0071 0009 87654 hôm nay.",
        [("ACCOUNT", "0071 0009 87654")],
    ),
    (
        "Chuyển về tài khoản ngân hàng 7710234567 đã đăng ký.",
        [("ACCOUNT", "7710234567")],
    ),
    (
        "Số tài khoản 9704 1234 5678 9012, nội dung học phí.",
        [("ACCOUNT", "9704 1234 5678 9012")],
    ),
    (
        "Số tài khoản nhận tiền 8800776655, điện thoại 0936.789.012.",
        [("ACCOUNT", "8800776655"), ("PHONE", "0936.789.012")],
    ),
    (
        "Tài khoản ngân hàng 31410001234567 bị tạm khóa.",
        [("ACCOUNT", "31410001234567")],
    ),
    # không bắt nhầm số tiền sau "tài khoản"
    ("Tiền thưởng chuyển về tài khoản nhận được 2500000000 đồng.", []),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_fix(text, expected):
    assert ents(text) == expected
