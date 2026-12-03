# -*- coding: utf-8 -*-
"""Cấu trúc kết quả chung cho mọi phương pháp, lập lịch tuyến và chẩn đoán lý do đơn chưa phục vụ."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .matrix import Matrix
from .models import Dataset, Order, Vehicle, fmt_hhmm

# Trạng thái tổng (báo cáo Mục IV.5)
FEASIBLE = "FEASIBLE"
NO_SOLUTION = "NO_SOLUTION"
INVALID_INPUT = "INVALID_INPUT"

# Nhãn loại điểm - giữ đúng chuỗi mà công cụ kiểm tra của TV5 đọc
START_LABEL = "Kho xuất phát"
STOP_LABEL = "Điểm giao"
END_LABEL = "Kho kết thúc"


@dataclass
class Stop:
    seq: int
    loc: str
    kind: str                 # START_LABEL | STOP_LABEL | END_LABEL
    arrive: float             # phút từ 00:00
    start: float              # bắt đầu dỡ (kho xuất phát: giờ rời kho)
    finish: float             # dỡ xong (kho kết thúc: giờ về kho)
    wait: float = 0.0
    km_from_prev: float = 0.0
    kg: float = 0.0
    m3: float = 0.0
    window: str = ""
    late_min: float = 0.0     # >0 nếu dỡ xong sau hạn chót


@dataclass
class Route:
    vehicle: str
    depot: str
    stops: List[Stop]
    km: float
    load_kg: float
    load_m3: float
    fixed_cost: float
    var_cost: float
    depart: float
    back: float
    shift_end: float
    cap_kg: float
    cap_m3: float

    @property
    def orders(self) -> List[str]:
        return [s.loc for s in self.stops if s.kind == STOP_LABEL]

    @property
    def cost(self) -> float:
        return self.fixed_cost + self.var_cost

    @property
    def wait(self) -> float:
        return sum(s.wait for s in self.stops)

    @property
    def late_orders(self) -> List[str]:
        return [s.loc for s in self.stops if s.kind == STOP_LABEL and s.late_min > 0.0]


@dataclass
class Solution:
    method: str
    status: str
    routes: List[Route]
    unassigned: List[Tuple[str, str]]          # (ma_don, ly_do)
    runtime_s: float = 0.0
    matrix_source: str = ""
    notes: List[str] = field(default_factory=list)
    objective: Optional[float] = None

    @property
    def assigned(self) -> Dict[str, str]:
        return {o: r.vehicle for r in self.routes for o in r.orders}


# ----------------------------------------------------------------------------- lập lịch
def schedule_route(ds: Dataset, mx: Matrix, veh: Vehicle, seq: List[str], delay_departure: bool = True) -> Route:
    """Tính giờ đến, chờ, bắt đầu dỡ, dỡ xong theo quy ước của nhóm (báo cáo công thức s_i = max(r_i; a_i)).

    Đến sớm thì chờ; thời gian di chuyển lấy từ ma trận (phút, làm tròn lên). Lịch được tính hai lượt:
    lượt 1 cho xe rời kho đúng giờ bắt đầu ca; lượt 2 lùi giờ rời kho muộn nhất có thể mà KHÔNG làm đơn nào
    trễ hơn và không về kho sau giờ hết ca (độ trễ cho phép tiến - forward time slack), để giảm thời gian chờ vô ích.
    """
    first = _schedule(ds, mx, veh, seq, float(veh.shift_start))
    if not (delay_departure and seq):
        return first
    om = ds.order_map
    w_cum, cap = 0.0, float("inf")
    for s in first.stops[1:-1]:
        w_cum += s.wait
        room = max(0.0, (om[s.loc].tw_end - om[s.loc].service) - s.start)
        cap = min(cap, w_cum + room)
    cap = min(cap, w_cum + max(0.0, veh.shift_end - first.back))
    delay = float(int(cap)) if cap != float("inf") else 0.0
    if delay <= 0:
        return first
    return _schedule(ds, mx, veh, seq, float(veh.shift_start) + delay)


def _schedule(ds: Dataset, mx: Matrix, veh: Vehicle, seq: List[str], depart: float) -> Route:
    om = ds.order_map
    t = depart
    prev = veh.depot
    stops = [Stop(0, veh.depot, START_LABEL, t, t, t)]
    km = kg = m3 = 0.0
    for k, oid in enumerate(seq, start=1):
        o = om[oid]
        d = mx.km(prev, oid)
        arrive = t + mx.minutes(prev, oid)
        start = max(arrive, float(o.tw_start))
        finish = start + o.service
        stops.append(Stop(k, oid, STOP_LABEL, arrive, start, finish, start - arrive, d, o.kg, o.m3,
                          o.window_text, max(0.0, finish - o.tw_end)))
        km += d
        kg += o.kg
        m3 += o.m3
        t = finish
        prev = oid
    d = mx.km(prev, veh.depot)
    back = t + mx.minutes(prev, veh.depot)
    km += d
    stops.append(Stop(len(seq) + 1, veh.depot, END_LABEL, back, back, back, 0.0, d))
    used = bool(seq)
    return Route(veh.id, veh.depot, stops, km if used else 0.0, kg, m3,
                 veh.fixed_cost if used else 0.0, (km * veh.cost_km) if used else 0.0,
                 depart, back if used else depart, float(veh.shift_end),
                 veh.cap_kg, veh.cap_m3)


# ----------------------------------------------------------------------------- chẩn đoán đơn chưa phục vụ
def diagnose(ds: Dataset, mx: Matrix, o: Order, used_kg: Optional[Dict[str, float]] = None) -> str:
    """Lý do cụ thể vì sao một đơn không được phục vụ (khắc phục hạn chế TC09 trong báo cáo kiểm thử)."""
    unknown = [d for d in o.allowed if d not in ds.depots]
    valid = [d for d in o.allowed if d in ds.depots]
    if not o.allowed:
        return "Dữ liệu: đơn không khai báo kho phục vụ"
    if not valid:
        return f"Dữ liệu: kho phục vụ {';'.join(unknown)} không tồn tại trong depots.csv"
    cands = [v for v in ds.vehicles if v.depot in valid]
    if not cands:
        return f"Không có xe nào thuộc kho phục vụ {';'.join(valid)}"
    mk = max(v.cap_kg for v in cands)
    mm = max(v.cap_m3 for v in cands)
    if o.kg > mk:
        return f"Thiếu tải trọng: đơn {_n(o.kg)} kg > tải trọng lớn nhất {_n(mk)} kg của xe hợp lệ"
    if o.m3 > mm:
        return f"Thiếu thể tích: đơn {_n(o.m3)} m³ > thể tích lớn nhất {_n(mm)} m³ của xe hợp lệ"
    if o.tw_start + o.service > o.tw_end:
        return f"Khung giờ {o.window_text} ngắn hơn thời gian dỡ {o.service} phút"
    time_ok = False
    for v in cands:
        arrive = v.shift_start + mx.minutes(v.depot, o.id)
        finish = max(arrive, o.tw_start) + o.service
        if finish <= o.tw_end and finish + mx.minutes(o.id, v.depot) <= v.shift_end:
            time_ok = True
            break
    if not time_ok:
        return "Không kịp khung giờ hoặc giờ hết ca ngay cả khi xe đi thẳng từ kho"
    # còn lại: thiếu năng lực khi kết hợp với các đơn khác
    tot_kg = sum(x.kg for x in ds.orders if set(x.allowed) & set(valid))
    tot_m3 = sum(x.m3 for x in ds.orders if set(x.allowed) & set(valid))
    cap_kg = sum(v.cap_kg for v in cands)
    cap_m3 = sum(v.cap_m3 for v in cands)
    parts = []
    if tot_kg > cap_kg:
        parts.append(f"tổng khối lượng {tot_kg:,.1f} kg > tổng tải trọng {cap_kg:,.0f} kg")
    if tot_m3 > cap_m3:
        parts.append(f"tổng thể tích {tot_m3:,.2f} m³ > tổng thể tích {cap_m3:,.0f} m³")
    if parts:
        return ("Thiếu năng lực đội xe: " + "; ".join(parts)).replace(",", "X").replace(".", ",").replace("X", ".")
    return "Không xếp được cùng các đơn khác trong tải trọng, thể tích và khung giờ còn lại"


def _n(x: float) -> str:
    """Số kiểu Việt Nam, bỏ phần thập phân thừa: 2900 -> '2.900', 7.25 -> '7,25'."""
    s = f"{x:,.3f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_reason_num(x: float, nd: int = 1) -> str:
    s = f"{x:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


__all__ = ["Stop", "Route", "Solution", "schedule_route", "diagnose", "fmt_hhmm",
           "FEASIBLE", "NO_SOLUTION", "INVALID_INPUT", "START_LABEL", "STOP_LABEL", "END_LABEL"]
