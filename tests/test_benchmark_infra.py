# -*- coding: utf-8 -*-
"""Kiểm thử bộ chuẩn Solomon, bản đồ, cấu hình và nhật ký. Chạy: python -m pytest"""
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog import matrix, solomon  # noqa: E402
from smartlog.models import load_dataset  # noqa: E402
from smartlog.solver import solve_ortools  # noqa: E402

SOLOMON = ROOT / "data" / "benchmark" / "solomon"


class TestSolomon(unittest.TestCase):
    def test_read_instance(self):
        inst = solomon.read_instance(SOLOMON / "c101.txt")
        self.assertEqual(inst.name, "C101")
        self.assertEqual((inst.n_vehicles, inst.capacity), (25, 200.0))
        self.assertEqual(len(inst.customers), 100)
        self.assertEqual((inst.depot.x, inst.depot.y, inst.depot.due), (40.0, 50.0, 1236.0))

    def test_checker_detects_violations(self):
        inst = solomon.read_instance(SOLOMON / "c101.txt", n_customers=25)
        res = solomon.check(inst, [[f"C{c.id}" for c in inst.customers]])   # một xe chở hết 25 khách
        self.assertFalse(res["feasible"])
        self.assertTrue(any("vượt" in e for e in res["errors"]))          # quá tải 460 > 200
        self.assertTrue(any("sau hạn" in e for e in res["errors"]))       # trễ khung giờ

    def test_solver_on_c101_25(self):
        """Bản 25 khách của C101: nghiệm tối ưu đã chứng minh dùng 3 xe, 191,3 (khoảng cách làm tròn 1 chữ số)."""
        inst = solomon.read_instance(SOLOMON / "c101.txt", n_customers=25)
        ds, mx = solomon.to_dataset(inst)
        sol = solve_ortools(ds, mx, time_limit_s=5)
        res = solomon.check(inst, [r.orders for r in sol.routes])
        self.assertTrue(res["feasible"], res["errors"])
        self.assertEqual(res["vehicles"], 3)
        self.assertLess(res["distance"], 191.81 * 1.02)

    def test_bks_table_complete(self):
        self.assertEqual(len(solomon.BKS), 56)


class TestMapAndInfra(unittest.TestCase):
    def test_build_map_contains_routes(self):
        from smartlog.mapview import build_map
        ds = load_dataset(ROOT / "data" / "du_lieu_goc")
        mx = matrix.saved_road_matrix(ds)
        sol = solve_ortools(ds, mx, time_limit_s=2)
        html = build_map(ds, sol, road_geometry=False)
        self.assertIn("leaflet", html.lower())
        for r in sol.routes:
            self.assertIn(r.vehicle, html)

    def test_osrm_url_from_environment(self):
        env = dict(os.environ, SMARTLOG_OSRM_URL="http://osrm.noi-bo:5000")
        out = subprocess.run([sys.executable, "-c", "import smartlog.config as c; print(c.OSRM_URL)"],
                             cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, "http://osrm.noi-bo:5000")

    def test_logging_writes_file(self):
        from smartlog.applog import setup_logging
        logger = logging.getLogger("smartlog")
        before = list(logger.handlers)
        with tempfile.TemporaryDirectory() as tmp:
            path = setup_logging(Path(tmp))
            logger.info("kiểm thử nhật ký")
            for h in logger.handlers:
                h.flush()
            self.assertIn("kiểm thử nhật ký", path.read_text(encoding="utf-8"))
            for h in [h for h in logger.handlers if h not in before]:
                logger.removeHandler(h)
                h.close()


if __name__ == "__main__":
    unittest.main()
