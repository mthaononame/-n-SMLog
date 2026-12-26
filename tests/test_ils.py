# -*- coding: utf-8 -*-
"""Kiểm thử bộ giải chính ILS (smartlog/ils.py) và việc chuyển sang bộ giải dự phòng."""
import dataclasses
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from smartlog import ils, matrix  # noqa: E402
from smartlog.evaluate import kpis, verify  # noqa: E402
from smartlog.models import load_dataset  # noqa: E402
from smartlog.solution import schedule_route  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
TL = 2


def _open(folder):
    ds = load_dataset(DATA / folder, folder)
    return ds, matrix.saved_road_matrix(ds)


def _replace_order(ds, oid, **kw):
    return dataclasses.replace(ds, orders=[dataclasses.replace(o, **kw) if o.id == oid else o for o in ds.orders])


@unittest.skipUnless(ils.ils_available(), "máy chưa cài pyvrp")
class IlsTest(unittest.TestCase):
    def ok(self, ds, s):
        self.assertEqual([c.message for c in verify(ds, s) if not c.ok], [])

    def test_bo_goc(self):
        ds, mx = _open("du_lieu_goc")
        s = ils.solve_ils(ds, mx, TL)
        k = kpis(ds, s)
        self.ok(ds, s)
        self.assertEqual((k["so_xe"], k["don_da_giao"]), (2, 10))
        self.assertAlmostEqual(k["tong_km"], 82.15, delta=0.05)
        self.assertAlmostEqual(s.objective, k["tong_chi_phi"], delta=50)

    def test_kho_phuc_vu(self):
        """S04: mỗi đơn chỉ được giao từ kho cho phép."""
        ds, mx = _open("scenarios/S04")
        s = ils.solve_ils(ds, mx, TL)
        self.ok(ds, s)
        self.assertFalse(s.unassigned)

    def test_thieu_xe_thi_bo_it_don_nhat(self):
        """S05 thiếu năng lực: giao 22/26 đơn, đơn còn lại phải có lý do."""
        ds, mx = _open("scenarios/S05")
        s = ils.solve_ils(ds, mx, 5)
        self.ok(ds, s)
        self.assertGreaterEqual(kpis(ds, s)["don_da_giao"], 21)
        self.assertTrue(all(why for _, why in s.unassigned))

    def test_don_khong_giao_duoc(self):
        ds, mx = _open("du_lieu_goc")
        nang = _replace_order(ds, "D01", kg=99999.0)
        s = ils.solve_ils(nang, mx, TL)
        self.ok(nang, s)
        self.assertEqual([u for u, _ in s.unassigned], ["D01"])
        ngan = _replace_order(ds, "D02", tw_start=600, tw_end=605)
        self.assertIn("D02", [u for u, _ in ils.solve_ils(ngan, mx, TL).unassigned])

    def test_don_gia_le(self):
        """Đơn giá km không tròn nghìn vẫn cho chi phí đúng."""
        ds, mx = _open("du_lieu_goc")
        ds = dataclasses.replace(ds, vehicles=[dataclasses.replace(v, cost_km=12345.0) for v in ds.vehicles])
        s = ils.solve_ils(ds, mx, TL)
        self.ok(ds, s)
        self.assertAlmostEqual(s.objective, kpis(ds, s)["tong_chi_phi"], delta=50)
        self.assertFalse(s.unassigned)

    def test_du_lieu_sai(self):
        ds, mx = _open("du_lieu_goc")
        self.assertEqual(ils.solve_ils(_replace_order(ds, "D01", kg=float("nan")), mx, 1).status, "INVALID_INPUT")
        self.assertEqual(ils.solve_ils(dataclasses.replace(ds, vehicles=[]), mx, 1).status, "INVALID_INPUT")


class HeSoThoiGianTest(unittest.TestCase):
    def test_nhan_thoi_gian(self):
        ds, mx = _open("du_lieu_goc")
        x2 = mx.scaled(2.0)
        self.assertTrue((x2.time_s == 2 * mx.time_s).all())
        self.assertTrue((x2.dist_m == mx.dist_m).all())
        self.assertEqual(mx.meta.get("he_so_thoi_gian"), None)
        self.assertGreater(x2.minutes("K01", "D01"), mx.minutes("K01", "D01"))
        for bad in (0, -1, float("nan")):
            with self.assertRaises(ValueError):
                mx.scaled(bad)

    @unittest.skipUnless(ils.ils_available(), "máy chưa cài pyvrp")
    def test_ke_hoach_chua_thoi_gian(self):
        """Xếp theo thời gian nhân 2 thì không trễ khi đường chậm gấp đôi; xếp theo thời gian gốc thì có đơn trễ (S01)."""
        ds, mx = _open("scenarios/S01")
        x2, vm = mx.scaled(2.0), ds.vehicle_map

        def late(sol):
            return sum(len(schedule_route(ds, x2, vm[r.vehicle], r.orders).late_orders) for r in sol.routes)
        self.assertEqual(late(ils.solve_ils(ds, x2, 5)), 0)
        self.assertGreater(late(ils.solve_ils(ds, mx, 5)), 0)


class DuPhongTest(unittest.TestCase):
    def test_chuyen_sang_ortools(self):
        ds, mx = _open("du_lieu_goc")
        with mock.patch.object(ils, "ils_available", return_value=False):
            s = ils.solve_plan(ds, mx, TL)
        self.assertEqual(s.method, "OR-Tools")
        self.assertTrue(any("dự phòng" in n for n in s.notes))
        self.assertFalse(s.unassigned)

    @unittest.skipUnless(ils.ils_available(), "máy chưa cài pyvrp")
    def test_ils_loi_thi_van_co_ke_hoach(self):
        ds, mx = _open("du_lieu_goc")
        with mock.patch.object(ils, "solve_ils", side_effect=ValueError("lỗi thử")):
            s = ils.solve_plan(ds, mx, TL)
        self.assertEqual(s.method, "OR-Tools")


if __name__ == "__main__":
    unittest.main()
