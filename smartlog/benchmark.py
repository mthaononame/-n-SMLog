# -*- coding: utf-8 -*-
"""Thực nghiệm hàng loạt: chạy First-Fit và ILS (hoặc OR-Tools) trên nhiều bộ dữ liệu với CÙNG một ma trận cho mỗi bộ,
kiểm tra lại từng kết quả độc lập và gom các chỉ số KPI vào một bảng.

Dùng chung cho trang "So sánh phương án" của ứng dụng và cho phần thực nghiệm của báo cáo.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

import pandas as pd

from . import matrix as mxmod
from . import validation as valmod
from .baseline import solve_first_fit
from .evaluate import kpis, verify
from .ils import solve_plan
from .models import load_dataset
from .solver import ortools_available, recommended_time_limit, solve_ortools

COLUMNS = {
    "bo_du_lieu": "Bộ dữ liệu", "phuong_phap": "Phương pháp", "so_don": "Số đơn", "kmin": "K_min",
    "so_xe": "Số xe", "tong_km": "Quãng đường (km)", "tong_chi_phi": "Tổng chi phí (VND)",
    "ty_le_phuc_vu": "Tỉ lệ phục vụ (%)", "ty_le_dung_han": "Đúng hạn trên đơn đã phân (%)",
    "ty_le_dung_han_toan_bo": "Đúng hạn trên tổng đơn (%)", "don_tre": "Đơn trễ",
    "don_chua_phuc_vu": "Chưa phục vụ", "su_dung_tai_trong": "Sử dụng tải (%)",
    "su_dung_the_tich": "Sử dụng thể tích (%)", "kiem_tra": "Tự kiểm tra", "thoi_gian_giai_s": "Thời gian giải (s)",
    "nguon_ma_tran": "Nguồn ma trận", "he_so_duong_vong": "Hệ số đường vòng", "toc_do_tb_kmh": "Tốc độ TB (km/h)",
}

def matrix_for(ds, circuity: float = 1.35, speed_kmh: float = 25.0) -> mxmod.Matrix:
    """Quãng đường thực của bộ dữ liệu (travel_matrix.csv OSRM đã lưu; chưa có thì lấy từ OSRM và lưu lại).
    Không dùng ước lượng đường chim bay; hai tham số cũ được giữ để tương thích, không còn tác dụng."""
    return mxmod.road_matrix(ds)


def osrm_matrix_for(ds, refresh: bool = False, log: Optional[Callable[[str], None]] = None) -> mxmod.Matrix:
    """Như matrix_for; refresh=True thì lấy lại từ OSRM (cần Internet) và ghi đè bản đã lưu."""
    if not refresh:
        m = mxmod.saved_road_matrix(ds)
        if m is not None:
            return m
    if log:
        log(f"  đang lấy quãng đường thực từ OSRM cho {len(ds.location_ids())} địa điểm...")
    m = mxmod.build_osrm(ds)
    m.save(ds.folder, ds)
    return m


def road_stats(ds, mx: mxmod.Matrix) -> dict:
    """Hệ số đường vòng thực tế (quãng đường theo ma trận / đường chim bay) và tốc độ trung bình của ma trận,
    tính trên mọi cặp địa điểm khác nhau cách nhau từ 0,2 km (bỏ các cặp gần như trùng chỗ)."""
    pts = {d.id: (d.lat, d.lon) for d in ds.depots.values()}
    pts.update({o.id: (o.lat, o.lon) for o in ds.orders})
    road = crow = hours = 0.0
    ids = [x for x in mx.ids if x in pts]
    for a in ids:
        for b in ids:
            if a == b:
                continue
            h = mxmod.haversine_km(*pts[a], *pts[b])
            if h < 0.2:
                continue
            km = mx.km(a, b)
            road += km
            crow += h
            hours += mx.time_s[mx.index[a], mx.index[b]] / 3600.0
    return {"he_so_duong_vong": round(float(road / crow), 3) if crow else None,
            "toc_do_tb_kmh": round(float(road / hours), 1) if hours else None}


def run_benchmark(datasets: Iterable[Tuple[str, Path]], time_limit_s: Optional[int] = 10,
                  methods: Tuple[str, ...] = ("ff", "ils"),
                  log: Optional[Callable[[str], None]] = None, road: str = "saved") -> pd.DataFrame:
    """Mỗi bộ dùng quãng đường thực đã lưu trong thư mục dữ liệu (lấy từ OSRM nếu chưa có).
    `road="osrm"`: lấy lại từ OSRM cho mọi bộ (cần Internet) và ghi đè bản đã lưu.
    `time_limit_s=None`: mỗi bộ dùng giới hạn đề xuất theo số đơn (recommended_time_limit)."""
    rows: List[dict] = []
    for name, folder in datasets:
        ds = load_dataset(folder, name)
        issues = valmod.validate_folder(ds.folder) if hasattr(valmod, "validate_folder") else []
        n_err = valmod.counts(issues)["ERROR"] if issues else 0
        kmin = ds.totals()["kmin"]
        if n_err:
            if log:
                log(f"{name}: bỏ qua vì dữ liệu có {n_err} lỗi")
            continue
        if road == "osrm":
            try:
                mx = osrm_matrix_for(ds, refresh=True, log=log)
            except Exception as e:  # noqa: BLE001
                raise RuntimeError(f"Không lấy được quãng đường thực cho {name}: {str(e).rstrip('.')}. Kiểm tra kết nối Internet "
                                   "rồi chạy lại; các bộ đã lấy xong được giữ lại, không phải tải lại.") from e
        else:
            mx = matrix_for(ds)
        rstat = road_stats(ds, mx)
        if log:
            log(f"{name}: {len(ds.orders)} đơn, ma trận {mx.source_label}")
        sols = []
        if "ff" in methods:
            sols.append(solve_first_fit(ds, mx))
        tl = time_limit_s if time_limit_s else recommended_time_limit(len(ds.orders))
        if "ils" in methods:
            sols.append(solve_plan(ds, mx, time_limit_s=tl))
        if "or" in methods and ortools_available():
            sols.append(solve_ortools(ds, mx, time_limit_s=tl))
        for s in sols:
            k = kpis(ds, s)
            chk = verify(ds, s)
            bad = [c for c in chk if not c.ok]
            row = {"bo_du_lieu": name, "kmin": kmin, **k, **rstat,
                   "kiem_tra": "Đạt" if not bad else f"{len(bad)} vi phạm",
                   "vi_pham": "; ".join(sorted({c.code for c in bad}))}
            rows.append(row)
            if log:
                log(f"  {s.method}: {k['so_xe']} xe, {k['tong_km']:.1f} km, {k['tong_chi_phi']:,.0f} VND, "
                    f"phục vụ {k['don_da_giao']}/{k['so_don']}, trễ {k['don_tre']}, kiểm tra: {row['kiem_tra']}")
    return pd.DataFrame(rows)


def pretty(df: pd.DataFrame) -> pd.DataFrame:
    keep = [c for c in COLUMNS if c in df.columns]
    return df[keep].rename(columns=COLUMNS)
