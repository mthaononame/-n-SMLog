# -*- coding: utf-8 -*-
"""Kiểm chứng bộ giải trên bộ dữ liệu chuẩn quốc tế Solomon (VRPTW, 1987).

Bộ Solomon gồm 56 bài, mỗi bài 1 kho và 100 khách hàng, chia sáu nhóm C1, C2, R1, R2, RC1, RC2. Đây là bộ dữ liệu
được dùng nhiều nhất để so sánh các thuật toán định tuyến có khung giờ. Kết quả tốt nhất đã công bố (best known
solution, BKS) lấy theo bảng của SINTEF với mục tiêu phân cấp: (1) ít xe nhất, (2) tổng quãng đường ngắn nhất;
khoảng cách Euclid tính bằng số thực, thời gian di chuyển bằng khoảng cách.

Mô-đun này đưa bài Solomon vào ĐÚNG bộ giải của ứng dụng (ils.solve_plan; solver="or" để chạy OR-Tools), không viết mô hình riêng:
- thời gian nhân hệ số SCALE rồi làm tròn LÊN, nên mọi phương án tìm được đều khả thi với thời gian thực;
- chi phí cố định mỗi xe rất lớn so với tổng quãng đường, để bộ giải ưu tiên giảm số xe như mục tiêu phân cấp;
- Solomon yêu cầu BẮT ĐẦU phục vụ trước hạn (due date), còn ứng dụng yêu cầu dỡ xong trước giờ kết thúc,
  nên giờ kết thúc đưa vào mô hình = due date + thời gian phục vụ.
Sau khi giải, quãng đường và tính khả thi được tính lại bằng số thực, độc lập với bộ giải.
"""
from __future__ import annotations

import csv
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import numpy as np

from .models import Dataset, Depot, Order, Vehicle

SCALE = 100            # 1 đơn vị thời gian Solomon = 100 đơn vị trong mô hình
FIXED_COST = 10 ** 7   # chi phí cố định một xe (lớn hơn mọi tổng quãng đường có thể)
DEPOT_ID = "D0"

# Kết quả tốt nhất đã công bố, bảng SINTEF "VRPTW 100 customers" (số xe, tổng quãng đường).
BKS: Dict[str, tuple] = {
    "c101": (10, 828.94), "c102": (10, 828.94), "c103": (10, 828.06), "c104": (10, 824.78),
    "c105": (10, 828.94), "c106": (10, 828.94), "c107": (10, 828.94), "c108": (10, 828.94),
    "c109": (10, 828.94),
    "c201": (3, 591.56), "c202": (3, 591.56), "c203": (3, 591.17), "c204": (3, 590.60),
    "c205": (3, 588.88), "c206": (3, 588.49), "c207": (3, 588.29), "c208": (3, 588.32),
    "r101": (19, 1650.80), "r102": (17, 1486.12), "r103": (13, 1292.68), "r104": (9, 1007.31),
    "r105": (14, 1377.11), "r106": (12, 1252.03), "r107": (10, 1104.66), "r108": (9, 960.88),
    "r109": (11, 1194.73), "r110": (10, 1118.84), "r111": (10, 1096.73), "r112": (9, 982.14),
    "r201": (4, 1252.37), "r202": (3, 1191.70), "r203": (3, 939.50), "r204": (2, 825.52),
    "r205": (3, 994.43), "r206": (3, 906.14), "r207": (2, 890.61), "r208": (2, 726.82),
    "r209": (3, 909.16), "r210": (3, 939.37), "r211": (2, 885.71),
    "rc101": (14, 1696.95), "rc102": (12, 1554.75), "rc103": (11, 1261.67), "rc104": (10, 1135.48),
    "rc105": (13, 1629.44), "rc106": (11, 1424.73), "rc107": (11, 1230.48), "rc108": (10, 1139.82),
    "rc201": (4, 1406.94), "rc202": (3, 1365.65), "rc203": (3, 1049.62), "rc204": (3, 798.46),
    "rc205": (4, 1297.65), "rc206": (3, 1146.32), "rc207": (3, 1061.14), "rc208": (3, 828.14),
}


@dataclass
class Customer:
    id: int
    x: float
    y: float
    demand: float
    ready: float
    due: float
    service: float


@dataclass
class Instance:
    name: str
    n_vehicles: int
    capacity: float
    depot: Customer
    customers: List[Customer]

    def dist(self, a: Customer, b: Customer) -> float:
        return math.hypot(a.x - b.x, a.y - b.y)


def read_instance(path: Path, n_customers: Optional[int] = None) -> Instance:
    """Đọc tệp Solomon dạng văn bản chuẩn. n_customers: chỉ lấy n khách đầu (bản 25 và 50 khách của Solomon)."""
    lines = [ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines()]
    name = lines[0]
    k = next(i for i, ln in enumerate(lines) if ln.upper().startswith("NUMBER"))
    nv, cap = lines[k + 1].split()[:2]
    rows = []
    for ln in lines[k + 2:]:
        parts = ln.split()
        if len(parts) == 7 and all(p.replace(".", "", 1).isdigit() for p in parts):
            rows.append(Customer(int(parts[0]), *map(float, parts[1:])))
    depot, customers = rows[0], rows[1:]
    if n_customers:
        customers = customers[:n_customers]
    return Instance(name, int(nv), float(cap), depot, customers)


class EuclidMatrix:
    """Ma trận khoảng cách Euclid có cùng giao diện với matrix.Matrix (km, minutes, ids, dist_m, time_min)."""

    source = "euclid"
    source_label = "Euclid (bộ chuẩn Solomon)"
    is_estimate = False

    def __init__(self, inst: Instance, scale: int = SCALE):
        nodes = [inst.depot] + inst.customers
        self.ids = [DEPOT_ID] + [f"C{c.id}" for c in inst.customers]
        self.index = {x: i for i, x in enumerate(self.ids)}
        xy = np.array([[c.x, c.y] for c in nodes], dtype=float)
        d = np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(axis=2))
        self.real = d
        self.dist_m = np.rint(d * 1000).astype(np.int64)        # "mét" = phần nghìn đơn vị Solomon
        self.time_min = np.ceil(d * scale - 1e-9).astype(np.int64)
        self.time_s = self.time_min * 60
        self.meta: dict = {}

    def km(self, a: str, b: str) -> float:
        return float(self.dist_m[self.index[a], self.index[b]]) / 1000.0

    def minutes(self, a: str, b: str) -> int:
        return int(self.time_min[self.index[a], self.index[b]])


def to_dataset(inst: Instance, scale: int = SCALE, fixed_cost: float = FIXED_COST):
    """Chuyển bài Solomon thành Dataset + ma trận của ứng dụng."""
    s = scale
    depot = Depot(DEPOT_ID, "Kho", "", inst.depot.y, inst.depot.x)
    vehicles = [Vehicle(f"V{k + 1:02d}", DEPOT_ID, inst.capacity, 1.0, int(inst.depot.ready * s),
                        int(inst.depot.due * s), 1000.0, float(fixed_cost)) for k in range(inst.n_vehicles)]
    orders = [Order(f"C{c.id}", f"Khách {c.id}", "", c.y, c.x, c.demand, 0.0, int(round(c.service * s)),
                    int(round(c.ready * s)), int(round((c.due + c.service) * s)), [DEPOT_ID])
              for c in inst.customers]
    ds = Dataset(inst.name, Path("."), {DEPOT_ID: depot}, vehicles, orders)
    return ds, EuclidMatrix(inst, s)


def check(inst: Instance, routes: Iterable[List[str]]) -> dict:
    """Tính lại quãng đường và kiểm tra khả thi bằng số thực, độc lập với bộ giải."""
    cmap = {f"C{c.id}": c for c in inst.customers}
    seen: List[str] = []
    total, errors, n_routes = 0.0, [], 0
    for seq in routes:
        if not seq:
            continue
        n_routes += 1
        t, load, prev = inst.depot.ready, 0.0, inst.depot
        for cid in seq:
            c = cmap[cid]
            d = inst.dist(prev, c)
            total += d
            t = max(t + d, c.ready)
            if t > c.due + 1e-6:
                errors.append(f"{cid}: bắt đầu phục vụ {t:.2f} sau hạn {c.due:g}")
            t += c.service
            load += c.demand
            prev = c
            seen.append(cid)
        d = inst.dist(prev, inst.depot)
        total += d
        if t + d > inst.depot.due + 1e-6:
            errors.append(f"tuyến {n_routes}: về kho {t + d:.2f} sau giờ đóng {inst.depot.due:g}")
        if load > inst.capacity + 1e-6:
            errors.append(f"tuyến {n_routes}: tải {load:g} vượt {inst.capacity:g}")
    missing = sorted(set(cmap) - set(seen), key=lambda x: int(x[1:]))
    dup = len(seen) - len(set(seen))
    if missing:
        errors.append(f"chưa phục vụ {len(missing)} khách")
    if dup:
        errors.append(f"{dup} khách bị ghé hai lần")
    return {"vehicles": n_routes, "distance": round(total, 2), "feasible": not errors, "errors": errors}


def solve_instance(path: Path, time_limit_s: int = 60, n_customers: Optional[int] = None,
                   solver: str = "ils") -> dict:
    from .ils import solve_plan
    from .solver import solve_ortools

    inst = read_instance(path, n_customers)
    ds, mx = to_dataset(inst)
    t0 = time.perf_counter()
    sol = (solve_ortools if solver == "or" else solve_plan)(ds, mx, time_limit_s=time_limit_s)
    elapsed = time.perf_counter() - t0
    res = check(inst, [r.orders for r in sol.routes])
    key = Path(path).stem.lower()
    bks = BKS.get(key) if not n_customers else None
    m = re.match(r"([a-z]+)(\d)", key)
    row = {"bai": key.upper(), "thuat_toan": sol.method, "nhom": (m.group(1) + m.group(2)).upper() if m else "",
           "so_khach": len(inst.customers), "so_xe": res["vehicles"], "quang_duong": res["distance"],
           "kha_thi": "Có" if res["feasible"] else "Không", "thoi_gian_s": round(elapsed, 1),
           "bks_so_xe": bks[0] if bks else "", "bks_quang_duong": bks[1] if bks else "",
           "chenh_xe": res["vehicles"] - bks[0] if bks else "",
           "chenh_qd_%": round(100 * (res["distance"] - bks[1]) / bks[1], 2)
           if bks and res["feasible"] and res["vehicles"] == bks[0] else "",
           "loi": "; ".join(res["errors"][:3])}
    return row


def run(folder: Path, names: Optional[List[str]] = None, time_limit_s: int = 60,
        out_csv: Optional[Path] = None, log=print) -> List[dict]:
    files = sorted(Path(folder).glob("*.txt"))
    if names:
        want = {n.lower() for n in names}
        files = [f for f in files if f.stem.lower() in want]
    rows = []
    for f in files:
        row = solve_instance(f, time_limit_s)
        rows.append(row)
        log(f"{row['bai']:6s} xe {row['so_xe']:>2} (BKS {row['bks_so_xe']:>2})  "
            f"quãng đường {row['quang_duong']:>8.2f} (BKS {row['bks_quang_duong']:>8})  "
            f"khả thi {row['kha_thi']}  {row['thoi_gian_s']} s")
    if out_csv and rows:
        with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return rows
