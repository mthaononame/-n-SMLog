# -*- coding: utf-8 -*-
"""Danh mục bộ dữ liệu có sẵn, nhập từ Excel, tạo bộ dữ liệu mới từ mẫu."""
from __future__ import annotations

import csv
import datetime as _dt
import re
import shutil
from pathlib import Path
from typing import List, Tuple

from . import app_root
from .models import DEFAULT_FIXED_COST, DEPOT_COLS, ORDER_COLS, VEHICLE_COLS


def data_root() -> Path:
    return app_root() / "data"


def builtin_datasets() -> List[Tuple[str, Path, str]]:
    """(tên hiển thị, thư mục, mô tả)."""
    root = data_root()
    out = []
    goc = root / "du_lieu_goc"
    if (goc / "orders.csv").is_file():
        out.append(("Dữ liệu gốc (10 đơn)", goc, "Bộ dữ liệu ban đầu: 2 kho, 4 xe, 10 đơn hàng."))
    desc = {}
    sd = root / "scenarios" / "scenario_description.csv"
    if sd.is_file():
        with open(sd, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                desc[r["ma_kich_ban"]] = r
    sc = root / "scenarios"
    if sc.is_dir():
        for p in sorted(x for x in sc.iterdir() if x.is_dir()):
            if not (p / "orders.csv").is_file():
                continue
            d = desc.get(p.name, {})
            name = f"{p.name} - {d.get('ten_kich_ban', '')}".strip(" -")
            text = ""
            if d:
                text = (f"{d.get('muc_dich', '')}\nĐặc điểm: {d.get('dac_diem_du_lieu', '')}\n"
                        f"Kết quả mong đợi (theo thiết kế kịch bản): {d.get('ket_qua_mong_doi', '')}")
            out.append((name, p, text))
    return out


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v != v:   # NaN
        return ""
    if isinstance(v, _dt.datetime):
        return v.strftime("%H:%M")
    if isinstance(v, _dt.time):
        return v.strftime("%H:%M")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def import_excel(xlsx, out_folder) -> List[str]:
    """Đọc tệp Excel có 3 sheet depots, vehicles, orders (như Data_SmartLogistics.xlsx của TV1) và ghi ra CSV
    UTF-8 có BOM đúng cấu trúc cột. Trả về danh sách ghi chú."""
    import pandas as pd
    notes = []
    sheets = pd.read_excel(xlsx, sheet_name=None, dtype=object)
    lower = {k.strip().lower(): v for k, v in sheets.items()}
    out_folder = Path(out_folder)
    out_folder.mkdir(parents=True, exist_ok=True)
    for name, cols in (("depots", DEPOT_COLS), ("vehicles", VEHICLE_COLS), ("orders", ORDER_COLS)):
        if name not in lower:
            raise ValueError(f"Tệp Excel thiếu sheet '{name}' (cần đủ 3 sheet: depots, vehicles, orders)")
        df = lower[name]
        df.columns = [str(c).strip() for c in df.columns]
        if name == "vehicles" and "chi_phi_co_dinh_vnd" not in df.columns:
            df["chi_phi_co_dinh_vnd"] = DEFAULT_FIXED_COST
            notes.append("Sheet vehicles không có cột chi_phi_co_dinh_vnd: đã thêm giá trị giả định 800.000 VND/xe/ca")
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise ValueError(f"Sheet {name} thiếu cột: {', '.join(missing)}")
        df = df.dropna(how="all")
        with open(out_folder / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            for _, r in df.iterrows():
                w.writerow([_cell(r[c]) for c in cols])
    return notes


_VN_NUMBER = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d+)?$|^-?\d+(,\d+)?$")


def normalize_folder(folder) -> List[str]:
    """Chuyển depots.csv, vehicles.csv, orders.csv về định dạng chuẩn (UTF-8 có BOM, dấu phẩy phân cách, dấu chấm
    thập phân) khi chúng được lưu bằng Excel cài vùng Việt Nam. Bản gốc được chép vào thư mục con _ban_goc_<giờ>.
    Trả về danh sách tệp đã chuyển."""
    import unicodedata
    from .models import csv_format_problem
    folder = Path(folder)
    changed = []
    backup = folder / f"_ban_goc_{_dt.datetime.now():%Y%m%d_%H%M%S}"
    for name in ("depots.csv", "vehicles.csv", "orders.csv"):
        p = folder / name
        if not p.is_file() or not csv_format_problem(p):
            continue
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = unicodedata.normalize("NFC", raw.decode("cp1258"))
        lines = text.splitlines()
        delim = ";" if lines and lines[0].count(";") > lines[0].count(",") else ","
        rows = list(csv.reader(lines, delimiter=delim))
        if delim == ";":   # vùng Việt Nam: dấu chấm phân cách nghìn, dấu phẩy thập phân
            rows = [[c.replace(".", "").replace(",", ".") if _VN_NUMBER.match(c.strip()) and ("," in c or c.count(".") >= 1)
                     else c for c in r] for r in rows]
        backup.mkdir(exist_ok=True)
        shutil.copy2(p, backup / name)
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(rows)
        changed.append(name)
    return changed


def create_from_template(target) -> Path:
    """Tạo thư mục dữ liệu mới bằng cách sao chép bộ dữ liệu gốc (để người dùng sửa bằng Excel)."""
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    src = data_root() / "du_lieu_goc"
    for f in ("depots.csv", "vehicles.csv", "orders.csv", "giai_thich_cot.csv"):
        if (src / f).is_file():
            shutil.copy2(src / f, target / f)
    return target
