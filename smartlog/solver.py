# -*- coding: utf-8 -*-
"""Bộ giải tối ưu MDVRPTW bằng OR-Tools Routing (báo cáo Mục II.2 - II.6).

Ánh xạ mô hình toán sang OR-Tools:
  - mỗi xe xuất phát và kết thúc tại kho quản lý            -> RoutingIndexManager(starts, ends)
  - chi phí cố định F_k khi xe được dùng                   -> SetFixedCostOfVehicle
  - chi phí theo quãng đường c_k * d_ij                    -> SetArcCostEvaluatorOfVehicle (theo từng xe)
  - tải trọng và thể tích (cả hai phải thỏa)                -> hai chiều AddDimensionWithVehicleCapacity
  - kho phục vụ: chỉ xe thuộc kho cho phép mới được ghé     -> VehicleVar(...).SetValues
  - cửa sổ thời gian [a_i, b_i - sv_i], ca [S_k, E_k]      -> chiều thời gian (cho phép chờ)
  - đơn chưa phục vụ u_i với hệ số phạt P rất lớn          -> AddDisjunction
P được chọn lớn hơn mọi chi phí có thể của một phương án, nên bộ giải chỉ bỏ đơn khi không còn cách phục vụ.
"""
from __future__ import annotations

import logging
import math
import time
from typing import Callable, Optional

from .matrix import Matrix
from .models import Dataset
from .solution import FEASIBLE, INVALID_INPUT, NO_SOLUTION, Solution, diagnose, schedule_route

_log = logging.getLogger(__name__)

FIRST_SOLUTIONS = {
    "Chèn rẻ nhất song song (khuyến nghị)": "PARALLEL_CHEAPEST_INSERTION",
    "Cung rẻ nhất (PATH_CHEAPEST_ARC)": "PATH_CHEAPEST_ARC",
    "Tiết kiệm (SAVINGS)": "SAVINGS",
    "Tự động": "AUTOMATIC",
}
METAHEURISTICS = {
    "Guided Local Search (khuyến nghị)": "GUIDED_LOCAL_SEARCH",
    "Simulated Annealing": "SIMULATED_ANNEALING",
    "Tabu Search": "TABU_SEARCH",
    "Chỉ tìm kiếm cục bộ (nhanh)": "GREEDY_DESCENT",
}

KG_SCALE = 100      # 0,01 kg
M3_SCALE = 1000     # 0,001 m³


def ortools_available() -> bool:
    try:
        import ortools  # noqa: F401
        return True
    except ImportError:
        return False


# Căn cứ thực nghiệm (báo cáo, Mục VI.6.3, VI.7 và Phụ lục C): với bộ nhỏ, kết quả ở 10, 15 và 30 giây trùng nhau; từ 25 đơn,
# 10 giây có thể chưa đủ (S05 giao 21/26 đơn ở 5 giây, 22/26 ở 30 giây); từ 100 đơn, 120 giây giảm thêm 2-5% chi phí
# và 1-2 xe so với 30 giây. Vì vậy mặc định tự chọn theo cỡ dữ liệu.
AUTO_TL_STEPS = ((100, 120), (25, 30), (0, 10))   # (từ số đơn, giây)


def recommended_time_limit(n_orders: int) -> int:
    """Giới hạn thời gian giải đề xuất (giây): 10 giây dưới 25 đơn, 30 giây từ 25 đơn, 120 giây từ 100 đơn."""
    for n_min, sec in AUTO_TL_STEPS:
        if n_orders >= n_min:
            return sec
    return AUTO_TL_STEPS[-1][1]


def solve_ortools(ds: Dataset, mx: Matrix, time_limit_s: int = 10,
                  first_solution: str = "PARALLEL_CHEAPEST_INSERTION",
                  metaheuristic: str = "GUIDED_LOCAL_SEARCH",
                  log: Optional[Callable[[str], None]] = None) -> Solution:
    from ortools.constraint_solver import pywrapcp, routing_enums_pb2

    t0 = time.perf_counter()
    def say(msg: str) -> None:
        _log.info(msg)
        if log:
            log(msg)
    notes = []
    # Số không hữu hạn (nan, inf) không đưa vào mô hình số nguyên được: trả lỗi đầu vào thay vì để chương trình dừng.
    bad_num = [o.id for o in ds.orders if not all(math.isfinite(x) for x in (o.kg, o.m3, o.lat, o.lon))]
    bad_num += [v.id for v in ds.vehicles
                if not all(math.isfinite(x) for x in (v.cap_kg, v.cap_m3, v.cost_km, v.fixed_cost))]
    if bad_num:
        msg = f"Dữ liệu có giá trị không phải số hữu hạn: {', '.join(bad_num)}"
        _log.warning(msg)
        return Solution("OR-Tools", INVALID_INPUT, [], [(o.id, msg) for o in ds.orders], 0.0, mx.source, [msg])
    vehicles = [v for v in ds.vehicles if v.depot in ds.depots and v.shift_start <= v.shift_end]
    bad_veh = [v.id for v in ds.vehicles if v.depot not in ds.depots]
    if bad_veh:
        notes.append(f"Bỏ qua xe có kho quản lý không tồn tại: {', '.join(bad_veh)}")
    bad_shift = [v.id for v in ds.vehicles if v.depot in ds.depots and v.shift_start > v.shift_end]
    if bad_shift:   # trước đây OR-Tools dừng với lỗi "CP Solver fail" khi gặp ca ngược
        notes.append(f"Bỏ qua xe có giờ bắt đầu ca sau giờ kết thúc ca: {', '.join(bad_shift)}")
    if not vehicles or not ds.orders:
        reason = "Không có xe hợp lệ" if not vehicles else ""
        return Solution("OR-Tools", INVALID_INPUT if not vehicles else FEASIBLE, [],
                        [(o.id, reason or diagnose(ds, mx, o)) for o in ds.orders], 0.0, mx.source, notes)

    # Chỉ đưa vào mô hình các kho có xe xuất phát. Kho không có xe nào trong ngày (đóng cửa, xe hỏng hết) mà vẫn nằm
    # trong mô hình sẽ bị OR-Tools coi như một điểm giao bắt buộc phải ghé (lỗi do bộ kiểm thử mở rộng phát hiện, B08).
    depots = [d for d in ds.depots if any(v.depot == d for v in vehicles)]
    nodes = depots + [o.id for o in ds.orders]
    n, nv = len(nodes), len(vehicles)
    try:
        mi = [mx.index[x] for x in nodes]
    except KeyError as exc:
        return Solution("OR-Tools", INVALID_INPUT, [], [(o.id, "Ma trận thiếu địa điểm") for o in ds.orders],
                        0.0, mx.source, [f"Ma trận thiếu địa điểm {exc}"])
    D = [[int(mx.dist_m[a, b]) for b in mi] for a in mi]          # mét
    T = [[int(mx.time_min[a, b]) for b in mi] for a in mi]        # phút (làm tròn lên)
    svc = [0] * len(depots) + [o.service for o in ds.orders]
    kg = [0] * len(depots) + [int(round(o.kg * KG_SCALE)) for o in ds.orders]
    m3 = [0] * len(depots) + [int(round(o.m3 * M3_SCALE)) for o in ds.orders]

    starts = [nodes.index(v.depot) for v in vehicles]
    manager = pywrapcp.RoutingIndexManager(n, nv, starts, starts)
    routing = pywrapcp.RoutingModel(manager)

    # --- chi phí theo quãng đường, theo đơn giá của từng xe (VND)
    cb_cache = {}
    for k, v in enumerate(vehicles):
        c = float(v.cost_km)
        if c not in cb_cache:
            def cost_cb(i, j, c=c):
                a, b = manager.IndexToNode(i), manager.IndexToNode(j)
                return int(round(c * D[a][b] / 1000.0))
            cb_cache[c] = routing.RegisterTransitCallback(cost_cb)
        routing.SetArcCostEvaluatorOfVehicle(cb_cache[c], k)
        routing.SetFixedCostOfVehicle(int(round(v.fixed_cost)), k)

    # --- tải trọng và thể tích
    kg_cb = routing.RegisterUnaryTransitCallback(lambda i: kg[manager.IndexToNode(i)])
    routing.AddDimensionWithVehicleCapacity(kg_cb, 0, [int(round(v.cap_kg * KG_SCALE)) for v in vehicles], True, "kg")
    m3_cb = routing.RegisterUnaryTransitCallback(lambda i: m3[manager.IndexToNode(i)])
    routing.AddDimensionWithVehicleCapacity(m3_cb, 0, [int(round(v.cap_m3 * M3_SCALE)) for v in vehicles], True, "m3")

    # --- thời gian: thời gian dỡ tại điểm đi + thời gian di chuyển; cho phép chờ (slack)
    def time_cb(i, j):
        a, b = manager.IndexToNode(i), manager.IndexToNode(j)
        return svc[a] + T[a][b]
    t_cb = routing.RegisterTransitCallback(time_cb)
    # một ngày (24 giờ); chỉ nới ra khi ca xe dài hơn (bộ chuẩn Solomon có thang thời gian riêng)
    horizon = max(24 * 60, max(v.shift_end for v in vehicles))
    routing.AddDimension(t_cb, horizon, horizon, False, "time")
    tdim = routing.GetDimensionOrDie("time")
    for k, v in enumerate(vehicles):
        tdim.CumulVar(routing.Start(k)).SetRange(v.shift_start, v.shift_end)
        tdim.CumulVar(routing.End(k)).SetRange(v.shift_start, v.shift_end)
        routing.AddVariableMinimizedByFinalizer(tdim.CumulVar(routing.End(k)))

    # --- phạt đơn chưa phục vụ: lớn hơn mọi chi phí có thể của một phương án
    cmax = max(v.cost_km for v in vehicles)
    upper = sum(v.fixed_cost for v in vehicles) + cmax * sum(max(row) for row in D) / 1000.0
    P = int(10 * upper) + 1

    for idx_o, o in enumerate(ds.orders):
        node = len(depots) + idx_o
        index = manager.NodeToIndex(node)
        allowed = [k for k, v in enumerate(vehicles) if v.depot in o.allowed]
        lo, hi = o.tw_start, o.tw_end - o.service
        if not allowed or lo > hi:
            routing.VehicleVar(index).SetValues([-1])
        else:
            routing.VehicleVar(index).SetValues([-1] + allowed)
            tdim.CumulVar(index).SetRange(lo, hi)
        routing.AddDisjunction([index], P)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = getattr(routing_enums_pb2.FirstSolutionStrategy, first_solution)
    params.local_search_metaheuristic = getattr(routing_enums_pb2.LocalSearchMetaheuristic, metaheuristic)
    params.time_limit.FromSeconds(max(1, int(time_limit_s)))
    say(f"OR-Tools: {len(ds.orders)} đơn, {nv} xe, giới hạn {int(time_limit_s)} giây ...")
    sol = routing.SolveWithParameters(params)
    if sol is None:
        _log.warning("OR-Tools không tìm được phương án cho %s", ds.name)
        return Solution("OR-Tools", NO_SOLUTION, [], [(o.id, diagnose(ds, mx, o)) for o in ds.orders],
                        time.perf_counter() - t0, mx.source, notes + ["OR-Tools không tìm được phương án."])

    routes, served = [], set()
    for k, v in enumerate(vehicles):
        index = routing.Start(k)
        seq = []
        index = sol.Value(routing.NextVar(index))
        while not routing.IsEnd(index):
            seq.append(nodes[manager.IndexToNode(index)])
            index = sol.Value(routing.NextVar(index))
        if seq:
            served.update(seq)
            routes.append(schedule_route(ds, mx, v, seq))
    unassigned = [(o.id, diagnose(ds, mx, o)) for o in ds.orders if o.id not in served]
    say(f"OR-Tools: xong sau {time.perf_counter() - t0:.1f} giây; giá trị mục tiêu {sol.ObjectiveValue():,}")
    return Solution("OR-Tools", FEASIBLE, routes, unassigned, time.perf_counter() - t0, mx.source, notes,
                    objective=float(sol.ObjectiveValue()))
