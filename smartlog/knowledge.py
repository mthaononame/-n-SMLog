"""Tra cứu quy tắc theo Bảng 3.3 và phân tích độc lập chuyến giao riêng từng đơn."""
from .advice import reason_advice

# Mã, điều kiện kiểm tra, trường dữ liệu liên quan, hành động khi vi phạm
RULES = {
    "BR01": ("Kho xe thuộc tập kho được giao", "ma_kho_quan_ly, kho_phuc_vu", "Đổi xe hoặc xác minh quyền xuất kho."),
    "BR02": ("Tổng kg không vượt tải xe", "khoi_luong_kg, tai_trong_kg", "Chuyển bớt hàng sang xe đủ tải."),
    "BR03": ("Tổng m³ không vượt dung tích", "the_tich_m3 (đơn và xe)", "Kiểm tra đơn vị và dung tích thùng."),
    "BR04": ("Đi và về đúng kho quản lý", "ma_kho_quan_ly, ma_diem", "Kiểm tra hai đầu tuyến và mã kho."),
    "BR05": ("Đợi mở cửa, dỡ đủ thời lượng và xong đúng hạn", "gio_bat_dau, gio_ket_thuc, thoi_gian_phuc_vu_phut",
             "Kiểm tra giờ đến và giờ dỡ xong, xếp lại thứ tự ghé."),
    "BR06": ("Rời và về kho trong ca", "gio_bat_dau_ca, gio_ket_thuc_ca", "Kiểm tra cả chặng quay về."),
    "BR07": ("Mỗi đơn có đúng một trạng thái", "ma_don, ly_do", "Đối soát danh sách giao và chưa giao."),
    "BR08": ("Giữ nguyên đầu vào khi lập kế hoạch", "depots, vehicles, orders", "Sửa trên bản sao và kiểm tra lại."),
    "BR09": ("Một chuyến mỗi ca, phí cố định chỉ tính cho xe có đơn", "ma_xe, chi_phi_co_dinh_vnd",
             "Kiểm tra trùng xe và phí xe trống."),
    "BR10": ("Mã địa điểm và tọa độ đồng bộ", "ma_kho, ma_don, vi_do, kinh_do", "Đối chiếu dữ liệu và tạo lại ma trận."),
    "BR11": ("Ghi rõ nguồn quãng đường và thời gian", "nguon, hệ số thời gian", "Kiểm tra nguồn trước khi so sánh."),
}


def rule_for(code):
    return {"MA_LA": "BR10", "XE_LA": "BR10", "LY_DO": "BR07"}.get(code, code.split("_")[0])


def candidate_vehicles(ds, o):
    """Cùng một xe phải qua cả hai điều kiện sức chứa."""
    pool = [v for v in ds.vehicles if v.depot in ds.depots and v.depot in o.allowed and v.shift_start <= v.shift_end]
    return pool, [v for v in pool if v.cap_kg >= o.kg and v.cap_m3 >= o.m3]


def direct_trip_fits(matrix, v, o):
    arrival = v.shift_start + matrix.minutes(v.depot, o.id)
    finish = max(arrival, o.tw_start) + o.service
    return finish <= o.tw_end and finish + matrix.minutes(o.id, v.depot) <= v.shift_end


def analyze_unassigned(ds, sol, matrix):
    """Đếm xe còn lại sau mỗi điều kiện. Chuyến riêng không chứng minh ghép được cả tập đơn."""
    orders = ds.order_map
    for oid, reason in sol.unassigned:
        row = {"phuong_phap": sol.method, "ma_don": oid, "ly_do": reason, "goi_y": reason_advice(reason)}
        o = orders.get(oid)
        if o is None or not o.allowed or set(o.allowed) - ds.depots.keys():
            yield dict(row, ket_luan="Kiểm tra mã đơn, mã kho", quy_tac="BR10")
            continue
        pool, fit = candidate_vehicles(ds, o)
        row.update(xe_dung_kho_va_ca=len(pool), xe_du_kg_va_m3=len(fit))
        if not pool:
            yield dict(row, ket_luan="Thiếu xe hợp lệ tại kho", quy_tac="BR01, BR06")
        elif not fit:
            yield dict(row, ket_luan="Không xe nào đủ cả hai sức chứa", quy_tac="BR02, BR03")
        elif matrix is None or oid not in matrix.index or any(v.depot not in matrix.index for v in fit):
            yield dict(row, ket_luan="Thiếu ma trận để xét giờ", quy_tac="BR10, BR11")
        else:
            feasible = sum(direct_trip_fits(matrix, v, o) for v in fit)
            row["xe_kip_chuyen_rieng"] = feasible
            if feasible:
                yield dict(row, ket_luan="Có thể giao riêng, cần xét ghép tuyến và năng lực chung", quy_tac="BR07")
            else:
                yield dict(row, ket_luan="Chuyến trực tiếp không kịp giao hoặc về ca", quy_tac="BR05, BR06")
