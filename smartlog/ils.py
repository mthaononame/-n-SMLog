# -*- coding: utf-8 -*-
"""Bộ giải chính: tìm kiếm cục bộ lặp (Iterated Local Search, ILS) qua thư viện PyVRP.

ILS giữ một kế hoạch hiện tại. Mỗi vòng: xáo trộn nhẹ vài đơn, sửa lại bằng tìm kiếm cục bộ (chuyển đơn, đổi đơn, tráo
đoạn cuối hai tuyến), rồi quyết định có nhận kế hoạch mới không. Luật nhận là late acceptance (Burke và Bykov, 2017).
Các bài báo đầu về PyVRP mô tả Hybrid Genetic Search; bản 0.14 đang dùng chạy ILS.
Nhóm chọn ILS sau khi so với First-Fit và các cách tìm của OR-Tools trên cùng dữ liệu, cùng thời gian
(docs/SO_SANH_THUAT_TOAN.md). OR-Tools được giữ làm bộ giải dự phòng và để đối chứng.

Ánh xạ mô hình (cùng bài toán MDVRPTW với solver.solve_ortools):
  - các xe giống hệt nhau (kho, tải, ca, chi phí)          -> một VehicleType, num_available = số xe
  - chi phí cố định F_k và c_k * d_ij                      -> fixed_cost, unit_distance_cost (theo mét)
  - tải trọng và thể tích                                  -> hai chiều capacity / delivery
  - kho phục vụ: mỗi kho một profile                       -> cung tới đơn không hợp kho có thời gian vượt mọi ca
  - cửa sổ [a_i, b_i - sv_i], ca [S_k, E_k]                 -> tw_early, tw_late
  - đơn được phép bỏ với mức phạt rất lớn                  -> required=False, prize
"""
from __future__ import annotations

import logging
import math
import time
from typing import Callable, Dict, List, Optional

from .matrix import Matrix
from .models import Dataset, fmt_num
from .solution import FEASIBLE, INVALID_INPUT, Solution, diagnose, schedule_route
from .solver import KG_SCALE, M3_SCALE, NO_SOLUTION, ortools_available, solve_ortools

_log = logging.getLogger(__name__)

NAME = "ILS"
SEED = 1            # cố định để chạy lại cùng số vòng lặp cho cùng kết quả


def ils_available() -> bool:
    try:
        import pyvrp  # noqa: F401
        return True
    except ImportError:
        return False


def solve_ils(ds: Dataset, mx: Matrix, time_limit_s: int = 10,
              log: Optional[Callable[[str], None]] = None) -> Solution:
    import numpy as np
    import pyvrp
    from pyvrp.stop import MaxRuntime

    t0 = time.perf_counter()

    def say(msg: str) -> None:
        _log.info(msg)
        if log:
            log(msg)

    notes: List[str] = []
    bad_num = [o.id for o in ds.orders if not all(math.isfinite(x) for x in (o.kg, o.m3, o.lat, o.lon))]
    bad_num += [v.id for v in ds.vehicles
                if not all(math.isfinite(x) for x in (v.cap_kg, v.cap_m3, v.cost_km, v.fixed_cost))]
    if bad_num:
        msg = f"Dữ liệu có giá trị không phải số hữu hạn: {', '.join(bad_num)}"
        _log.warning(msg)
        return Solution(NAME, INVALID_INPUT, [], [(o.id, msg) for o in ds.orders], 0.0, mx.source, [msg])
    vehicles = [v for v in ds.vehicles if v.depot in ds.depots and v.shift_start <= v.shift_end]
    bad_veh = [v.id for v in ds.vehicles if v.depot not in ds.depots]
    if bad_veh:
        notes.append(f"Bỏ qua xe có kho quản lý không tồn tại: {', '.join(bad_veh)}")
    bad_shift = [v.id for v in ds.vehicles if v.depot in ds.depots and v.shift_start > v.shift_end]
    if bad_shift:
        notes.append(f"Bỏ qua xe có giờ bắt đầu ca sau giờ kết thúc ca: {', '.join(bad_shift)}")
    if not vehicles:
        return Solution(NAME, INVALID_INPUT, [], [(o.id, "Không có xe hợp lệ") for o in ds.orders], 0.0, mx.source, notes)

    depots = [d for d in ds.depots if any(v.depot == d for v in vehicles)]
    # Đơn không kho nào có xe phục vụ, hoặc khung giờ ngắn hơn thời gian dỡ: chắc chắn không giao được.
    orders = [o for o in ds.orders if o.tw_start <= o.tw_end - o.service and any(d in depots for d in o.allowed)]
    if not orders:
        return Solution(NAME, FEASIBLE, [], [(o.id, diagnose(ds, mx, o)) for o in ds.orders], 0.0, mx.source, notes)

    nodes = depots + [o.id for o in orders]
    try:
        ix = np.array([mx.index[x] for x in nodes])
    except KeyError as exc:
        return Solution(NAME, INVALID_INPUT, [], [(o.id, "Ma trận thiếu địa điểm") for o in ds.orders],
                        0.0, mx.source, [f"Ma trận thiếu địa điểm {exc}"])
    dist = np.asarray(mx.dist_m)[np.ix_(ix, ix)].astype(np.int64)
    dur = np.asarray(mx.time_min)[np.ix_(ix, ix)].astype(np.int64)
    np.fill_diagonal(dist, 0)
    np.fill_diagonal(dur, 0)

    # Đơn vị tiền trong mô hình = ước chung của các đơn giá km, để các số nguyên không quá lớn: PyVRP tự chỉnh mức phạt
    # vi phạm trong một khoảng giới hạn, chi phí quá lớn làm nó không tìm được phương án hợp lệ.
    n_dep = len(depots)
    unit = max(1, math.gcd(*[int(round(v.cost_km)) for v in vehicles]))
    fixed = {v.id: int(round(v.fixed_cost * 1000.0 / unit)) for v in vehicles}
    per_m = {v.id: int(round(v.cost_km / unit)) for v in vehicles}
    # Bỏ một đơn luôn đắt hơn nhiều so với cử thêm một xe đi riêng tới điểm xa nhất rồi quay về
    prize = 3 * (max(fixed.values()) + 2 * max(per_m.values()) * int(dist.max())) + 1

    horizon = max(24 * 60, max(v.shift_end for v in vehicles))
    dist_all, dur_all = [], []
    for d in depots:
        banned = np.array([False] * n_dep + [d not in o.allowed for o in orders])
        m = dur
        if banned.any():
            m = dur.copy()
            m[:, banned] = 2 * horizon
            np.fill_diagonal(m, 0)
        dist_all.append(dist)
        dur_all.append(m)

    kinds: Dict[tuple, list] = {}
    for v in vehicles:
        kinds.setdefault((v.depot, v.cap_kg, v.cap_m3, v.shift_start, v.shift_end, v.cost_km, v.fixed_cost), []).append(v)
    types = []
    for (dep, ckg, cm3, s0, s1, _ckm, _fx), vs in kinds.items():
        k = depots.index(dep)
        types.append(pyvrp.VehicleType(num_available=len(vs), capacity=[int(round(ckg * KG_SCALE)), int(round(cm3 * M3_SCALE))],
                                       start_depot=k, end_depot=k, fixed_cost=fixed[vs[0].id], tw_early=int(s0),
                                       tw_late=int(s1), unit_distance_cost=per_m[vs[0].id], profile=k))
    data = pyvrp.ProblemData(
        locations=[pyvrp.Location(0.0, 0.0) for _ in nodes],
        clients=[pyvrp.Client(n_dep + i, delivery=[int(round(o.kg * KG_SCALE)), int(round(o.m3 * M3_SCALE))],
                              service_duration=int(o.service), tw_early=int(o.tw_start), tw_late=int(o.tw_end - o.service),
                              prize=prize, required=False) for i, o in enumerate(orders)],
        depots=[pyvrp.Depot(i) for i in range(n_dep)],
        vehicle_types=types, distance_matrices=dist_all, duration_matrices=dur_all)
    say(f"ILS: {len(ds.orders)} đơn, {len(vehicles)} xe, giới hạn {int(time_limit_s)} giây ...")
    res = pyvrp.solve(data, MaxRuntime(max(1, int(time_limit_s))), seed=SEED, collect_stats=False, display=False)
    took = time.perf_counter() - t0
    if not res.is_feasible():
        _log.warning("ILS không tìm được phương án cho %s", ds.name)
        return Solution(NAME, NO_SOLUTION, [], [(o.id, diagnose(ds, mx, o)) for o in ds.orders], took, mx.source,
                        notes + ["ILS không tìm được phương án."])

    # Xe cùng loại thay thế được cho nhau: giao tuyến dài hơn cho xe có mã đứng trước để kết quả luôn ổn định
    by_kind: Dict[int, list] = {}
    for r in res.best.routes():
        seq = [orders[a.idx].id for a in r if a.is_client()]
        if seq:
            by_kind.setdefault(r.vehicle_type(), []).append((r.distance(), seq))
    routes, served = [], set()
    groups = list(kinds.values())
    for k, items in by_kind.items():
        for veh, (_d, seq) in zip(groups[k], sorted(items, key=lambda x: (-x[0], x[1]))):
            served.update(seq)
            routes.append(schedule_route(ds, mx, veh, seq))
    pos = {v.id: i for i, v in enumerate(ds.vehicles)}
    routes.sort(key=lambda r: pos[r.vehicle])
    unassigned = [(o.id, diagnose(ds, mx, o)) for o in ds.orders if o.id not in served]
    say(f"ILS: xong sau {fmt_num(took, 1)} giây, {fmt_num(res.num_iterations, 0)} vòng lặp")
    return Solution(NAME, FEASIBLE, routes, unassigned, took, mx.source, notes, objective=float(res.cost()) * unit / 1000.0)


def solve_plan(ds: Dataset, mx: Matrix, time_limit_s: int = 10,
               log: Optional[Callable[[str], None]] = None) -> Solution:
    """Lập kế hoạch bằng ILS; chuyển sang OR-Tools khi máy chưa cài PyVRP hoặc ILS không cho phương án."""
    why = "máy chưa cài thư viện pyvrp"
    if ils_available():
        try:
            s = solve_ils(ds, mx, time_limit_s, log)
            if s.status != NO_SOLUTION:
                return s
            why = "ILS không tìm được phương án"
        except Exception as exc:  # noqa: BLE001 - lỗi của thư viện không được làm hỏng việc lập kế hoạch
            _log.exception("ILS lỗi")
            why = f"ILS lỗi ({type(exc).__name__})"
        if not ortools_available():
            raise RuntimeError(f"Không lập được kế hoạch: {why}.")
    msg = f"Dùng bộ giải dự phòng OR-Tools vì {why}."
    if log:
        log(msg)
    s = solve_ortools(ds, mx, time_limit_s=time_limit_s, log=log)
    s.notes.append(msg)
    return s
