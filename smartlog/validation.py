# -*- coding: utf-8 -*-
"""Kiểm tra dữ liệu đầu vào bằng chương trình validate_data.py của TV1 (dùng nguyên bản, không viết lại)."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List

import validate_data as _tv1  # smartlog/vendor/validate_data.py

# Cảnh báo W_FEAS_TIME của TV1 phải LẠC QUAN hơn quãng đường thực dùng để lập kế hoạch (chỉ cảnh báo khi đơn chắc
# chắn không kịp). Thời gian OSRM là thời gian chạy tự do, có cặp điểm nhanh gấp đôi giả định cũ 1,3 x đường chim bay
# ở 30 km/h; vì vậy ứng dụng đặt phép ước lượng thô thành đường chim bay ở 80 km/h (luôn nhanh hơn mọi tuyến OSRM
# trên sáu bộ dữ liệu). Mã của TV1 giữ nguyên, chỉ đổi hai hằng số khi gọi từ ứng dụng.
_tv1.ROAD_FACTOR = 1.0
_tv1.AVG_SPEED_KMH = 80.0

REPORT_HEADER = ["kich_ban", "muc_do", "file", "dong", "cot", "ma_loi", "noi_dung"]


@dataclass
class Issue:
    level: str      # ERROR | WARNING | INFO
    scenario: str
    file: str
    line: str
    column: str
    code: str
    message: str


def validate_folder(folder, scenario: str = "") -> List[Issue]:
    folder = Path(folder)
    # Tệp lưu bằng Excel vùng Việt Nam (dấu ';'): chương trình của TV1 đọc theo dấu ',' nên sẽ báo hàng loạt lỗi
    # "thiếu cột" gây hiểu nhầm. Báo một lỗi đúng nguyên nhân cho mỗi tệp và dừng ở đây.
    from .models import FIX_HINT, csv_format_problem
    fmt = []
    for name in ("depots.csv", "vehicles.csv", "orders.csv"):
        p = folder / name
        if p.is_file():
            msg = csv_format_problem(p)
            if msg and "chấm phẩy" in msg:
                fmt.append(Issue("ERROR", scenario or folder.name, name, "1", "", "E_DELIMITER", f"{msg} {FIX_HINT}"))
    if fmt:
        return fmt
    raw = _tv1.validate_folder(folder, scenario or folder.name)
    out = []
    for i in raw:
        out.append(Issue(i.level, i.scenario, i.file, str(i.line), i.column or "", i.code, i.message))
    order = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    out.sort(key=lambda x: order.get(x.level, 3))
    return out


_QUANTITY = re.compile(r"(?<![\w.,])(\d+(?:\.\d+)?) (kg|m3|km/h)\b")


def readable(message: str) -> str:
    """Thông báo của TV1 viết lại cho dễ đọc trên màn hình: số kiểu Việt Nam, m³, dấu > và -> thành chữ.
    Tệp báo cáo lưu ra (save_report) giữ nguyên văn."""
    def quantity(m):
        num = f"{float(m.group(1)):,.10g}".translate(str.maketrans(",.", ".,"))
        return f"{num} {m.group(2).replace('m3', 'm³')}"
    text = _QUANTITY.sub(quantity, message).replace(" -> ", ", ")
    return re.sub(r" > (?=tải trọng|thể tích|tổng )", ", vượt ", text)


def counts(issues: List[Issue]) -> dict:
    return {lv: sum(1 for i in issues if i.level == lv) for lv in ("ERROR", "WARNING", "INFO")}


def save_report(issues: List[Issue], path) -> Path:
    path = Path(path)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(REPORT_HEADER)
        if issues:
            for i in issues:
                w.writerow([i.scenario, i.level, i.file, i.line, i.column, i.code, i.message])
        else:
            w.writerow(["(tất cả)", "OK", "", "", "", "", "Không phát hiện lỗi hay cảnh báo"])
    return path
