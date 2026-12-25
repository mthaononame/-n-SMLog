# -*- coding: utf-8 -*-
"""Chạy lại mười trường hợp kiểm thử TC01-TC10 của TV5 trên bộ giải tích hợp (ILS).

Mỗi trường hợp có thư mục riêng trong data/kiem_thu/tc/ (dữ liệu, báo cáo kiểm tra dữ liệu, tệp kết quả,
đầu ra công cụ kiem_tra_ket_qua.py của TV5), nên kết quả của trường hợp này không ghi đè trường hợp khác
(khắc phục lỗi TC07 bị TC08 ghi đè ở lần chạy ban đầu, báo cáo Bảng 8.4).

Chạy:  python tools/chay_lai_tc.py        (khoảng 1 phút)
Kết quả tổng hợp: data/kiem_thu/tc/ket_qua_tc.csv
"""
from __future__ import annotations

import csv
import dataclasses
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog import matrix, validation  # noqa: E402
from smartlog.evaluate import verify  # noqa: E402
from smartlog.export import run_tv5_checker  # noqa: E402
from smartlog.models import fmt_hhmm, load_dataset  # noqa: E402
from smartlog.ils import solve_plan  # noqa: E402
from smartlog.solver import recommended_time_limit  # noqa: E402

BASE = ROOT / "data" / "du_lieu_goc"
OUT = ROOT / "data" / "kiem_thu" / "tc"
FILES = ("depots.csv", "vehicles.csv", "orders.csv")


def read_rows(path: Path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def write_rows(path: Path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def make_case(folder: Path, edit_orders=None):
    """Sao dữ liệu gốc sang thư mục riêng của trường hợp; edit_orders(header, rows) -> rows."""
    data = folder / "du_lieu"
    data.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(BASE / name, data / name)
    if edit_orders:
        header, rows = read_rows(BASE / "orders.csv")
        write_rows(data / "orders.csv", header, edit_orders(header, rows))
    return data


def extra_order(header, rows, oid, name, kg, m3):
    """Thêm một đơn thử, đặt cùng địa điểm với D05 (được phép: nhiều đơn cùng địa điểm)."""
    col = {c: i for i, c in enumerate(header)}
    src = next(r for r in rows if r[col["ma_don"]] == "D05")
    new = list(src)
    new[col["ma_don"]] = oid
    new[col["ten_khach_hang"]] = name
    new[col["khoi_luong_kg"]] = f"{kg}"
    new[col["the_tich_m3"]] = f"{m3}"
    new[col["thoi_gian_phuc_vu_phut"]] = "20"
    new[col["gio_bat_dau"]] = "08:00"
    new[col["gio_ket_thuc"]] = "17:00"
    new[col["kho_phuc_vu"]] = "K01;K02"
    return rows + [new]


def set_col(header, rows, column, value, only=None):
    col = {c: i for i, c in enumerate(header)}
    out = []
    for r in rows:
        r = list(r)
        if only is None or r[col["ma_don"]] == only:
            r[col[column]] = value
        out.append(r)
    return out


_BASE_ROAD = {}


def base_road():
    """Quãng đường thực của bộ gốc (travel_matrix.csv OSRM đã lưu); các TC dùng chung địa điểm với bộ gốc."""
    if not _BASE_ROAD:
        bds = load_dataset(BASE, "Gốc")
        _BASE_ROAD["ds"], _BASE_ROAD["mx"] = bds, matrix.road_matrix(bds)
    return _BASE_ROAD["ds"], _BASE_ROAD["mx"]


def solve_and_check(ds, folder: Path):
    bds, bmx = base_road()
    mx = matrix.remap_by_location(ds, bds, bmx)
    sol = solve_plan(ds, mx, recommended_time_limit(len(ds.orders)))
    res = folder / "ket_qua"
    res.mkdir(parents=True, exist_ok=True)
    checks = verify(ds, sol)
    with open(res / "tu_kiem_tra.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["dat", "ma", "noi_dung"])
        for c in checks:
            w.writerow(["Đạt" if c.ok else "Không đạt", c.code, c.message])
    tv5 = run_tv5_checker(ds, sol, res)
    (res / "kiem_tra_ket_qua_tv5.txt").write_text(tv5, encoding="utf-8")
    return sol, checks, ("KET LUAN: DAT" in tv5)


def validate(data: Path, folder: Path):
    issues = validation.validate_folder(data, folder.name)
    validation.save_report(issues, folder / "kiem_tra_du_lieu.csv")
    return issues


def checks_ok(checks, codes):
    sel = [c for c in checks if c.code in codes]
    return bool(sel) and all(c.ok for c in sel)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    rows = []

    def add(tc, content, result, dat, folder, note=""):
        rows.append([tc, content, result, "PASS" if dat else "FAIL", folder.relative_to(ROOT).as_posix(), note])
        print(f"{tc}: {'PASS' if dat else 'FAIL'} - {result}")

    # ---- TC01-TC06: bộ dữ liệu gốc, một lần chạy, sáu khía cạnh kiểm tra
    f = OUT / "TC01_TC06_bo_goc"
    data = make_case(f)
    issues = validate(data, f)
    ds = load_dataset(data, "Bộ gốc")
    sol, checks, tv5_ok = solve_and_check(ds, f)
    n_err = sum(1 for i in issues if i.level == "ERROR")
    served = len(sol.assigned)
    tail = "; công cụ TV5: ĐẠT" if tv5_ok else "; công cụ TV5: KHÔNG ĐẠT"
    add("TC01", "Đơn thiếu hoặc trùng", f"{served}/{len(ds.orders)} đơn được giao; không thiếu, trùng hoặc thừa{tail}",
        served == len(ds.orders) and checks_ok(checks, {"BR07_LAP", "BR07_BO_SOT", "MA_LA"}) and tv5_ok and n_err == 0, f)
    def vn(x, nd):
        return f"{x:,.{nd}f}".replace(",", "#").replace(".", ",").replace("#", ".")
    loads = "; ".join(f"{r.vehicle}: {vn(r.load_kg, 1)}/{vn(ds.vehicle_map[r.vehicle].cap_kg, 0)} kg và "
                      f"{vn(r.load_m3, 2)}/{vn(ds.vehicle_map[r.vehicle].cap_m3, 0)} m³" for r in sol.routes)
    add("TC02", "Tải trọng và thể tích xe", loads, checks_ok(checks, {"BR02", "BR03"}), f)
    add("TC03", "Kho phục vụ hợp lệ", "Mọi đơn do xe thuộc kho được phép giao", checks_ok(checks, {"BR01"}), f)
    add("TC04", "Khung giờ giao", "Mọi đơn dỡ xong trong khung giờ", checks_ok(checks, {"BR05_SOM", "BR05_TRE"}), f)
    add("TC05", "Quay về đúng kho", "; ".join(f"{r.vehicle} xuất phát và về {ds.vehicle_map[r.vehicle].depot}" for r in sol.routes),
        checks_ok(checks, {"BR04"}), f)
    add("TC06", "Kết thúc ca", "; ".join(f"{r.vehicle} về kho {fmt_hhmm(r.back)}" for r in sol.routes) + "; hết ca 19:00",
        checks_ok(checks, {"BR06"}), f)

    # ---- TC07: đơn vượt tải trọng
    f = OUT / "TC07_vuot_tai"
    data = make_case(f, lambda h, r: extra_order(h, r, "D11", "Đơn thử vượt tải", 2600, 1.5))
    issues = validate(data, f)
    ds = load_dataset(data, "TC07")
    sol, checks, tv5_ok = solve_and_check(ds, f)
    why = dict(sol.unassigned).get("D11", "")
    warn = any(i.code == "W_FEAS_ORDER_TOO_HEAVY" for i in issues)
    add("TC07", "Đơn vượt tải trọng", f"Đơn 2.600 kg bị để lại, lý do: {why}; 10 đơn còn lại được giao"
        + ("; kiểm tra dữ liệu cảnh báo W_FEAS_ORDER_TOO_HEAVY" if warn else ""),
        "D11" in dict(sol.unassigned) and "tải" in why and len(sol.assigned) == 10 and all(c.ok for c in checks) and tv5_ok, f)

    # ---- TC08: đơn vượt thể tích
    f = OUT / "TC08_vuot_the_tich"
    data = make_case(f, lambda h, r: extra_order(h, r, "D11", "Đơn thử vượt thể tích", 500, 16))
    issues = validate(data, f)
    ds = load_dataset(data, "TC08")
    sol, checks, tv5_ok = solve_and_check(ds, f)
    why = dict(sol.unassigned).get("D11", "")
    warn = any(i.code == "W_FEAS_ORDER_TOO_BULKY" for i in issues)
    add("TC08", "Đơn vượt thể tích", f"Đơn 500 kg, 16 m³ bị để lại, lý do: {why}; 10 đơn còn lại được giao"
        + ("; kiểm tra dữ liệu cảnh báo W_FEAS_ORDER_TOO_BULKY" if warn else ""),
        "D11" in dict(sol.unassigned) and "thể tích" in why and len(sol.assigned) == 10 and all(c.ok for c in checks) and tv5_ok, f)

    # ---- TC09: tổng nhu cầu vượt năng lực
    f = OUT / "TC09_vuot_nang_luc"
    data = make_case(f, lambda h, r: set_col(h, r, "khoi_luong_kg", "1200"))
    issues = validate(data, f)
    ds = load_dataset(data, "TC09")
    sol, checks, tv5_ok = solve_and_check(ds, f)
    un = ", ".join(f"{o} ({w})" for o, w in sol.unassigned)
    add("TC09", "Tổng nhu cầu vượt năng lực", f"12.000 kg so với 10.000 kg; giao {len(sol.assigned)}/10 đơn (mức tối đa); "
        f"chưa giao: {un}", len(sol.assigned) == 8 and len(sol.unassigned) == 2 and all(c.ok for c in checks) and tv5_ok, f)

    # ---- TC10: kho không tồn tại -> lớp 1 (kiểm tra dữ liệu) chặn; lớp 2 (bộ giải) vẫn từ chối
    f = OUT / "TC10_kho_khong_ton_tai"
    data = make_case(f, lambda h, r: set_col(h, r, "kho_phuc_vu", "K99", only="D01"))
    issues = validate(data, f)
    err = [i for i in issues if i.level == "ERROR" and i.code == "E_REF_DEPOT"]
    base = load_dataset(BASE, "Bộ gốc")
    orders = [dataclasses.replace(o, allowed=["K99"]) if o.id == "D01" else o for o in base.orders]
    ds = dataclasses.replace(base, orders=orders, folder=data)
    sol, checks, tv5_ok = solve_and_check(ds, f)
    why = dict(sol.unassigned).get("D01", "")
    add("TC10", "Kho không tồn tại", f"Lớp 1: kiểm tra dữ liệu báo ERROR E_REF_DEPOT ({len(err)} lỗi), ứng dụng khóa nút Lập kế hoạch; "
        f"lớp 2: chạy thẳng bộ giải vẫn để lại D01, lý do: {why}; giao {len(sol.assigned)}/10",
        bool(err) and "D01" in dict(sol.unassigned) and len(sol.assigned) == 9 and all(c.ok for c in checks), f,
        "Công cụ TV5 đọc orders.csv có K99 nên báo lỗi dữ liệu, đúng như mong đợi" if not tv5_ok else "")

    write_rows(OUT / "ket_qua_tc.csv", ["ma_tc", "noi_dung", "ket_qua_bo_giai_tich_hop", "danh_gia", "thu_muc", "ghi_chu"], rows)
    print(f"\nĐã ghi {OUT / 'ket_qua_tc.csv'}")
    return 0 if all(r[3] == "PASS" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
