# -*- coding: utf-8 -*-
"""Ma trận khoảng cách và thời gian theo mạng đường thực.

Dùng nguyên bản thư viện của TV4: travel_lookup.TravelMatrix (lưu trữ, tra cứu) và OSRMProvider trong
build_travel_matrix.py (quãng đường, thời gian theo mạng đường OpenStreetMap). Ứng dụng KHÔNG dùng khoảng cách
đường chim bay để lập kế hoạch: mỗi bộ dữ liệu có sẵn travel_matrix.csv lấy từ OSRM; bộ dữ liệu mới, hoặc bộ có
tọa độ vừa sửa, thì lấy từ OSRM (cần Internet) rồi lưu lại, các lần sau chạy không cần mạng và ra cùng số liệu.
Hàm build_estimate chỉ còn để đối chiếu trong kiểm thử, không được giao diện dùng.
"""
from __future__ import annotations

import copy
import json
import logging
import math
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import numpy as np
import pandas as pd

import travel_lookup as tl                     # TV4
from build_travel_matrix import EstimateProvider, OSRMProvider   # TV4

from .config import OSRM_URL
from .models import Dataset

_log = logging.getLogger(__name__)

SOURCE_LABEL = {"uoc_luong": "Ước lượng (Haversine x hệ số đường vòng)", "osrm": "OSRM - mạng đường thực",
                "google_routes": "Google Routes", "": "Không rõ"}


class MatrixMismatch(Exception):
    """Ma trận không khớp với bộ dữ liệu đang mở (thiếu địa điểm)."""


def _locations_df(ds: Dataset) -> pd.DataFrame:
    rows = []
    for k, d in enumerate(ds.depots.values()):
        rows.append({"loc_idx": k, "ma_vi_tri": d.id, "loai": "kho", "ten": d.name, "dia_chi": d.address,
                     "vi_do": d.lat, "kinh_do": d.lon})
    base = len(rows)
    for k, o in enumerate(ds.orders):
        rows.append({"loc_idx": base + k, "ma_vi_tri": o.id, "loai": "diem_giao", "ten": o.name,
                     "dia_chi": o.address, "vi_do": o.lat, "kinh_do": o.lon})
    return pd.DataFrame(rows)


class Matrix:
    """Bọc TravelMatrix của TV4, thêm nhãn nguồn và thời gian theo phút nguyên (làm tròn lên)."""

    def __init__(self, tm: "tl.TravelMatrix", source: str, meta: Optional[dict] = None):
        self.tm = tm
        self.source = source
        self.meta = meta or {}
        self.ids = list(tm.ids)
        self.index = {x: i for i, x in enumerate(self.ids)}
        self.dist_m = tm.distance_matrix_m().astype(np.int64)
        self.time_s = tm.time_matrix_s().astype(np.int64)
        # phút nguyên, làm tròn LÊN để không bao giờ lạc quan hơn ma trận gốc về hạn giao
        self.time_min = np.ceil(self.time_s / 60.0).astype(np.int64)

    @property
    def source_label(self) -> str:
        return SOURCE_LABEL.get(self.source, self.source)

    @property
    def is_estimate(self) -> bool:
        return self.source == "uoc_luong"

    def km(self, a: str, b: str) -> float:
        return float(self.dist_m[self.index[a], self.index[b]]) / 1000.0

    def minutes(self, a: str, b: str) -> int:
        return int(self.time_min[self.index[a], self.index[b]])

    def missing_for(self, ds: Dataset):
        return [x for x in ds.location_ids() if x not in self.index]

    def check_covers(self, ds: Dataset):
        miss = self.missing_for(ds)
        if miss:
            raise MatrixMismatch(f"Ma trận thiếu {len(miss)} địa điểm của bộ dữ liệu, ví dụ: {', '.join(miss[:6])}. "
                                 "Hãy tạo lại ma trận cho bộ dữ liệu này.")

    def scaled(self, factor: float) -> "Matrix":
        """Bản sao có thời gian di chuyển nhân `factor`, quãng đường giữ nguyên; ma trận gốc không đổi.

        OSRM cho thời gian khi đường thông thoáng. Nhân thời gian trước khi xếp xe thì khung giờ, giờ hết ca và giờ
        đến trong kế hoạch đều tính theo thời gian đã nhân."""
        if not (factor > 0 and np.isfinite(factor)):
            raise ValueError("Hệ số thời gian phải là số dương")
        m = copy.copy(self)
        m.time_s = np.ceil(self.time_s * float(factor) - 1e-9).astype(np.int64)
        m.time_min = np.ceil(m.time_s / 60.0).astype(np.int64)
        m.meta = dict(self.meta, he_so_thoi_gian=float(factor))
        return m

    def km_table(self) -> pd.DataFrame:
        return pd.DataFrame(self.dist_m / 1000.0, index=self.ids, columns=self.ids).round(2)

    def min_table(self) -> pd.DataFrame:
        return pd.DataFrame(self.time_s / 60.0, index=self.ids, columns=self.ids).round(1)

    # ---- lưu theo đúng định dạng của TV4 (travel_matrix.csv dạng dài + locations.csv + meta)
    def save(self, folder, ds: Optional[Dataset] = None) -> Path:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        rows = []
        for i, a in enumerate(self.ids):
            for j, b in enumerate(self.ids):
                if i == j:
                    continue
                rows.append({"ma_di": a, "ma_den": b, "khoang_cach_m": int(self.dist_m[i, j]),
                             "thoi_gian_s": int(self.time_s[i, j]),
                             "khoang_cach_km": round(self.dist_m[i, j] / 1000.0, 3),
                             "thoi_gian_phut": round(self.time_s[i, j] / 60.0, 2), "nguon": self.source})
        pd.DataFrame(rows).to_csv(folder / "travel_matrix.csv", index=False, encoding="utf-8-sig")
        if ds is not None:
            _locations_df(ds).to_csv(folder / "locations.csv", index=False, encoding="utf-8-sig")
        meta = dict(self.meta)
        meta.update({"provider": self.source, "created_by": "Smart Logistics App",
                     "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "n_locations": len(self.ids)})
        (folder / "travel_matrix_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return folder / "travel_matrix.csv"


def _from_result(ds: Dataset, res, source: str) -> Matrix:
    locs = _locations_df(ds)
    dist = np.asarray(res.dist_m, dtype=float)
    dur = np.asarray(res.dur_s, dtype=float)
    if np.isnan(dist).any() or np.isnan(dur).any():
        bad = int(np.isnan(dist).sum())
        raise MatrixMismatch(f"Nguồn bản đồ không tìm được đường cho {bad} cặp địa điểm (kiểm tra tọa độ).")
    np.fill_diagonal(dist, 0)
    np.fill_diagonal(dur, 0)
    tm = tl.TravelMatrix(locs["ma_vi_tri"].tolist(), np.rint(dist), np.rint(dur),
                         sources=np.asarray(res.nguon, dtype=object), locations=locs, meta=dict(res.meta))
    return Matrix(tm, source, dict(res.meta))


def build_estimate(ds: Dataset, circuity: float = 1.35, speed_kmh: float = 25.0) -> Matrix:
    """Ma trận ước lượng offline (giả định của TV4: hệ số 1,35, tốc độ 25 km/h)."""
    res = EstimateProvider(circuity=circuity, speed_kmh=speed_kmh).compute(_locations_df(ds))
    return _from_result(ds, res, "uoc_luong")


def build_osrm(ds: Dataset, base_url: str = OSRM_URL, timeout: float = 30.0) -> Matrix:
    """Ma trận theo mạng đường thực từ OSRM (cần Internet). Ghi nguồn: © OpenStreetMap contributors."""
    res = OSRMProvider(base_url=base_url, timeout=timeout, retries=2).compute(_locations_df(ds))
    return _from_result(ds, res, "osrm")


def load_csv(path, ds: Optional[Dataset] = None) -> Matrix:
    """Nạp travel_matrix.csv do TV4 (hoặc app) tạo; kiểm tra phủ đủ địa điểm của bộ dữ liệu."""
    path = Path(path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tm = tl.TravelMatrix.from_csv(path, warn_if_estimate=False)
    src = ""
    if tm.sources is not None:
        vals = {str(v) for v in np.asarray(tm.sources).ravel() if str(v)}
        src = vals.pop() if len(vals) == 1 else ("hon_hop" if vals else "")
    if not src:
        src = str(tm.provider)
        src = {"estimate": "uoc_luong", "osrm": "osrm", "google": "google_routes"}.get(src, src)
    m = Matrix(tm, src, getattr(tm, "meta", {}) or {})
    if ds is not None:
        m.check_covers(ds)
    return m


class NoRoadMatrix(Exception):
    """Chưa có quãng đường thực cho bộ dữ liệu và không lấy được từ OSRM."""


def moved_locations(ds: Dataset, m: Matrix, tol_deg: float = 1e-5) -> List[str]:
    """Mã các địa điểm có tọa độ khác lúc lấy quãng đường, theo locations.csv lưu cạnh ma trận (1e-5 độ là khoảng 1 m).

    Không có locations.csv thì không so được và trả về danh sách rỗng."""
    locs = m.tm.locations
    if locs is None or not {"ma_vi_tri", "vi_do", "kinh_do"} <= set(locs.columns):
        return []
    was = {str(r.ma_vi_tri).strip(): (float(r.vi_do), float(r.kinh_do)) for r in locs.itertuples()}
    return [p.id for p in [*ds.depots.values(), *ds.orders]
            if p.id in was and max(abs(p.lat - was[p.id][0]), abs(p.lon - was[p.id][1])) > tol_deg]


def saved_road_matrix(ds: Dataset) -> Optional[Matrix]:
    """travel_matrix.csv trong thư mục dữ liệu nếu là quãng đường thực (OSRM, Google), phủ đủ địa điểm và tọa độ
    chưa đổi từ lúc lấy. Tệp ước lượng đường chim bay bị bỏ qua."""
    p = find_saved_matrix(ds)
    if p is None:
        return None
    try:
        m = load_csv(p, ds)
        if m.is_estimate or m.source in ("", "hon_hop"):
            return None
        moved = moved_locations(ds, m)
    except Exception:  # noqa: BLE001
        return None
    if moved:
        _log.info("Tọa độ của %s đã đổi, quãng đường đã lưu của %s không còn đúng", ", ".join(moved[:6]), ds.name)
        return None
    return m


def moved_note(ds: Dataset) -> str:
    """Câu báo khi quãng đường đã lưu bị bỏ vì tọa độ đổi; rỗng nếu không phải trường hợp này."""
    p = find_saved_matrix(ds)
    try:
        m = load_csv(p, ds) if p is not None else None
        moved = moved_locations(ds, m) if m is not None and not m.is_estimate else []
    except Exception:  # noqa: BLE001
        moved = []
    if not moved:
        return ""
    more = f" và {len(moved) - 4} địa điểm khác" if len(moved) > 4 else ""
    return f"Tọa độ của {', '.join(moved[:4])}{more} đã đổi nên phải lấy lại quãng đường."


def road_matrix(ds: Dataset, base_url: str = OSRM_URL, save: bool = True, timeout: float = 30.0) -> Matrix:
    """Quãng đường thực của bộ dữ liệu: bản đã lưu nếu còn đúng, nếu không thì lấy từ OSRM và lưu vào thư mục dữ liệu."""
    m = saved_road_matrix(ds)
    if m is not None:
        return m
    _log.info("Lấy ma trận OSRM cho %s (%d địa điểm) từ %s", ds.name, len(ds.location_ids()), base_url)
    try:
        m = build_osrm(ds, base_url, timeout)
    except Exception as exc:  # noqa: BLE001
        _log.warning("Không lấy được ma trận OSRM cho %s: %s", ds.name, exc)
        raise NoRoadMatrix(
            (moved_note(ds) + " " if moved_note(ds) else "Chưa có quãng đường thực cho bộ dữ liệu này. ")
            + f"Không lấy được từ máy chủ OSRM ({str(exc).rstrip('.')}). Kết nối Internet rồi mở lại bộ dữ liệu, "
            "hoặc nạp tệp travel_matrix.csv đường thực ở trang Quãng đường.") from exc
    if save:
        try:
            m.save(ds.folder, ds)
        except OSError as exc:
            _log.warning("Không lưu được travel_matrix.csv vào %s: %s", ds.folder, exc)
    return m


def remap_by_location(ds: Dataset, src_ds: Dataset, src: Matrix) -> Matrix:
    """Ma trận cho ds lấy từ ma trận đường thực src của src_ds, khi mọi địa điểm của ds trùng tọa độ một địa điểm
    của src_ds (ví dụ các trường hợp kiểm thử TC sao từ bộ gốc, đơn thử đặt cùng chỗ với D05)."""
    key = lambda la, lo: (round(float(la), 6), round(float(lo), 6))  # noqa: E731
    where = {}
    for d in src_ds.depots.values():
        where.setdefault(key(d.lat, d.lon), d.id)
    for o in src_ds.orders:
        where.setdefault(key(o.lat, o.lon), o.id)
    locs = _locations_df(ds)
    try:
        pick = [src.index[where[key(r.vi_do, r.kinh_do)]] for r in locs.itertuples()]
    except KeyError as exc:
        raise MatrixMismatch("Có địa điểm không trùng tọa độ với bộ dữ liệu gốc; cần lấy quãng đường từ OSRM.") from exc
    dist = src.dist_m[np.ix_(pick, pick)].astype(float)
    dur = src.time_s[np.ix_(pick, pick)].astype(float)
    np.fill_diagonal(dist, 0)
    np.fill_diagonal(dur, 0)
    n = len(pick)
    meta = dict(src.meta)
    meta["remap_from"] = str(getattr(src_ds, "folder", ""))
    tm = tl.TravelMatrix(locs["ma_vi_tri"].tolist(), dist, dur, sources=np.full((n, n), src.source, dtype=object),
                         locations=locs, meta=meta)
    return Matrix(tm, src.source, meta)


def find_saved_matrix(ds: Dataset) -> Optional[Path]:
    """travel_matrix.csv nằm cùng thư mục dữ liệu (nếu có và phủ đủ địa điểm)."""
    p = Path(ds.folder) / "travel_matrix.csv"
    return p if p.is_file() else None


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))
