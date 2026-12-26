# -*- coding: utf-8 -*-
"""Xuất kết quả: CSV theo hợp đồng dữ liệu (đọc được bằng công cụ kiểm tra của TV5), Excel, bản đồ HTML.
Chạy công cụ kiem_tra_ket_qua.py của TV5 trên chính các tệp vừa xuất."""
from __future__ import annotations

import contextlib
import io
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from . import app_root
from .evaluate import KPI_LABELS, kpis, verify, vn
from .knowledge import RULES, analyze_unassigned, rule_for
from .models import Dataset, fmt_hhmm
from .solution import END_LABEL, START_LABEL, Solution

ROUTE_COLS = ["ma_xe", "kho_xuat_phat", "thu_tu_diem", "ma_diem", "loai_diem", "ten_diem", "gio_den",
              "bat_dau_do", "do_xong", "cho_phut", "han_giao", "khoi_luong_kg", "the_tich_m3", "km_tu_diem_truoc"]


def routes_df(ds: Dataset, sol: Solution) -> pd.DataFrame:
    om = ds.order_map
    rows = []
    for r in sol.routes:
        for s in r.stops:
            name = ds.depots[s.loc].name if s.loc in ds.depots else om[s.loc].name
            depot_row = s.kind in (START_LABEL, END_LABEL)
            rows.append({
                "ma_xe": r.vehicle, "kho_xuat_phat": r.depot, "thu_tu_diem": s.seq, "ma_diem": s.loc,
                "loai_diem": s.kind, "ten_diem": name,
                "gio_den": "" if s.kind == START_LABEL else fmt_hhmm(s.arrive),
                "bat_dau_do": fmt_hhmm(s.start), "do_xong": fmt_hhmm(s.finish),
                "cho_phut": int(round(s.wait)), "han_giao": "" if depot_row else s.window,
                "khoi_luong_kg": round(s.kg, 2), "the_tich_m3": round(s.m3, 3),
                "km_tu_diem_truoc": round(s.km_from_prev, 3)})
    return pd.DataFrame(rows, columns=ROUTE_COLS)


def unassigned_df(ds: Dataset, sol: Solution) -> pd.DataFrame:
    om = ds.order_map
    rows = [{"ma_don": o, "ten_khach_hang": om[o].name if o in om else "", "khoi_luong_kg": om[o].kg if o in om else "",
             "the_tich_m3": om[o].m3 if o in om else "", "kho_phuc_vu": ";".join(om[o].allowed) if o in om else "",
             "trang_thai": "UNDELIVERABLE", "ly_do": why} for o, why in sol.unassigned]
    return pd.DataFrame(rows, columns=["ma_don", "ten_khach_hang", "khoi_luong_kg", "the_tich_m3", "kho_phuc_vu",
                                       "trang_thai", "ly_do"])


def vehicles_summary_df(ds: Dataset, sol: Solution) -> pd.DataFrame:
    rows = []
    used = {r.vehicle: r for r in sol.routes}
    for v in ds.vehicles:
        r = used.get(v.id)
        if r is None:
            rows.append({"ma_xe": v.id, "kho": v.depot, "su_dung": "Không", "so_don": 0, "khoi_luong_kg": 0,
                         "su_dung_tai_trong_%": 0, "the_tich_m3": 0, "su_dung_the_tich_%": 0, "quang_duong_km": 0,
                         "roi_kho": "", "ve_kho": "", "thoi_gian_cho_phut": 0, "chi_phi_vnd": 0, "don_tre": ""})
            continue
        rows.append({"ma_xe": v.id, "kho": v.depot, "su_dung": "Có", "so_don": len(r.orders),
                     "khoi_luong_kg": round(r.load_kg, 1), "su_dung_tai_trong_%": round(r.load_kg / v.cap_kg * 100, 2),
                     "the_tich_m3": round(r.load_m3, 2), "su_dung_the_tich_%": round(r.load_m3 / v.cap_m3 * 100, 2),
                     "quang_duong_km": round(r.km, 2), "roi_kho": fmt_hhmm(r.depart), "ve_kho": fmt_hhmm(r.back),
                     "thoi_gian_cho_phut": int(round(r.wait)), "chi_phi_vnd": round(r.cost),
                     "don_tre": ", ".join(r.late_orders)})
    return pd.DataFrame(rows)


def kpi_df(ds: Dataset, sols: List[Solution]) -> pd.DataFrame:
    data = {s.method: kpis(ds, s) for s in sols}
    rows = []
    for key, label, fmt in KPI_LABELS:
        row = {"chi_so": label}
        for m, k in data.items():
            row[m] = vn(k[key], fmt)
        rows.append(row)
    return pd.DataFrame(rows)


def verify_df(ds: Dataset, sol: Solution) -> pd.DataFrame:
    return pd.DataFrame([{"ket_qua": "ĐẠT" if c.ok else "KHÔNG ĐẠT", "ma": c.code, "noi_dung": c.message}
                         | {"quy_tac": rule_for(c.code), "xu_ly": "" if c.ok else RULES[rule_for(c.code)][2]}
                         for c in verify(ds, sol)])


def safe_name(s: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in s).strip("_").lower() or "ket_qua"


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(v):
    """Chống chèn công thức (CSV/Excel injection, OWASP): ô chữ bắt đầu bằng = + - @ sẽ bị Excel hiểu là công thức,
    ví dụ tên khách '=HYPERLINK(...)'. Thêm dấu nháy đơn ở đầu để Excel hiển thị đúng chữ đó."""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def _safe(df: pd.DataFrame) -> pd.DataFrame:
    obj = [c for c in df.columns if df[c].dtype == object or str(df[c].dtype).startswith("str")]
    if not obj:
        return df
    df = df.copy()
    for c in obj:
        df[c] = df[c].map(_safe_cell)
    return df


def export_all(ds: Dataset, sols: List[Solution], folder, map_html: Optional[str] = None,
               validation_issues=None, matrix=None, time_factor: float = 1.0) -> Dict[str, Path]:
    """Ghi toàn bộ kết quả ra một thư mục. Trả về danh sách tệp đã ghi.

    `time_factor`: hệ số thời gian chạy xe mà kế hoạch đã dùng (1 = như OSRM), ghi vào trang Thong_tin."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    files: Dict[str, Path] = {}
    for s in sols:
        tag = safe_name(s.method.split("(")[0])
        p = folder / f"tuyen_{tag}.csv"
        _safe(routes_df(ds, s)).to_csv(p, index=False, encoding="utf-8-sig")
        files[f"Tuyến - {s.method}"] = p
        p = folder / f"don_chua_phuc_vu_{tag}.csv"
        _safe(unassigned_df(ds, s)).to_csv(p, index=False, encoding="utf-8-sig")
        files[f"Đơn chưa phục vụ - {s.method}"] = p
    p = folder / "kpi_so_sanh.csv"
    _safe(kpi_df(ds, sols)).to_csv(p, index=False, encoding="utf-8-sig")
    files["KPI"] = p

    source = matrix.source_label if matrix is not None else ", ".join(dict.fromkeys(s.matrix_source for s in sols if s.matrix_source))
    run_time = "Theo OSRM, lúc đường thông thoáng" if matrix is not None and matrix.source == "osrm" else (source or "Chưa rõ nguồn")
    if time_factor != 1.0:
        run_time += " nhân " + str(time_factor).replace(".", ",")
    effective = matrix.scaled(time_factor) if matrix is not None and time_factor != 1.0 else matrix
    analysis = pd.DataFrame([row for s in sols for row in analyze_unassigned(ds, s, effective)],
                            columns=["phuong_phap", "ma_don", "xe_dung_kho_va_ca", "xe_du_kg_va_m3",
                                     "xe_kip_chuyen_rieng", "quy_tac", "ket_luan", "ly_do", "goi_y"])
    rules = pd.DataFrame([(code, *fields) for code, fields in RULES.items()],
                         columns=["ma", "dieu_kien", "du_lieu", "xu_ly"])
    dictionary = app_root() / "data" / "giai_thich_cot.csv"
    xlsx = folder / "ket_qua_smart_logistics.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as xw:
        info = pd.DataFrame([
            ["Bộ dữ liệu", ds.name], ["Thư mục", str(ds.folder)],
            ["Nguồn ma trận", source or "Chưa rõ nguồn"],
            ["Thời điểm xuất", datetime.now().strftime("%d/%m/%Y %H:%M")],
            ["Thời gian chạy xe", run_time],
            ["Ghi chú", "Chi phí là giả định thử nghiệm. Nếu dùng OSRM, dữ liệu đường từ © OpenStreetMap contributors."],
            ["Phân tích", "Xe được lọc lần lượt theo kho và ca, sức chứa, chuyến riêng. Ô trống là chưa xét."],
        ], columns=["Mục", "Giá trị"])
        _safe(info).to_excel(xw, sheet_name="Thong_tin", index=False)
        _safe(kpi_df(ds, sols)).to_excel(xw, sheet_name="KPI", index=False)
        _safe(analysis).to_excel(xw, sheet_name="Phan_tich", index=False)
        rules.to_excel(xw, sheet_name="Quy_tac", index=False)
        if dictionary.is_file():
            _safe(pd.read_csv(dictionary, encoding="utf-8-sig")).to_excel(xw, sheet_name="Tu_dien", index=False)
        for s in sols:
            tag = safe_name(s.method.split("(")[0])[:12]
            _safe(routes_df(ds, s)).to_excel(xw, sheet_name=f"Tuyen_{tag}"[:31], index=False)
            _safe(vehicles_summary_df(ds, s)).to_excel(xw, sheet_name=f"Xe_{tag}"[:31], index=False)
            _safe(unassigned_df(ds, s)).to_excel(xw, sheet_name=f"ChuaPV_{tag}"[:31], index=False)
            _safe(verify_df(ds, s)).to_excel(xw, sheet_name=f"KiemTra_{tag}"[:31], index=False)
        if validation_issues is not None:
            _safe(pd.DataFrame([vars(i) for i in validation_issues])).to_excel(xw, sheet_name="Kiem_tra_du_lieu", index=False)
    files["Excel"] = xlsx
    _autofit(xlsx)

    if map_html:
        p = folder / "ban_do_tuyen.html"
        p.write_text(map_html, encoding="utf-8")
        files["Bản đồ"] = p
    return files


def _autofit(xlsx: Path):
    try:
        from openpyxl import load_workbook
        from openpyxl.styles import Alignment, Font
        wb = load_workbook(xlsx)
        for ws in wb.worksheets:
            for cell in ws[1]:
                cell.font = Font(bold=True)
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(60, max(10, width + 2))
                if width > 58:
                    for cell in col:
                        cell.alignment = Alignment(wrap_text=True, vertical="top")
            ws.freeze_panes = "A2"
        wb.save(xlsx)
    except Exception as exc:  # noqa: BLE001  (định dạng Excel chỉ để dễ đọc; lỗi không chặn việc xuất)
        logging.getLogger(__name__).warning("Không định dạng được tệp Excel %s: %s", xlsx, exc)


def run_tv5_checker(ds: Dataset, sol: Solution, workdir) -> str:
    """Chạy công cụ kiem_tra_ket_qua.py của TV5 (nguyên bản) trên tệp tuyến và đơn chưa phục vụ vừa xuất."""
    import kiem_tra_ket_qua as tv5   # smartlog/vendor
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    routes = workdir / "tuyen_tv5.csv"
    un = workdir / "don_chua_phuc_vu_tv5.csv"
    routes_df(ds, sol).to_csv(routes, index=False, encoding="utf-8-sig")
    unassigned_df(ds, sol).to_csv(un, index=False, encoding="utf-8-sig")
    argv = ["kiem_tra_ket_qua.py", "--routes", str(routes), "--orders", str(Path(ds.folder) / "orders.csv"),
            "--vehicles", str(Path(ds.folder) / "vehicles.csv")]
    if sol.unassigned:
        argv += ["--unassigned", str(un)]
    buf = io.StringIO()
    old = sys.argv
    try:
        sys.argv = argv
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                code = tv5.main()
            except SystemExit as exc:
                code = exc.code
    finally:
        sys.argv = old
    return buf.getvalue() + f"\n(Mã thoát: {code})"
