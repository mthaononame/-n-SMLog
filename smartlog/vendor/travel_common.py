# -*- coding: utf-8 -*-
"""
travel_common.py - Phần dùng chung của TV4 (builder + bộ kiểm tra + thư viện tra cứu).

Chứa: hằng số, các lớp lỗi, Haversine, kiểm tra chất lượng ma trận, phân loại vị trí bám đường,
nhận diện các đơn cùng địa điểm, và quy ước lưu đường dẫn.
"""
from __future__ import annotations

import hashlib
import os
from datetime import timedelta, timezone
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent

EARTH_RADIUS_M = 6_371_008.8
VN_TZ = timezone(timedelta(hours=7))  # Việt Nam không có giờ mùa hè

# Khung toạ độ tham chiếu RỘNG quanh TP.HCM (vĩ độ min, max, kinh độ min, max) - chỉ để CẢNH BÁO nhập sai.
# (validate_data.py của nhóm dùng khung hẹp hơn 10.3-11.2 / 106.3-107.1; khung này là tập cha của nó.)
DEFAULT_BBOX = (10.20, 11.60, 106.20, 107.60)

# Nhãn nguồn của từng cặp (cột `nguon` trong travel_matrix.csv)
NGUON_ESTIMATE = "uoc_luong"
NGUON_OSRM = "osrm"
NGUON_GOOGLE = "google_routes"

# Ngưỡng khoảng cách từ toạ độ tới đường gần nhất (mét), do OSRM trả về khi "bám đường" (snap)
SNAP_WARN_M = 100.0   # > ngưỡng này: CẢNH BÁO (toạ độ nằm trong khuôn viên/ngõ cụt?)
SNAP_ERROR_M = 500.0  # > ngưỡng này: LỖI (gần như chắc chắn sai toạ độ)

# ============================================================================= lỗi
class DataError(Exception):
    """Dữ liệu đầu vào hoặc kết quả không hợp lệ."""


class ProviderError(Exception):
    """Nguồn bản đồ trả lỗi hoặc trả dữ liệu không đọc được."""


class NetworkError(ProviderError):
    """Không kết nối được tới nguồn bản đồ."""


class GuardError(Exception):
    """Chặn thao tác có nguy cơ gây nhầm lẫn/tốn tiền."""



# ============================================================================= tiện ích
def haversine_matrix_m(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Ma trận khoảng cách đường chim bay (mét) giữa mọi cặp điểm (WGS84, cầu bán kính trung bình)."""
    la = np.radians(np.asarray(lat, dtype=float))[:, None]
    lo = np.radians(np.asarray(lon, dtype=float))[:, None]
    dla = la - la.T
    dlo = lo - lo.T
    a = np.sin(dla / 2.0) ** 2 + np.cos(la) * np.cos(la.T) * np.sin(dlo / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * np.arcsin(np.minimum(1.0, np.sqrt(a)))



ENV_DATA_DIR = "TV4_DATA_DIR"


def data_dir_candidates() -> list:
    """Thư mục dữ liệu của TV1, theo thứ tự ưu tiên: biến môi trường TV4_DATA_DIR -> data/ ở THƯ MỤC CHA của gói
    (đúng cấu trúc repo: <repo>/data và <repo>/tv4_travel_matrix) -> data/ nằm trong gói -> data/ ở thư mục hiện tại."""
    out = []
    if os.environ.get(ENV_DATA_DIR):
        out.append(Path(os.environ[ENV_DATA_DIR]))
    out += [HERE.parent / "data", HERE / "data", Path.cwd() / "data"]
    return list(dict.fromkeys(out))


def default_data_dir() -> Path:
    """Thư mục đầu tiên có depots.csv; nếu không có thì trả data/ trong gói (để báo lỗi rõ ràng)."""
    for c in data_dir_candidates():
        if (c / "depots.csv").is_file():
            return c
    return HERE / "data"


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def portable_path(p) -> str:
    """Đường dẫn để ghi vào meta: tương đối so với thư mục gói nếu nằm trong đó (chạy được trên máy khác)."""
    q = Path(p).resolve()
    try:
        return q.relative_to(HERE).as_posix()
    except ValueError:
        return str(q)


def resolve_stored_path(text: str) -> Path:
    q = Path(text)
    return q if q.is_absolute() else HERE / q


def colocated_groups(locs: pd.DataFrame) -> list:
    """Nhóm các địa điểm CÙNG toạ độ (làm tròn 6 chữ số) - ví dụ các đơn cùng một khách hàng."""
    key = locs["vi_do"].round(6).astype(str) + "|" + locs["kinh_do"].round(6).astype(str)
    return [g["ma_vi_tri"].tolist() for _, g in locs.groupby(key, sort=False) if len(g) > 1]


def classify_snap(snap_m: Optional[float], warn_m: float = SNAP_WARN_M, err_m: float = SNAP_ERROR_M) -> str:
    """OK | CANH_BAO_XA_DUONG | LOI_XA_DUONG | KHONG_KIEM_TRA (nguồn không cung cấp khoảng cách bám đường)."""
    if snap_m is None or not np.isfinite(snap_m):
        return "KHONG_KIEM_TRA"
    if snap_m > err_m:
        return "LOI_XA_DUONG"
    if snap_m > warn_m:
        return "CANH_BAO_XA_DUONG"
    return "OK"


def validate_matrix(ids: Sequence[str], dist_m: np.ndarray, dur_s: np.ndarray,
                    lat: np.ndarray, lon: np.ndarray) -> tuple:
    """Kiểm tra chất lượng. Lỗi nặng -> DataError. Trả (thống_kê, cảnh_báo)."""
    n = len(ids)
    if dist_m.shape != (n, n) or dur_s.shape != (n, n):
        raise DataError(f"Kích thước ma trận {dist_m.shape}/{dur_s.shape} khác {n}x{n}.")
    if not (np.isfinite(dist_m).all() and np.isfinite(dur_s).all()):
        raise DataError("Ma trận còn NaN/vô cực.")
    if (dist_m < 0).any() or (dur_s < 0).any():
        raise DataError("Ma trận có giá trị âm.")
    if np.any(np.diag(dist_m) != 0) or np.any(np.diag(dur_s) != 0):
        raise DataError("Đường chéo ma trận khác 0.")

    warns: list = []
    stats: dict = {"n": n, "n_pairs": n * (n - 1)}
    if n < 2:
        return stats, warns
    off = ~np.eye(n, dtype=bool)
    hv = haversine_matrix_m(lat, lon)

    # Nhiều đơn CÙNG địa điểm là hợp lệ (mỗi đơn một mã) -> khoảng cách 0 là đúng, không cảnh báo.
    # Chỉ cảnh báo khi 2 điểm cách nhau > 5 m mà vẫn có khoảng cách/thời gian = 0 (cùng điểm bám đường).
    zero = off & ((dist_m == 0) | (dur_s == 0)) & (hv > 5.0)
    if zero.any():
        pairs = [f"{ids[i]}->{ids[j]}" for i, j in zip(*np.nonzero(zero))]
        warns.append(f"{len(pairs)} cặp có khoảng cách hoặc thời gian = 0 dù hai điểm cách nhau > 5 m "
                     f"(cùng điểm bám đường?): {pairs[:6]}")

    ok = off & (dur_s > 0) & (dist_m > 0)
    speed = np.where(ok, dist_m / np.where(dur_s > 0, dur_s, 1) * 3.6, np.nan)
    slow = ok & (hv >= 300) & (speed < 5)
    fast = ok & (hv >= 300) & (speed > 90)
    if slow.any() or fast.any():
        w = [f"{ids[i]}->{ids[j]} ({speed[i, j]:.1f} km/h)" for i, j in zip(*np.nonzero(slow | fast))]
        warns.append(f"{len(w)} cặp có tốc độ ngầm định bất thường (<5 hoặc >90 km/h): {w[:6]}")

    circ = np.where(ok & (hv >= 300), dist_m / np.where(hv > 0, hv, 1), np.nan)
    bad_c = np.isfinite(circ) & ((circ < 0.99) | (circ > 3.0))
    if bad_c.any():
        w = [f"{ids[i]}->{ids[j]} (x{circ[i, j]:.2f})" for i, j in zip(*np.nonzero(bad_c))]
        warns.append(f"{len(w)} cặp có tỉ lệ đường-thực/chim-bay ngoài [0.99; 3.0] (nghi toạ độ sai/bám sai đường): {w[:6]}")

    # Bất đẳng thức tam giác theo thời gian (thông tin, không phải lỗi): t(i,k) <= t(i,j) + t(j,k)
    viol = 0
    for j in range(n):
        lhs = dur_s
        rhs = dur_s[:, [j]] + dur_s[[j], :]
        v = (lhs > rhs * 1.01 + 1.0)
        v[j, :] = False
        v[:, j] = False
        np.fill_diagonal(v, False)
        viol += int(v.sum())
    d_off = dist_m[off]
    t_off = dur_s[off]
    asym = np.abs(dist_m - dist_m.T)[off] / np.maximum(1.0, (dist_m + dist_m.T)[off] / 2.0)
    stats.update({
        "khoang_cach_km": {"min": round(float(d_off.min()) / 1000, 3), "mean": round(float(d_off.mean()) / 1000, 3),
                           "max": round(float(d_off.max()) / 1000, 3)},
        "thoi_gian_phut": {"min": round(float(t_off.min()) / 60, 2), "mean": round(float(t_off.mean()) / 60, 2),
                           "max": round(float(t_off.max()) / 60, 2)},
        "toc_do_tb_kmh": round(float(np.nansum(np.where(ok, dist_m, 0)) / max(1.0, np.nansum(np.where(ok, dur_s, 0))) * 3.6), 1),
        "he_so_duong_vong": None if not np.isfinite(circ).any() else {
            "min": round(float(np.nanmin(circ)), 3), "mean": round(float(np.nanmean(circ)), 3),
            "max": round(float(np.nanmax(circ)), 3)},
        "bat_doi_xung_max_pct": round(float(asym.max()) * 100, 1),
        "vi_pham_tam_giac_thoi_gian": viol,
    })
    return stats, warns
