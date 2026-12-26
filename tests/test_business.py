"""Kiểm thử quy tắc, điều kiện biên và bằng chứng xuất cho điều phối viên."""
from dataclasses import replace

import pandas as pd
import pytest

from smartlog import app_root, matrix
from smartlog.evaluate import kpis, plan_rank, verify
from smartlog.export import export_all
from smartlog.knowledge import RULES, analyze_unassigned
from smartlog.models import load_dataset
from smartlog.solution import FEASIBLE, Solution, diagnose, schedule_route


@pytest.fixture
def case():
    ds = load_dataset(app_root() / "data" / "du_lieu_goc")
    mx = matrix.saved_road_matrix(ds)
    v = replace(ds.vehicles[0], id="XE-81", cap_kg=400, cap_m3=3, shift_start=400, shift_end=1200)
    o = replace(ds.orders[0], allowed=[v.depot], kg=400, m3=3, tw_start=400, tw_end=1100, service=12)
    return replace(ds, vehicles=[v], orders=[o]), mx, v, o


def plan(ds, mx):
    r = schedule_route(ds, mx, ds.vehicles[0], [ds.orders[0].id], False)
    return Solution("Test", FEASIBLE, [r], [], matrix_source=mx.source)


def errors(ds, sol):
    return {c.code for c in verify(ds, sol) if not c.ok}


def test_same_vehicle(case):
    ds, mx, v, o = case
    ds.vehicles = [replace(v, cap_m3=2), replace(v, id="X", cap_kg=399)]
    assert diagnose(ds, mx, o).startswith("Không có xe đồng thời")


def test_slow_large_vehicle(case):
    ds, mx, v, o = case
    ds.vehicles = [replace(v, shift_start=1100), replace(v, id="X", cap_kg=399)]
    assert diagnose(ds, mx, o).startswith("Không kịp")


def test_flexible_order_not_forced(case):
    ds, mx, v, o = case
    other = next(k for k in ds.depots if k != v.depot)
    ds.vehicles.append(replace(v, id="X", depot=other))
    ds.orders.append(replace(o, id="Y", allowed=[v.depot, other]))
    assert diagnose(ds, mx, o).startswith("Không xếp được")


def test_exact_limits(case):
    ds, mx, v, o = case
    r = plan(ds, mx).routes[0]
    ds.orders = [replace(o, tw_end=r.stops[1].finish)]
    ds.vehicles = [replace(v, shift_end=r.back)]
    assert not errors(ds, plan(ds, mx))


def test_unknown_order(case):
    ds, mx, _, _ = case
    sol = plan(ds, mx)
    sol.routes[0].stops[1].loc = "UNKNOWN"
    assert {"MA_LA", "BR07_BO_SOT"} <= errors(ds, sol)


def test_missing_endpoints(case):
    ds, mx, _, _ = case
    sol = plan(ds, mx)
    sol.routes[0].stops.clear()
    assert "BR04" in errors(ds, sol)


def test_unserved_duplicate(case):
    ds, _, _, o = case
    sol = Solution("Test", FEASIBLE, [], [(o.id, ""), (o.id, "x")])
    assert {"BR07_LAP_CHUA_GIAO", "LY_DO"} <= errors(ds, sol)


def test_shift_and_cost(case):
    ds, mx, _, _ = case
    sol = plan(ds, mx)
    r = sol.routes[0]
    r.depart -= 1
    r.stops[1].finish -= 1
    r.fixed_cost += 1
    assert {"BR06_SOM", "BR05_DO", "BR09"} <= errors(ds, sol)


def test_stale_lateness(case):
    ds, mx, _, o = case
    sol = plan(ds, mx)
    sol.routes[0].stops[1].finish = o.tw_end + 1
    assert "BR05_TRE" in errors(ds, sol)
    assert kpis(ds, sol)["don_tre"] == 1
    assert kpis(ds, sol)["ty_le_dung_han_toan_bo"] == 0
    partial = Solution("Test", FEASIBLE, [], [(o.id, "Không kịp giờ")])
    assert plan_rank(ds, partial) < plan_rank(ds, sol)
    assert kpis(ds, partial)["ty_le_dung_han_toan_bo"] == 0


def test_evidence(case, tmp_path):
    ds, mx, v, o = case
    ds.orders = [replace(o, tw_end=v.shift_start + mx.minutes(v.depot, o.id) + o.service)]
    sol = Solution("Test", FEASIBLE, [], [(o.id, "=1+1")])
    assert next(analyze_unassigned(ds, sol, mx))["xe_kip_chuyen_rieng"] == 1
    files = export_all(ds, [sol], tmp_path, matrix=mx, time_factor=2)
    sheets = pd.read_excel(files["Excel"], sheet_name=None)
    assert set(sheets["Quy_tac"].ma) == set(RULES) == {f"BR{i:02}" for i in range(1, 12)}
    assert "gio_ket_thuc" in set(sheets["Tu_dien"]["Cột"])
    first = sheets["Phan_tich"].iloc[0]
    assert first.xe_kip_chuyen_rieng == 0
    assert first.ly_do == "'=1+1"
    ds.orders.append(replace(o, id="OTHER"))
    mixed = plan(ds, mx)
    mixed.unassigned = [("OTHER", "Thiếu xe")]
    assert kpis(ds, mixed)["ty_le_dung_han"] == 100
    assert kpis(ds, mixed)["ty_le_dung_han_toan_bo"] == 50
