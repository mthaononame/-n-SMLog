# -*- coding: utf-8 -*-
"""Mô hình dữ liệu và đọc CSV theo đúng cấu trúc cột trong DATA_GUIDE.md của TV1."""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

DEFAULT_FIXED_COST = 800_000.0   # VND/xe/ca - giả định thử nghiệm của nhóm
DEFAULT_COST_KM = 12_000.0       # VND/km - giả định thử nghiệm của nhóm

DEPOT_COLS = ["ma_kho", "ten_kho", "dia_chi", "vi_do", "kinh_do"]
VEHICLE_COLS = ["ma_xe", "ma_kho_quan_ly", "tai_trong_kg", "the_tich_m3", "gio_bat_dau_ca",
                "gio_ket_thuc_ca", "chi_phi_vnd_km", "chi_phi_co_dinh_vnd"]
ORDER_COLS = ["ma_don", "ten_khach_hang", "dia_chi", "vi_do", "kinh_do", "khoi_luong_kg", "the_tich_m3",
              "thoi_gian_phuc_vu_phut", "gio_bat_dau", "gio_ket_thuc", "kho_phuc_vu"]


class DataLoadError(Exception):
    """Không đọc được dữ liệu (thiếu tệp, thiếu cột, sai định dạng). Thông báo nêu rõ tệp, dòng, cột.

    `fixable=True`: lỗi định dạng tệp (bảng mã, dấu phân cách) mà datasets.normalize_folder sửa tự động được."""

    def __init__(self, message: str, fixable: bool = False):
        super().__init__(message)
        self.fixable = fixable


FIX_HINT = ("Cách sửa: bấm 'Chuyển về định dạng chuẩn' (bản gốc được giữ lại), hoặc mở tệp bằng Excel, chọn "
            "Save As, kiểu tệp 'CSV UTF-8 (Comma delimited)'.")


def csv_format_problem(path: Path) -> Optional[str]:
    """Phát hiện tệp CSV lưu sai định dạng thường gặp khi dùng Excel trên máy cài tiếng Việt:
    không phải UTF-8 (Windows-1258) hoặc dùng dấu chấm phẩy làm dấu phân cách. Trả về mô tả lỗi hoặc None."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return (f"{Path(path).name}: tệp không lưu theo bảng mã UTF-8 nên chữ có dấu bị hỏng "
                "(thường do Excel lưu kiểu 'CSV (Comma delimited)' theo bảng mã Windows).")
    first = text.splitlines()[0] if text.strip() else ""
    if first.count(";") > first.count(","):
        return (f"{Path(path).name}: tệp dùng dấu chấm phẩy (;) để phân cách cột và có thể dùng dấu phẩy thập phân "
                "(Excel trên máy cài vùng Việt Nam), trong khi phần mềm cần dấu phẩy (,) và dấu chấm thập phân.")
    return None


# ----------------------------------------------------------------------------- thời gian
def parse_hhmm(text: str) -> int:
    """'07:30' -> 450 (phút từ 00:00)."""
    s = str(text).strip()
    h, m = s.split(":")[:2]
    h, m = int(h), int(m)
    if not (0 <= h <= 24 and 0 <= m < 60) or (h == 24 and m > 0):   # tối đa 24:00 (hết ngày)
        raise ValueError(s)
    return h * 60 + m


def fmt_hhmm(minutes: float) -> str:
    """450 -> '07:30'. Làm tròn LÊN phút để không bao giờ hiển thị sớm hơn thực tế."""
    m = int(math.ceil(minutes - 1e-9))
    return f"{m // 60:02d}:{m % 60:02d}"


def fmt_num(x: float, nd: Optional[int] = None) -> str:
    """Số kiểu Việt Nam với nd chữ số thập phân; không ghi nd thì bỏ phần thừa: 2900 -> '2.900', 7.25 -> '7,25'."""
    s = f"{x:,.{3 if nd is None else nd}f}"
    if nd is None:
        s = s.rstrip("0").rstrip(".")
    return s.translate(str.maketrans(",.", ".,"))


# ----------------------------------------------------------------------------- thực thể
@dataclass
class Depot:
    id: str
    name: str
    address: str
    lat: float
    lon: float


@dataclass
class Vehicle:
    id: str
    depot: str
    cap_kg: float
    cap_m3: float
    shift_start: int
    shift_end: int
    cost_km: float
    fixed_cost: float


@dataclass
class Order:
    id: str
    name: str
    address: str
    lat: float
    lon: float
    kg: float
    m3: float
    service: int
    tw_start: int
    tw_end: int
    allowed: List[str]

    @property
    def window_text(self) -> str:
        return f"{fmt_hhmm(self.tw_start)}-{fmt_hhmm(self.tw_end)}"


@dataclass
class Dataset:
    name: str
    folder: Path
    depots: Dict[str, Depot]
    vehicles: List[Vehicle]
    orders: List[Order]
    notes: List[str] = field(default_factory=list)

    # ---- tra cứu
    @property
    def order_map(self) -> Dict[str, Order]:
        return {o.id: o for o in self.orders}

    @property
    def vehicle_map(self) -> Dict[str, Vehicle]:
        return {v.id: v for v in self.vehicles}

    def location_ids(self) -> List[str]:
        return list(self.depots) + [o.id for o in self.orders]

    def coords(self, loc_id: str):
        if loc_id in self.depots:
            d = self.depots[loc_id]
            return d.lat, d.lon
        o = self.order_map[loc_id]
        return o.lat, o.lon

    # ---- tổng hợp
    def totals(self) -> dict:
        tk = sum(o.kg for o in self.orders)
        tm = sum(o.m3 for o in self.orders)
        ck = sum(v.cap_kg for v in self.vehicles)
        cm = sum(v.cap_m3 for v in self.vehicles)
        out = {"so_kho": len(self.depots), "so_xe": len(self.vehicles), "so_don": len(self.orders),
               "tong_kg": tk, "tong_m3": tm, "nang_luc_kg": ck, "nang_luc_m3": cm}
        out.update(lower_bound_vehicles(self))
        return out


def lower_bound_vehicles(ds: Dataset) -> dict:
    """Cận dưới số xe (công thức K_min trong báo cáo). Với đội xe không đồng nhất, dùng các xe lớn nhất trước:
    số xe tối thiểu k sao cho tổng k tải trọng lớn nhất >= tổng khối lượng (tương tự cho thể tích)."""
    def need(total, caps):
        caps = sorted(caps, reverse=True)
        acc = 0.0
        for k, c in enumerate(caps, start=1):
            acc += c
            if acc + 1e-9 >= total:
                return k
        return None  # vượt cả đội xe
    tk = sum(o.kg for o in ds.orders)
    tm = sum(o.m3 for o in ds.orders)
    nk = need(tk, [v.cap_kg for v in ds.vehicles]) if ds.vehicles else None
    nm = need(tm, [v.cap_m3 for v in ds.vehicles]) if ds.vehicles else None
    # khi đội xe đồng nhất có thể tính chính xác ceil(tổng / Q) kể cả khi vượt số xe hiện có
    same = len({(v.cap_kg, v.cap_m3) for v in ds.vehicles}) == 1
    if same:
        q, w = ds.vehicles[0].cap_kg, ds.vehicles[0].cap_m3
        nk = math.ceil(tk / q - 1e-9)
        nm = math.ceil(tm / w - 1e-9)
    kmin = None if (nk is None or nm is None) else max(nk, nm)
    return {"kmin_kg": nk, "kmin_m3": nm, "kmin": kmin}


# ----------------------------------------------------------------------------- đọc CSV
def _read_csv(path: Path, required: List[str]) -> List[dict]:
    if not path.is_file():
        raise DataLoadError(f"Không tìm thấy tệp {path.name} trong thư mục {path.parent}")
    problem = csv_format_problem(path)
    if problem:
        raise DataLoadError(f"{problem}\n{FIX_HINT}", fixable=True)
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
        header = [h.strip() for h in (rows[0].keys() if rows else []) if h is not None]
    if not rows:
        raise DataLoadError(f"{path.name}: tệp rỗng")
    missing = [c for c in required if c not in header]
    if missing:
        raise DataLoadError(f"{path.name}: thiếu cột {', '.join(missing)}")
    return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in rows]


def _num(row, col, fname, line):
    try:
        x = float(row[col].replace(",", "."))
    except (ValueError, AttributeError):
        raise DataLoadError(f"{fname} dòng {line}, cột {col}: '{row.get(col)}' không phải số") from None
    if not math.isfinite(x):   # float() nhận cả 'nan', 'inf': chặn ở đây để bộ giải không gặp số vô hạn
        raise DataLoadError(f"{fname} dòng {line}, cột {col}: '{row.get(col)}' không phải số hữu hạn")
    return x


def _time(row, col, fname, line):
    try:
        return parse_hhmm(row[col])
    except (ValueError, AttributeError):
        raise DataLoadError(f"{fname} dòng {line}, cột {col}: '{row.get(col)}' không đúng định dạng HH:MM") from None


def load_dataset(folder, name: Optional[str] = None) -> Dataset:
    """Đọc depots.csv, vehicles.csv, orders.csv trong `folder`.

    Chỉ đọc và chuyển kiểu; việc kiểm tra nghiệp vụ đầy đủ do validate_data.py của TV1 đảm nhiệm (validation.py).
    """
    folder = Path(folder)
    notes: List[str] = []
    dep_rows = _read_csv(folder / "depots.csv", ["ma_kho", "vi_do", "kinh_do"])
    veh_req = [c for c in VEHICLE_COLS if c != "chi_phi_co_dinh_vnd"]
    veh_rows = _read_csv(folder / "vehicles.csv", veh_req)
    ord_rows = _read_csv(folder / "orders.csv", [c for c in ORDER_COLS if c not in ("ten_khach_hang", "dia_chi")])

    depots: Dict[str, Depot] = {}
    for i, r in enumerate(dep_rows, start=2):
        depots[r["ma_kho"]] = Depot(r["ma_kho"], r.get("ten_kho", ""), r.get("dia_chi", ""),
                                    _num(r, "vi_do", "depots.csv", i), _num(r, "kinh_do", "depots.csv", i))

    vehicles: List[Vehicle] = []
    no_fixed = False
    for i, r in enumerate(veh_rows, start=2):
        fixed = r.get("chi_phi_co_dinh_vnd", "")
        if fixed == "":
            no_fixed = True
            fixed_v = DEFAULT_FIXED_COST
        else:
            fixed_v = _num(r, "chi_phi_co_dinh_vnd", "vehicles.csv", i)
        vehicles.append(Vehicle(r["ma_xe"], r["ma_kho_quan_ly"],
                                _num(r, "tai_trong_kg", "vehicles.csv", i), _num(r, "the_tich_m3", "vehicles.csv", i),
                                _time(r, "gio_bat_dau_ca", "vehicles.csv", i), _time(r, "gio_ket_thuc_ca", "vehicles.csv", i),
                                _num(r, "chi_phi_vnd_km", "vehicles.csv", i), fixed_v))
    if no_fixed:
        notes.append(f"vehicles.csv không có chi_phi_co_dinh_vnd: dùng giả định {DEFAULT_FIXED_COST:,.0f} VND/xe/ca".replace(",", "."))

    orders: List[Order] = []
    for i, r in enumerate(ord_rows, start=2):
        allowed = [x.strip() for x in r["kho_phuc_vu"].replace(",", ";").split(";") if x.strip()]
        service = int(round(_num(r, "thoi_gian_phuc_vu_phut", "orders.csv", i)))
        orders.append(Order(r["ma_don"], r.get("ten_khach_hang", ""), r.get("dia_chi", ""),
                            _num(r, "vi_do", "orders.csv", i), _num(r, "kinh_do", "orders.csv", i),
                            _num(r, "khoi_luong_kg", "orders.csv", i), _num(r, "the_tich_m3", "orders.csv", i),
                            service, _time(r, "gio_bat_dau", "orders.csv", i), _time(r, "gio_ket_thuc", "orders.csv", i),
                            allowed))
    return Dataset(name or folder.name, folder, depots, vehicles, orders, notes)
