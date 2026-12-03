#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
travel_lookup.py - Thư viện tra cứu ma trận đường đi (dành cho Thành viên 2 / OR-Tools)
=====================================================================================

Đọc file `output/travel_matrix.csv` + `output/locations.csv` do TV4 bàn giao và cung cấp:

  * tra cứu nhanh khoảng cách / thời gian giữa 2 địa điểm;
  * tính tổng quãng đường + thời gian lái xe của MỘT tuyến (danh sách mã địa điểm);
  * xuất ma trận số nguyên (mét, giây) để đưa thẳng vào OR-Tools.

Quy ước (khớp với giai_thich_cot.csv của dự án):
  * Mã địa điểm = mã kho (K01, K02, ...) hoặc mã đơn (D01, ..., D10).
  * Khoảng cách: mét (số nguyên) | Thời gian: giây (số nguyên).
  * Ma trận BẤT ĐỐI XỨNG: d(A->B) có thể khác d(B->A) (đường một chiều).
  * Đường chéo d(A->A) = 0 và KHÔNG nằm trong file CSV (file chỉ chứa A != B).
  * Thời gian là thời gian di chuyển ƯỚC TÍNH, KHÔNG gồm thời gian dỡ hàng
    (thoi_gian_phuc_vu_phut trong orders.csv do TV2 cộng thêm).

Chạy thử từ dòng lệnh:
    python travel_lookup.py K01 D02 D03 K01
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pandas as pd

ENCODING = "utf-8-sig"  # CSV của dự án: UTF-8 có BOM

# ---- Tên cột (một nguồn sự thật duy nhất, build_travel_matrix.py cũng import từ đây) ----
COL_FROM = "ma_di"
COL_TO = "ma_den"
COL_DIST_M = "khoang_cach_m"
COL_TIME_S = "thoi_gian_s"
COL_DIST_KM = "khoang_cach_km"
COL_TIME_MIN = "thoi_gian_phut"
COL_SOURCE = "nguon"
MATRIX_COLUMNS = [COL_FROM, COL_TO, COL_DIST_M, COL_TIME_S, COL_DIST_KM, COL_TIME_MIN, COL_SOURCE]
LOCATION_COLUMNS = ["loc_idx", "ma_vi_tri", "loai", "ten", "dia_chi", "vi_do", "kinh_do"]

HERE = Path(__file__).resolve().parent
# Giữ lại để tương thích ngược với mã đã import (bản đầu). from_csv() mới KHÔNG dùng cố định hai đường dẫn này nữa.
DEFAULT_MATRIX_CSV = HERE / "output" / "travel_matrix.csv"
DEFAULT_LOCATIONS_CSV = HERE / "output" / "locations.csv"

ENV_OUTPUT_DIR = "TV4_OUTPUT_DIR"


def output_dir_candidates() -> list:
    """Nơi tìm travel_matrix.csv khi không chỉ rõ đường dẫn (ưu tiên từ trên xuống):
    biến môi trường TV4_OUTPUT_DIR; output/ cạnh file này; output/ ở thư mục cha (file đặt trong core/);
    tv4_travel_matrix/output ở cạnh/cha file này; rồi các thư mục tương ứng tính từ thư mục hiện tại."""
    cands = []
    if os.environ.get(ENV_OUTPUT_DIR):
        cands.append(Path(os.environ[ENV_OUTPUT_DIR]))
    cands += [HERE / "output", HERE.parent / "output",
              HERE / "tv4_travel_matrix" / "output", HERE.parent / "tv4_travel_matrix" / "output",
              Path.cwd() / "output", Path.cwd() / "tv4_travel_matrix" / "output"]
    return list(dict.fromkeys(cands))


def find_output_dir() -> Path:
    """Thư mục đầu tiên chứa travel_matrix.csv (nếu không có: output/ cạnh file này, để báo lỗi rõ ràng)."""
    for c in output_dir_candidates():
        if (c / "travel_matrix.csv").is_file():
            return c
    return HERE / "output"


class MatrixError(ValueError):
    """File ma trận/địa điểm sai, thiếu cặp, lặp cặp... (kế thừa ValueError nên `except ValueError` vẫn bắt được)."""


class RouteError(ValueError):
    """Tuyến không hợp lệ (điểm lặp, kho nằm giữa tuyến, kho/điểm giao nhầm loại...)."""


class UnknownLocationError(KeyError):
    """Mã địa điểm không có trong ma trận: gõ sai, hoặc TV1 vừa thêm đơn mà ma trận chưa được tạo lại.

    (Kế thừa KeyError; __str__ trả nguyên văn thông báo - KeyError mặc định sẽ bọc thêm dấu nháy.)
    """

    def __init__(self, message: str, codes=()):
        super().__init__(message)
        self.message = message
        self.codes = tuple(codes)

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True)
class Leg:
    """Một chặng A -> B."""
    ma_di: str
    ma_den: str
    khoang_cach_km: float
    thoi_gian_phut: float


@dataclass(frozen=True)
class RouteTotals:
    """Tổng hợp của một tuyến (chỉ phần di chuyển, chưa gồm thời gian dỡ hàng)."""
    route: tuple
    legs: tuple
    khoang_cach_km: float
    thoi_gian_di_chuyen_phut: float
    khoang_cach_m: int
    thoi_gian_di_chuyen_s: int


class TravelMatrix:
    """Ma trận khoảng cách (m) và thời gian (s) giữa mọi cặp địa điểm.

    Thứ tự `ids` chính là chỉ số hàng/cột (0..n-1) - dùng làm "node index" khi đưa vào OR-Tools.
    """

    def __init__(self, ids: Sequence[str], dist_m, dur_s, *, sources=None,
                 locations: Optional[pd.DataFrame] = None, meta: Optional[dict] = None,
                 kinds: Optional[dict] = None):
        self.ids = [str(i) for i in ids]
        n = len(self.ids)
        if n == 0:
            raise MatrixError("Danh sách địa điểm rỗng.")
        if len(set(self.ids)) != n:
            raise MatrixError("Mã địa điểm bị trùng nhau.")
        d = np.asarray(dist_m, dtype=float)
        t = np.asarray(dur_s, dtype=float)
        if d.shape != (n, n) or t.shape != (n, n):
            raise MatrixError(f"Ma trận phải có kích thước {n}x{n}, nhận được {d.shape} và {t.shape}.")
        if not (np.isfinite(d).all() and np.isfinite(t).all()):
            raise MatrixError("Ma trận chứa giá trị NaN/vô cực.")
        if (d < 0).any() or (t < 0).any():
            raise MatrixError("Ma trận chứa giá trị âm.")
        if np.any(np.diag(d) != 0) or np.any(np.diag(t) != 0):
            raise MatrixError("Đường chéo ma trận phải bằng 0.")
        self._dist_m = np.rint(d).astype(np.int64)
        self._dur_s = np.rint(t).astype(np.int64)
        self._index = {loc_id: k for k, loc_id in enumerate(self.ids)}
        self.sources = sources  # ma trận nhãn nguồn (n x n) hoặc None
        self.locations = locations
        self.meta = meta or {}
        # loại địa điểm: 'kho' | 'diem_giao' (rỗng nếu không có locations.csv -> bỏ qua các kiểm tra theo loại)
        if kinds is not None:
            self._kind = {str(k): v for k, v in kinds.items()}
        elif locations is not None and {"ma_vi_tri", "loai"} <= set(locations.columns):
            self._kind = dict(zip(locations["ma_vi_tri"].astype(str).str.strip(), locations["loai"]))
        else:
            self._kind = {}

    # ------------------------------------------------------------------ nạp dữ liệu
    @classmethod
    def from_csv(cls, matrix_csv=None, locations_csv="auto",
                 meta_json=None, warn_if_estimate: bool = True) -> "TravelMatrix":
        """Nạp từ travel_matrix.csv (+ locations.csv, + travel_matrix_meta.json nếu có).

        matrix_csv=None  -> tự tìm output/travel_matrix.csv (xem output_dir_candidates; đặt TV4_OUTPUT_DIR nếu cần).
        locations_csv="auto" -> locations.csv CÙNG THƯ MỤC với ma trận; None -> không dùng locations.csv
        (khi đó không biết kho/điểm giao và thứ tự node suy ra từ ma trận)."""
        if matrix_csv is None:
            matrix_csv = find_output_dir() / "travel_matrix.csv"
        matrix_csv = Path(matrix_csv)
        if isinstance(locations_csv, str) and locations_csv == "auto":
            locations_csv = matrix_csv.with_name("locations.csv")
        if not matrix_csv.exists():
            searched = "; ".join(str(c) for c in output_dir_candidates()[:6])
            raise FileNotFoundError(
                f"Không thấy {matrix_csv}. Hãy chạy `python build_travel_matrix.py` (TV4) trước, hoặc chỉ rõ đường dẫn / "
                f"đặt biến môi trường {ENV_OUTPUT_DIR}. Đã tìm trong: {searched}")
        df = pd.read_csv(matrix_csv, encoding=ENCODING,
                         dtype={COL_FROM: str, COL_TO: str, COL_SOURCE: str})
        missing_cols = [c for c in (COL_FROM, COL_TO, COL_DIST_M, COL_TIME_S) if c not in df.columns]
        if missing_cols:
            raise MatrixError(f"{matrix_csv.name} thiếu cột {missing_cols}.")
        df[COL_FROM] = df[COL_FROM].str.strip()
        df[COL_TO] = df[COL_TO].str.strip()
        if df[[COL_DIST_M, COL_TIME_S]].isna().any().any():
            bad = df[df[[COL_DIST_M, COL_TIME_S]].isna().any(axis=1)].head(3)
            raise MatrixError(f"{matrix_csv.name} có ô trống ở khoảng cách/thời gian, ví dụ:\n{bad}")

        # Danh sách địa điểm: ưu tiên locations.csv (có thứ tự loc_idx), nếu không thì suy ra từ ma trận
        locations = None
        locations_csv = Path(locations_csv) if locations_csv else None
        if locations_csv is not None and locations_csv.exists():
            locations = pd.read_csv(locations_csv, encoding=ENCODING, dtype={"ma_vi_tri": str, "loai": str})
            lack = [c for c in ("loc_idx", "ma_vi_tri", "loai") if c not in locations.columns]
            if lack:
                raise MatrixError(f"{locations_csv.name} thiếu cột {lack}.")
            locations = locations.sort_values("loc_idx")
            ids = locations["ma_vi_tri"].str.strip().tolist()
        else:
            ids = list(dict.fromkeys(df[COL_FROM].tolist() + df[COL_TO].tolist()))

        index = {loc_id: k for k, loc_id in enumerate(ids)}
        n = len(ids)

        # Bỏ dòng tự-đến-chính-mình (nếu có) sau khi kiểm tra phải bằng 0
        same = df[COL_FROM] == df[COL_TO]
        if same.any():
            if (df.loc[same, [COL_DIST_M, COL_TIME_S]] != 0).any().any():
                raise MatrixError("Có dòng A->A với khoảng cách/thời gian khác 0.")
            df = df.loc[~same]

        if df.duplicated([COL_FROM, COL_TO]).any():
            dup = df[df.duplicated([COL_FROM, COL_TO], keep=False)].head(4)
            raise MatrixError(f"Có cặp (đi, đến) bị lặp:\n{dup[[COL_FROM, COL_TO]]}")

        ii = df[COL_FROM].map(index)
        jj = df[COL_TO].map(index)
        if ii.isna().any() or jj.isna().any():
            unknown = sorted(set(df.loc[ii.isna(), COL_FROM]) | set(df.loc[jj.isna(), COL_TO]))
            raise MatrixError(f"Mã địa điểm trong ma trận không có trong danh sách địa điểm: {unknown}")
        ii = ii.to_numpy(dtype=int)
        jj = jj.to_numpy(dtype=int)

        dist = np.zeros((n, n), dtype=float)
        dur = np.zeros((n, n), dtype=float)
        have = np.eye(n, dtype=bool)
        dist[ii, jj] = df[COL_DIST_M].to_numpy(dtype=float)
        dur[ii, jj] = df[COL_TIME_S].to_numpy(dtype=float)
        have[ii, jj] = True
        if not have.all():
            mi, mj = np.nonzero(~have)
            examples = [f"{ids[a]}->{ids[b]}" for a, b in list(zip(mi, mj))[:5]]
            raise MatrixError(f"Thiếu {len(mi)} cặp trong ma trận, ví dụ: {examples}")

        sources = None
        if COL_SOURCE in df.columns:
            sources = np.full((n, n), "", dtype=object)
            sources[ii, jj] = df[COL_SOURCE].fillna("").to_numpy(dtype=object)

        meta_path = Path(meta_json) if meta_json else matrix_csv.with_name("travel_matrix_meta.json")
        meta = {}
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))

        tm = cls(ids, dist, dur, sources=sources, locations=locations, meta=meta)
        if warn_if_estimate and tm.is_estimate:
            warnings.warn(
                "travel_matrix hiện là ƯỚC LƯỢNG (đường chim bay x hệ số), KHÔNG phải dữ liệu theo mạng "
                "đường. Chạy `python build_travel_matrix.py --provider osrm` để lấy dữ liệu đường thực "
                "trước khi đánh giá chính thức.", UserWarning, stacklevel=2)
        return tm

    # ------------------------------------------------------------------ thuộc tính
    @property
    def n(self) -> int:
        return len(self.ids)

    @property
    def provider(self) -> str:
        return str(self.meta.get("provider", "khong_ro"))

    @property
    def is_estimate(self) -> bool:
        if self.meta.get("provider") == "estimate":
            return True
        if self.sources is not None:
            return bool((self.sources == "uoc_luong").any())
        return False

    def idx(self, loc_id: str) -> int:
        """Chỉ số hàng/cột của một mã địa điểm."""
        try:
            return self._index[loc_id]
        except (KeyError, TypeError):
            raise UnknownLocationError(self._unknown_message([loc_id]), [loc_id]) from None

    def _unknown_message(self, missing) -> str:
        """Thông báo rõ ràng + gợi ý mã gần giống (vd 'D1' -> 'D01', 'd02' -> 'D02')."""
        parts = []
        for m in missing[:5]:
            near = difflib.get_close_matches(str(m).strip().upper(), self.ids, n=2, cutoff=0.6)
            parts.append(f"'{m}'" + (f" (có phải {' / '.join(near)}?)" if near else ""))
        more = f" ... (+{len(missing) - 5} mã khác)" if len(missing) > 5 else ""
        shown = self.ids if len(self.ids) <= 14 else self.ids[:6] + ["..."] + self.ids[-4:]
        return (f"{len(missing)} mã địa điểm không có trong ma trận: {', '.join(parts)}{more}. "
                f"Mã có trong ma trận ({self.n}): {shown}. Nếu TV1 vừa thêm đơn/địa điểm -> chạy lại "
                f"`python build_travel_matrix.py`; nếu chỉ gõ sai -> sửa mã.")

    def missing_ids(self, codes: Sequence[str]) -> list:
        """Các mã (không trùng, giữ thứ tự) KHÔNG có trong ma trận."""
        seen, out = set(), []
        for c in codes:
            c = str(c)
            if c not in self._index and c not in seen:
                seen.add(c)
                out.append(c)
        return out

    def require(self, codes: Sequence[str]) -> None:
        """Báo lỗi MỘT LẦN cho mọi mã chưa có trong ma trận (thay vì lỗi lẻ tẻ giữa lúc dựng mô hình)."""
        missing = self.missing_ids(codes)
        if missing:
            raise UnknownLocationError(self._unknown_message(missing), missing)

    def kind(self, loc_id: str) -> Optional[str]:
        """'kho' | 'diem_giao' | None (không rõ). Lỗi nếu mã không tồn tại."""
        self.idx(loc_id)
        return self._kind.get(loc_id)

    @property
    def depots(self) -> list:
        return [i for i in self.ids if self._kind.get(i) == "kho"]

    @property
    def customers(self) -> list:
        return [i for i in self.ids if self._kind.get(i) == "diem_giao"]

    # ------------------------------------------------------------------ tra cứu 1 cặp
    def dist_m(self, a: str, b: str) -> int:
        return int(self._dist_m[self.idx(a), self.idx(b)])

    def dist_km(self, a: str, b: str) -> float:
        return self.dist_m(a, b) / 1000.0

    def time_s(self, a: str, b: str) -> int:
        return int(self._dur_s[self.idx(a), self.idx(b)])

    def time_min(self, a: str, b: str) -> float:
        return self.time_s(a, b) / 60.0

    # ------------------------------------------------------------------ tuyến
    def route_totals(self, route: Sequence[str]) -> RouteTotals:
        """Tổng quãng đường/thời gian di chuyển của tuyến, ví dụ ['K01','D02','D03','K01']."""
        route = [str(r) for r in route]
        if len(route) < 2:
            raise RouteError("Tuyến phải có ít nhất 2 địa điểm (điểm đi và điểm đến).")
        legs = []
        tot_m = 0
        tot_s = 0
        for a, b in zip(route[:-1], route[1:]):
            m, s = self.dist_m(a, b), self.time_s(a, b)
            tot_m += m
            tot_s += s
            legs.append(Leg(a, b, m / 1000.0, s / 60.0))
        return RouteTotals(tuple(route), tuple(legs), tot_m / 1000.0, tot_s / 60.0, tot_m, tot_s)

    def round_trip(self, depot: str, stops: Sequence[str]) -> RouteTotals:
        """Tuyến của MỘT xe: kho -> các điểm giao theo thứ tự -> về đúng kho đó.

        Kiểm tra: mã tồn tại; `depot` là kho; các điểm dừng là điểm giao, không lặp, không chứa kho.
        `stops` rỗng = xe không chạy (tổng 0)."""
        stops = [str(x) for x in stops]
        self.require([depot, *stops])
        if self._kind:
            if self._kind.get(depot) != "kho":
                raise RouteError(f"'{depot}' không phải kho (loại: {self._kind.get(depot)}). Kho hợp lệ: {self.depots}")
            wrong = [x for x in stops if self._kind.get(x) != "diem_giao"]
            if wrong:
                raise RouteError(f"Các điểm dừng {wrong} không phải điểm giao (kho không được nằm giữa tuyến).")
        dup = sorted({x for x in stops if stops.count(x) > 1})
        if dup:
            raise RouteError(f"Điểm giao bị ghé nhiều lần trong cùng một tuyến: {dup}")
        return self.route_totals([depot, *stops, depot])

    # ------------------------------------------------------------------ xuất cho OR-Tools
    def ortools_data(self, vehicle_depots: Sequence[str]) -> dict:
        """Dữ liệu sẵn cho OR-Tools. `vehicle_depots[v]` = mã kho của xe v (theo vehicles.csv; xe về đúng kho đó).

        Trả về dict: ids (thứ tự node), num_vehicles, starts, ends (chỉ số node), distance_matrix (mét, int),
        time_matrix (giây, int). Dùng: RoutingIndexManager(len(ids), num_vehicles, starts, ends)."""
        vehicle_depots = [str(d) for d in vehicle_depots]
        if not vehicle_depots:
            raise RouteError("Danh sách kho của xe rỗng.")
        self.require(vehicle_depots)
        if self._kind:
            bad = sorted({d for d in vehicle_depots if self._kind.get(d) != "kho"})
            if bad:
                raise RouteError(f"{bad} không phải kho (nhầm mã đơn vào ma_kho_quan_ly?). Kho hợp lệ: {self.depots}")
        starts = [self.idx(d) for d in vehicle_depots]
        return {"ids": list(self.ids), "num_vehicles": len(starts), "starts": starts, "ends": list(starts),
                "distance_matrix": self.distance_matrix_m().tolist(), "time_matrix": self.time_matrix_s().tolist()}

    def _select(self, ids: Optional[Sequence[str]]) -> np.ndarray:
        if ids is None:
            return np.arange(self.n)
        return np.array([self.idx(i) for i in ids], dtype=int)

    def distance_matrix_m(self, ids: Optional[Sequence[str]] = None) -> np.ndarray:
        """Ma trận khoảng cách (mét, int64). `ids` = thứ tự node mong muốn (mặc định = self.ids)."""
        sel = self._select(ids)
        return self._dist_m[np.ix_(sel, sel)].copy()

    def time_matrix_s(self, ids: Optional[Sequence[str]] = None) -> np.ndarray:
        """Ma trận thời gian di chuyển (giây, int64). KHUYẾN NGHỊ dùng cho Time Dimension của OR-Tools."""
        sel = self._select(ids)
        return self._dur_s[np.ix_(sel, sel)].copy()

    def time_matrix_min(self, ids: Optional[Sequence[str]] = None, rounding: str = "ceil") -> np.ndarray:
        """Ma trận thời gian theo PHÚT (int64). rounding: 'ceil' (an toàn cho hạn giao) | 'round' | 'floor'.
        Lưu ý: làm tròn từng cung rồi cộng dồn sẽ lệch tổng; ưu tiên time_matrix_s nếu cần chính xác."""
        fn = {"ceil": np.ceil, "round": np.rint, "floor": np.floor}.get(rounding)
        if fn is None:
            raise ValueError("rounding phải là 'ceil', 'round' hoặc 'floor'.")
        return fn(self.time_matrix_s(ids) / 60.0).astype(np.int64)

    def submatrix(self, ids: Sequence[str]) -> "TravelMatrix":
        """Ma trận con theo danh sách mã (giữ thứ tự `ids`) - tiện cho bài test tuyến nhỏ."""
        sel = self._select(ids)
        src = None if self.sources is None else self.sources[np.ix_(sel, sel)]
        return TravelMatrix(list(ids), self._dist_m[np.ix_(sel, sel)], self._dur_s[np.ix_(sel, sel)],
                            sources=src, meta=self.meta,
                            kinds={i: self._kind[i] for i in ids if i in self._kind})

    def __repr__(self) -> str:
        return f"TravelMatrix(n={self.n}, provider={self.provider!r}, ids={self.ids})"


# ---------------------------------------------------------------------- CLI nhỏ
def _main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf:
            reconf(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Tính quãng đường/thời gian của một tuyến từ travel_matrix.csv")
    ap.add_argument("route", nargs="+", help="Dãy mã địa điểm, ví dụ: K01 D02 D03 K01")
    ap.add_argument("--matrix", default=None, help="mặc định: tự tìm output/travel_matrix.csv")
    ap.add_argument("--locations", default="auto", help="mặc định: locations.csv cùng thư mục với ma trận")
    args = ap.parse_args(argv)
    try:
        tm = TravelMatrix.from_csv(args.matrix, args.locations)
        tot = tm.route_totals(args.route)
    except (UnknownLocationError, MatrixError, RouteError, FileNotFoundError) as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        return 2
    print(f"Nguồn dữ liệu: {tm.provider}")
    for leg in tot.legs:
        print(f"  {leg.ma_di} -> {leg.ma_den}: {leg.khoang_cach_km:7.3f} km | {leg.thoi_gian_phut:6.2f} phút")
    print(f"TỔNG: {tot.khoang_cach_km:.3f} km | {tot.thoi_gian_di_chuyen_phut:.2f} phút di chuyển "
          f"(chưa gồm thời gian dỡ hàng)")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
