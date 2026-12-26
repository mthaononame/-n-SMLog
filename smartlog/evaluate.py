# -*- coding: utf-8 -*-
"""Kiểm tra độc lập kết quả (lớp kiểm thử thứ 3) và tính bộ KPI (báo cáo Mục VII.4)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import List

from .models import Dataset, fmt_hhmm, fmt_num
from .solution import END_LABEL, FEASIBLE, START_LABEL, STOP_LABEL, Solution

EPS = 1e-6


@dataclass
class Check:
    ok: bool
    code: str
    message: str


def verify(ds: Dataset, sol: Solution) -> List[Check]:
    """Kiểm tra độc lập BR01–BR07, BR09 và mã tham chiếu của phương án."""
    out: List[Check] = []
    om, vm = ds.order_map, ds.vehicle_map
    seen = {}
    for r in sol.routes:
        for oid in r.orders:
            seen.setdefault(oid, []).append(r.vehicle)
    un = [u for u, _ in sol.unassigned]
    duplicates = sorted(o for o, count in Counter(un).items() if count > 1)
    if duplicates:
        out.append(Check(False, "BR07_LAP_CHUA_GIAO", "Đơn chưa phục vụ bị lặp: " + ", ".join(duplicates)))
    for vehicle, count in Counter(r.vehicle for r in sol.routes if r.orders).items():
        if count > 1:
            out.append(Check(False, "BR09_LAP_XE", f"{vehicle}: có {count} chuyến trong mô hình một chuyến/ca"))

    dup = [o for o, vs in seen.items() if len(vs) > 1]
    out.append(Check(not dup, "BR07_LAP", "Không có đơn bị giao lặp" if not dup else f"Đơn bị giao lặp: {', '.join(dup)}"))
    both = sorted(set(seen) & set(un))
    out.append(Check(not both, "BR07_HAI_TRANG_THAI", "Không có đơn vừa được giao vừa nằm trong danh sách chưa phục vụ"
                     if not both else f"Đơn vừa giao vừa chưa phục vụ: {', '.join(both)}"))
    missing = sorted(set(om) - set(seen) - set(un))
    out.append(Check(not missing, "BR07_BO_SOT", "Không bỏ sót đơn (mọi đơn được giao hoặc có lý do chưa phục vụ)"
                     if not missing else f"Đơn bị bỏ sót, không có trạng thái: {', '.join(missing)}"))
    extra = sorted((set(seen) | set(un)) - set(om))
    out.append(Check(not extra, "MA_LA", "Không có mã đơn lạ" if not extra else f"Mã đơn không có trong orders.csv: {', '.join(extra)}"))
    noreason = [u for u, why in sol.unassigned if not why or not str(why).strip()]
    out.append(Check(not noreason, "LY_DO", "Mọi đơn chưa phục vụ đều có lý do"
                     if not noreason else f"Đơn chưa phục vụ thiếu lý do: {', '.join(noreason)}"))

    for r in sol.routes:
        v = vm.get(r.vehicle)
        if v is None:
            out.append(Check(False, "XE_LA", f"Xe {r.vehicle} không có trong vehicles.csv"))
            continue
        if len(r.stops) < 2:
            out.append(Check(False, "BR04", f"{v.id}: thiếu điểm đầu hoặc cuối tuyến"))
            continue
        s0, s1 = r.stops[0], r.stops[-1]
        ok = (r.depot == s0.loc == s1.loc == v.depot and s0.kind == START_LABEL and s1.kind == END_LABEL)
        out.append(Check(ok, "BR04", f"{v.id}: xuất phát và quay về kho quản lý {v.depot}" if ok else
                         f"{v.id}: tuyến {s0.loc} -> {s1.loc} không khớp kho quản lý {v.depot}"))
        expected = v.fixed_cost if r.orders else 0.0
        out.append(Check(abs(r.fixed_cost - expected) <= EPS, "BR09",
                         f"{v.id}: chi phí cố định {r.fixed_cost:g} VND, dự kiến {expected:g} VND"))
        if min(r.depart, s0.finish) < v.shift_start - EPS:
            out.append(Check(False, "BR06_SOM", f"{v.id}: rời kho trước giờ bắt đầu ca"))
        ok = max(r.back, s1.finish) <= v.shift_end + EPS
        out.append(Check(ok, "BR06", f"{v.id}: về kho lúc {fmt_hhmm(max(r.back, s1.finish))}, hết ca {fmt_hhmm(v.shift_end)}"))
        if any(o not in om for o in r.orders):
            continue  # MA_LA đã ghi ở trên, không kết luận tải và giờ giao khi thiếu dữ liệu gốc.
        kg = sum(om[o].kg for o in r.orders)
        m3 = sum(om[o].m3 for o in r.orders)
        out.append(Check(kg <= v.cap_kg + EPS, "BR02", f"{v.id}: tải {fmt_num(kg, 1)}/{fmt_num(v.cap_kg, 0)} kg"))
        out.append(Check(m3 <= v.cap_m3 + EPS, "BR03", f"{v.id}: thể tích {fmt_num(m3, 2)}/{fmt_num(v.cap_m3, 0)} m³"))
        wrong = [o for o in r.orders if v.depot not in om[o].allowed]
        out.append(Check(not wrong, "BR01", f"{v.id}: mọi đơn thuộc kho được phép" if not wrong else
                         f"{v.id}: giao sai kho các đơn {', '.join(wrong)}"))
        bad_start = [s.loc for s in r.stops if s.kind == STOP_LABEL and s.start + EPS < om[s.loc].tw_start]
        late = [f"{s.loc} (xong {fmt_hhmm(s.finish)} > {fmt_hhmm(om[s.loc].tw_end)})"
                for s in r.stops if s.kind == STOP_LABEL and s.finish > om[s.loc].tw_end + EPS]
        out.append(Check(not bad_start, "BR05_SOM", f"{v.id}: không bắt đầu dỡ trước giờ mở khung" if not bad_start
                         else f"{v.id}: bắt đầu dỡ trước giờ mở khung: {', '.join(bad_start)}"))
        out.append(Check(not late, "BR05_TRE", f"{v.id}: mọi đơn dỡ xong trước hạn chót" if not late
                         else f"{v.id}: giao trễ {', '.join(late)}"))
        short = [s.loc for s in r.stops if s.kind == STOP_LABEL and
                 (s.start < s.arrive - EPS or s.finish - s.start < om[s.loc].service - EPS)]
        if short:
            out.append(Check(False, "BR05_DO", f"{v.id}: dỡ trước khi đến hoặc thiếu thời gian dỡ: {', '.join(short)}"))
    return out


def plan_rank(ds: Dataset, sol: Solution) -> tuple:
    """Ưu tiên phương án đạt điều kiện trước khi xét số đơn và chi phí."""
    valid = sol.status == FEASIBLE and all(c.ok for c in verify(ds, sol))
    return (not valid, len(sol.unassigned), sum(len(r.late_orders) for r in sol.routes),
            sum(r.cost for r in sol.routes if r.orders))


def kpis(ds: Dataset, sol: Solution) -> dict:
    om = ds.order_map
    n = len(ds.orders)
    served = [o for r in sol.routes for o in r.orders]
    on_time = [s for r in sol.routes for s in r.stops if s.kind == STOP_LABEL and s.finish <= om[s.loc].tw_end + EPS]
    used = [r for r in sol.routes if r.orders]
    cap_kg = sum(r.cap_kg for r in used)
    cap_m3 = sum(r.cap_m3 for r in used)
    load_kg = sum(om[o].kg for o in served)
    load_m3 = sum(om[o].m3 for o in served)
    fixed = sum(r.fixed_cost for r in used)
    var = sum(r.var_cost for r in used)
    return {
        "phuong_phap": sol.method,
        "trang_thai": sol.status,
        "nguon_ma_tran": sol.matrix_source,
        "so_xe": len(used),
        "tong_km": sum(r.km for r in used),
        "chi_phi_co_dinh": fixed,
        "chi_phi_bien_doi": var,
        "tong_chi_phi": fixed + var,
        "so_don": n,
        "don_da_giao": len(served),
        "don_chua_phuc_vu": len(sol.unassigned),
        "ty_le_phuc_vu": (len(served) / n * 100.0) if n else 0.0,
        "ty_le_dung_han": (len(on_time) / len(served) * 100.0) if served else 0.0,
        "ty_le_dung_han_toan_bo": len(on_time) * 100.0 / n if n else 0.0,
        "don_tre": len(served) - len(on_time),
        "su_dung_tai_trong": (load_kg / cap_kg * 100.0) if cap_kg else 0.0,
        "su_dung_the_tich": (load_m3 / cap_m3 * 100.0) if cap_m3 else 0.0,
        "tong_thoi_gian_cho": sum(r.wait for r in used),
        "gio_ve_muon_nhat": max((r.back for r in used), default=0.0),
        "thoi_gian_giai_s": sol.runtime_s,
    }


KPI_LABELS = [
    ("so_xe", "Số xe sử dụng", "{:.0f}"),
    ("tong_km", "Tổng quãng đường (km)", "{:,.2f}"),
    ("chi_phi_co_dinh", "Chi phí cố định (VND)", "{:,.0f}"),
    ("chi_phi_bien_doi", "Chi phí theo km (VND)", "{:,.0f}"),
    ("tong_chi_phi", "Tổng chi phí (VND)", "{:,.0f}"),
    ("don_da_giao", "Đơn đã giao", "{:.0f}"),
    ("don_chua_phuc_vu", "Đơn chưa phục vụ", "{:.0f}"),
    ("ty_le_phuc_vu", "Tỉ lệ phục vụ (%)", "{:,.2f}"),
    ("ty_le_dung_han", "Đúng hạn trên đơn đã phân (%)", "{:,.2f}"),
    ("ty_le_dung_han_toan_bo", "Đúng hạn trên tổng đơn (%)", "{:,.2f}"),
    ("don_tre", "Số đơn giao trễ", "{:.0f}"),
    ("su_dung_tai_trong", "Sử dụng tải trọng bình quân (%)", "{:,.2f}"),
    ("su_dung_the_tich", "Sử dụng thể tích bình quân (%)", "{:,.2f}"),
    ("tong_thoi_gian_cho", "Tổng thời gian chờ (phút)", "{:,.0f}"),
    ("gio_ve_muon_nhat", "Giờ về kho muộn nhất", "time"),
    ("thoi_gian_giai_s", "Thời gian giải (giây)", "{:,.2f}"),
]


def vn(x, fmt="{:,.2f}") -> str:
    """Định dạng số kiểu Việt Nam: 1.234,56."""
    if fmt == "time":
        return fmt_hhmm(x) if x else "-"
    s = fmt.format(x)
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
