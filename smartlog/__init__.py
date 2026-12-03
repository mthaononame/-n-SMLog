# -*- coding: utf-8 -*-
"""Smart Logistics App - lõi xử lý: dữ liệu, kiểm tra, ma trận, phân xe, tối ưu tuyến, KPI, xuất kết quả."""
import sys
from pathlib import Path

__version__ = "1.0.0"
APP_NAME = "Smart Logistics App"

PKG_DIR = Path(__file__).resolve().parent
VENDOR_DIR = PKG_DIR / "vendor"
if str(VENDOR_DIR) not in sys.path:
    # Mã nguồn của các thành viên (TV1 validate_data, TV4 travel_*, TV5 kiem_tra_ket_qua) được dùng nguyên bản.
    sys.path.insert(0, str(VENDOR_DIR))


def app_root() -> Path:
    """Thư mục gốc của ứng dụng (cả khi chạy từ mã nguồn lẫn khi đóng gói bằng PyInstaller)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return PKG_DIR.parent
