# -*- coding: utf-8 -*-
"""Phương án cơ sở: phân xe First-Fit (theo thuật toán ban đầu của TV2) + sắp thứ tự ghé bằng láng giềng gần nhất.

Các bước (báo cáo Mục II.6):
  1. với mỗi đơn (theo thứ tự mã), lấy các kho được phép phục vụ và xếp hạng theo khoảng cách Haversine;
  2. duyệt xe thuộc kho đứng đầu, chọn xe đầu tiên còn đủ tải trọng VÀ thể tích;
  3. không xe nào của kho đó nhận được thì thử kho kế tiếp;
  4. không còn kho nào: ghi đơn vào danh sách chưa phục vụ kèm lý do (không bỏ qua).
Sau khi phân, mỗi xe được sắp thứ tự ghé bằng láng giềng gần nhất trên ma trận và lập lịch theo quy ước của nhóm.
First-Fit KHÔNG xét cửa sổ thời gian khi phân đơn, nên có thể sinh đơn giao trễ - đó là điểm yếu cần so sánh.
"""
from __future__ import annotations

import time
from typing import Dict, List

from .matrix import Matrix, haversine_km
from .models import Dataset
from .solution import FEASIBLE, Solution, diagnose, schedule_route


def nearest_neighbor(mx: Matrix, depot: str, orders: List[str]) -> List[str]:
    left = list(orders)
    seq, cur = [], depot
    while left:
        nxt = min(left, key=lambda o: (mx.km(cur, o), o))
        seq.append(nxt)
        left.remove(nxt)
        cur = nxt
    return seq


def solve_first_fit(ds: Dataset, mx: Matrix) -> Solution:
    t0 = time.perf_counter()
    load: Dict[str, List[float]] = {v.id: [0.0, 0.0] for v in ds.vehicles}
    assigned: Dict[str, List[str]] = {v.id: [] for v in ds.vehicles}
    unassigned = []
    for o in sorted(ds.orders, key=lambda x: x.id):
        allowed = [d for d in o.allowed if d in ds.depots]
        allowed.sort(key=lambda d: haversine_km(ds.depots[d].lat, ds.depots[d].lon, o.lat, o.lon))
        placed = False
        for d in allowed:
            for v in [v for v in ds.vehicles if v.depot == d]:
                kg, m3 = load[v.id]
                if kg + o.kg <= v.cap_kg + 1e-9 and m3 + o.m3 <= v.cap_m3 + 1e-9:
                    load[v.id] = [kg + o.kg, m3 + o.m3]
                    assigned[v.id].append(o.id)
                    placed = True
                    break
            if placed:
                break
        if not placed:
            why = diagnose(ds, mx, o)
            if why.startswith("Không xếp được"):
                why = ("First-Fit: các xe thuộc kho được phép không còn đủ tải trọng hoặc thể tích trống "
                       "(phương pháp không đổi chỗ các đơn đã phân)")
            unassigned.append((o.id, why))
    routes = []
    for v in ds.vehicles:
        if assigned[v.id]:
            seq = nearest_neighbor(mx, v.depot, assigned[v.id])
            routes.append(schedule_route(ds, mx, v, seq))
    notes = ["First-Fit chỉ kiểm tra tải trọng và thể tích khi phân đơn; không xét khung giờ và giờ hết ca."]
    return Solution("First-Fit (cơ sở)", FEASIBLE, routes, unassigned, time.perf_counter() - t0,
                    mx.source, notes)
