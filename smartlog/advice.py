# -*- coding: utf-8 -*-
"""Gợi ý cách xử lý bằng lời cho đơn chưa giao và cho từng mã lỗi của trang Kiểm tra dữ liệu.

Chỉ chứa câu chữ, không phụ thuộc PyQt, để giao diện, tệp xuất và kiểm thử dùng chung.
"""
from __future__ import annotations

DEFAULT_REASON = "Xem lại dữ liệu của đơn và đội xe."
DEFAULT_ISSUE = "Xem nội dung lỗi, sửa ô tương ứng trong tệp rồi kiểm tra lại."

# So theo phần đầu của lý do do solution.diagnose, solver.solve_ortools và baseline.solve_first_fit sinh ra.
REASON_ADVICE = [
    ("Không có xe đồng thời", "Chọn một xe đáp ứng cả kg và m³ tại kho được phép, hoặc thỏa thuận tách lô."),
    ("Dữ liệu:", "Sửa cột Kho được giao của đơn này trong tệp đơn hàng."),
    ("Dữ liệu có giá trị không phải số", "Sửa các ô không phải số của những đơn, xe được nêu trong lý do."),
    ("Không có xe nào thuộc kho", "Thêm xe cho kho này, hoặc cho phép kho khác giao đơn."),
    ("Không có xe hợp lệ", "Kiểm tra tệp xe: cần có xe, đúng mã kho, giờ bắt đầu ca trước giờ kết thúc ca."),
    ("Ma trận thiếu địa điểm", "Tính lại quãng đường để có đủ mọi kho và điểm giao."),
    ("Thiếu tải trọng", "Tách đơn thành nhiều chuyến, hoặc dùng xe tải lớn hơn."),
    ("Thiếu thể tích", "Tách đơn thành nhiều chuyến, hoặc dùng xe thùng lớn hơn."),
    ("Khung giờ", "Liên hệ khách để nới giờ nhận hàng (khung hiện tại ngắn hơn thời gian dỡ)."),
    ("Không kịp khung giờ", "Nới giờ nhận hàng, cho xe xuất phát sớm hơn, hoặc giao từ kho gần hơn."),
    ("Thiếu năng lực đội xe", "Thêm xe, hoặc dời bớt đơn sang ngày khác."),
    ("Không xếp được", "Thêm xe, hoặc nới giờ nhận hàng của đơn này."),
    ("First-Fit:", "Dùng phương án ILS để xếp lại các đơn, hoặc thêm xe."),
]

ISSUE_ADVICE = {
    # tệp và cột
    "E_FILE_MISSING": "Thêm tệp còn thiếu vào thư mục dữ liệu, đặt đúng tên tệp.",
    "E_FILE_EMPTY": "Tệp đang trống: nhập dòng tiêu đề và dữ liệu, hoặc chọn lại tệp đúng.",
    "E_ENCODING": "Mở lại dữ liệu, chọn 'Chuyển về định dạng chuẩn', hoặc lưu lại kiểu CSV UTF-8.",
    "E_DELIMITER": "Mở lại dữ liệu, chọn 'Chuyển về định dạng chuẩn' để đổi sang dấu phẩy.",
    "E_COLUMN_MISSING": "Thêm cột còn thiếu vào tệp, ghi đúng tên cột ở dòng tiêu đề.",
    "E_COLUMN_DUP": "Xóa hoặc đổi tên cột bị trùng, chỉ giữ lại một cột.",
    "E_FIELD_COUNT": "Sửa dòng cho đủ số ô; địa chỉ có dấu phẩy thì đặt trong dấu nháy kép.",
    "E_NO_DATA": "Nhập ít nhất một dòng dữ liệu bên dưới dòng tiêu đề.",
    "W_NO_BOM": "Nên lưu lại kiểu CSV UTF-8 trong Excel để tiếng Việt không bị lỗi chữ.",
    "W_COLUMN_EXTRA": "Xóa cột thừa nếu không dùng; nếu gõ nhầm thì sửa lại tên cột.",
    "W_COLUMN_ORDER": "Nên xếp lại các cột theo đúng thứ tự của tệp mẫu.",
    "W_BLANK_LINE": "Xóa dòng trống này.",
    # giá trị trong ô
    "E_EMPTY": "Điền giá trị vào ô đang trống.",
    "E_NOT_NUMBER": "Sửa thành số, dùng dấu chấm cho phần thập phân (ví dụ 12.5).",
    "E_NOT_INTEGER": "Sửa thành số phút nguyên (ví dụ 10).",
    "E_NON_POSITIVE": "Sửa thành số lớn hơn 0.",
    "E_NEGATIVE": "Sửa thành số từ 0 trở lên.",
    "E_TIME_FORMAT": "Sửa giờ về dạng HH:MM, từ 00:00 đến 23:59 (ví dụ 08:30).",
    "E_TIME_ORDER": "Sửa lại giờ để giờ kết thúc sau giờ bắt đầu.",
    "E_DUP_ID": "Đổi mã ở một trong hai dòng, hoặc xóa dòng bị lặp.",
    "E_REF_DEPOT": "Sửa thành mã kho có trong tệp kho, hoặc thêm kho đó vào tệp kho.",
    "W_WHITESPACE": "Xóa khoảng trắng thừa ở đầu hoặc cuối ô.",
    "W_ID_FORMAT": "Nên đổi mã theo mẫu K01 (kho), V01 (xe), D01 (đơn).",
    "W_DEPOT_REPEAT": "Xóa mã kho bị lặp, mỗi kho chỉ ghi một lần.",
    # tọa độ
    "E_COORD_RANGE": "Sửa lại tọa độ; kiểm tra xem có đảo nhầm vĩ độ và kinh độ không.",
    "E_COORD_ZERO": "Thay tọa độ (0, 0) bằng vĩ độ, kinh độ thật của địa điểm.",
    "W_COORD_OUTSIDE_HCM": "Kiểm tra lại vĩ độ, kinh độ; giữ nguyên nếu địa điểm ở ngoài TP.HCM.",
    "W_DEPOT_SAME_COORD": "Kiểm tra tọa độ hai kho; sửa lại nếu không cùng một chỗ.",
    "I_SAME_LOCATION": "Không cần sửa.",
    # khả năng giao hàng
    "W_WINDOW_TOO_SHORT": "Nới giờ nhận hàng cho dài hơn thời gian dỡ, hoặc giảm thời gian dỡ.",
    "W_FEAS_NO_VEHICLE": "Thêm xe cho kho này, hoặc cho phép kho khác giao đơn.",
    "W_FEAS_ORDER_TOO_HEAVY": "Tách thành nhiều đơn nhẹ hơn, hoặc thêm xe có tải trọng lớn hơn.",
    "W_FEAS_ORDER_TOO_BULKY": "Tách thành nhiều đơn nhỏ hơn, hoặc thêm xe có thùng lớn hơn.",
    "W_FEAS_TIME": "Nới giờ nhận hàng, đổi giờ ca xe, hoặc giao từ kho gần hơn.",
    "W_FEAS_FLEET_WEIGHT": "Thêm xe, dùng xe tải lớn hơn, hoặc dời bớt đơn sang ngày khác.",
    "W_FEAS_FLEET_VOLUME": "Thêm xe, dùng xe thùng lớn hơn, hoặc dời bớt đơn sang ngày khác.",
    # tệp giải thích cột
    "W_DOC_MISSING": "Thêm dòng giải thích cho cột này vào tệp giai_thich_cot.csv.",
    "W_DOC_STALE": "Xóa dòng mô tả cột này trong giai_thich_cot.csv, hoặc sửa lại tên cột.",
}

# Câu cụ thể hơn khi cùng một mã lỗi nhưng cách sửa tùy theo cột.
COLUMN_ADVICE = {
    ("E_EMPTY", "kho_phuc_vu"): "Điền mã kho được giao đơn này; nhiều kho thì cách nhau bằng dấu chấm phẩy.",
    ("E_REF_DEPOT", "kho_phuc_vu"): "Sửa thành mã kho có trong tệp kho; nhiều kho cách nhau bằng một dấu chấm phẩy.",
    ("E_TIME_ORDER", "gio_ket_thuc_ca"): "Sửa giờ ca xe để giờ kết thúc ca sau giờ bắt đầu ca.",
    ("E_TIME_ORDER", "gio_ket_thuc"): "Sửa giờ nhận hàng để giờ kết thúc sau giờ bắt đầu.",
}


def reason_advice(reason: str) -> str:
    """Cách xử lý cho lý do một đơn chưa được giao."""
    for key, text in REASON_ADVICE:
        if reason.startswith(key):
            return text
    return DEFAULT_REASON


def issue_advice(code: str, column: str = "") -> str:
    """Cách xử lý cho một mã lỗi kiểm tra dữ liệu; `column` là tên cột gốc trong tệp (có thể để trống)."""
    text = COLUMN_ADVICE.get((code, column)) or ISSUE_ADVICE.get(code)
    if text:
        return text
    return "Không cần sửa." if code.startswith("I_") else DEFAULT_ISSUE
