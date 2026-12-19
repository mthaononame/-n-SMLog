# -*- coding: utf-8 -*-
"""Kiểm thử theo năm nhóm: bình thường, dữ liệu sai, biên, sự cố, tích hợp.
Các ca có mã BUG-xx khóa lại lỗi đã tìm và sửa (xem docs/BAO_CAO_DEBUG.md). Chạy: python -m pytest"""
import contextlib
import csv
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from smartlog import matrix, validation  # noqa: E402
from smartlog.delivery_sheet import build_sheets_html  # noqa: E402
from smartlog.evaluate import kpis, verify  # noqa: E402
from smartlog.export import export_all, run_tv5_checker  # noqa: E402
from smartlog.mapview import build_map  # noqa: E402
from smartlog.models import DataLoadError, load_dataset, parse_hhmm  # noqa: E402
from smartlog.solution import INVALID_INPUT  # noqa: E402
from smartlog.solver import solve_ortools  # noqa: E402

BASE = ROOT / "data" / "du_lieu_goc"
TL = 2


def _rd(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _wr(p, rows):
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


class Case(unittest.TestCase):
    """Mỗi ca chép bộ dữ liệu gốc vào thư mục tạm rồi sửa đúng chỗ cần thử."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name) / "ds"
        shutil.copytree(BASE, self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def edit(self, fname, i, **cols):
        rows = _rd(self.dir / fname)
        rows[i].update(cols)
        _wr(self.dir / fname, rows)

    def codes(self):
        return {x.code for x in validation.validate_folder(self.dir) if x.level == "ERROR"}

    def solve(self):
        ds = load_dataset(self.dir)
        mx = matrix.saved_road_matrix(ds) or matrix.build_estimate(ds)
        return ds, mx, solve_ortools(ds, mx, TL)


# ----------------------------------------------------------------------------- bình thường
class TestNormal(Case):
    def test_base_plan_is_feasible_and_complete(self):
        ds, _, s = self.solve()
        self.assertEqual([c.code for c in verify(ds, s) if not c.ok], [])
        k = kpis(ds, s)
        self.assertEqual((k["don_da_giao"], k["so_xe"]), (10, 2))

    def test_parse_hhmm(self):
        self.assertEqual(parse_hhmm("07:30"), 450)
        self.assertEqual(parse_hhmm("00:00"), 0)


# ----------------------------------------------------------------------------- dữ liệu sai
class TestInvalid(Case):
    def test_non_number_reports_file_line_column(self):
        self.edit("orders.csv", 0, khoi_luong_kg="abc")
        with self.assertRaisesRegex(DataLoadError, r"orders.csv dòng 2, cột khoi_luong_kg"):
            load_dataset(self.dir)
        self.assertIn("E_NOT_NUMBER", self.codes())

    def test_bug01_nan_inf_rejected_at_load(self):
        for col, val in [("khoi_luong_kg", "nan"), ("the_tich_m3", "inf"), ("thoi_gian_phuc_vu_phut", "inf")]:
            with self.subTest(col=col, val=val):
                self.tearDown()
                self.setUp()
                self.edit("orders.csv", 0, **{col: val})
                with self.assertRaisesRegex(DataLoadError, "không phải số hữu hạn"):
                    load_dataset(self.dir)

    def test_bug02_time_after_2400_rejected(self):
        self.edit("orders.csv", 0, gio_ket_thuc="24:30")
        with self.assertRaisesRegex(DataLoadError, "HH:MM"):
            load_dataset(self.dir)
        self.assertEqual(parse_hhmm("24:00"), 1440)

    def test_validation_blocks_business_errors(self):
        cases = [("orders.csv", {"khoi_luong_kg": "-5"}, "E_NON_POSITIVE"),
                 ("orders.csv", {"gio_bat_dau": "16:00", "gio_ket_thuc": "10:00"}, "E_TIME_ORDER"),
                 ("orders.csv", {"kho_phuc_vu": "K99"}, "E_REF_DEPOT"),
                 ("orders.csv", {"vi_do": "200"}, "E_COORD_RANGE"),
                 ("orders.csv", {"ma_don": ""}, "E_EMPTY"),
                 ("vehicles.csv", {"tai_trong_kg": "0"}, "E_NON_POSITIVE")]
        for fname, cols, code in cases:
            with self.subTest(code=code, cols=cols):
                self.tearDown()
                self.setUp()
                self.edit(fname, 0, **cols)
                self.assertIn(code, self.codes())

    def test_duplicate_order_id_is_error(self):
        rows = _rd(self.dir / "orders.csv")
        rows[1]["ma_don"] = rows[0]["ma_don"]
        _wr(self.dir / "orders.csv", rows)
        self.assertIn("E_DUP_ID", self.codes())

    def test_bug03_reversed_shift_does_not_crash_solver(self):
        self.edit("vehicles.csv", 0, gio_bat_dau_ca="19:00", gio_ket_thuc_ca="06:00")
        self.assertIn("E_TIME_ORDER", self.codes())
        ds, _, s = self.solve()                      # trước đây: Exception "CP Solver fail"
        self.assertTrue(any("Bỏ qua xe" in n for n in s.notes))
        self.assertNotIn(ds.vehicles[0].id, [r.vehicle for r in s.routes])

    def test_bug03_non_finite_in_memory_returns_invalid_input(self):
        ds = load_dataset(self.dir)
        ds.orders[0].kg = float("nan")               # Dataset dựng trong mã, không qua bộ đọc CSV
        s = solve_ortools(ds, matrix.saved_road_matrix(ds), TL)
        self.assertEqual(s.status, INVALID_INPUT)


# ----------------------------------------------------------------------------- biên
class TestEdge(Case):
    def test_single_order(self):
        rows = _rd(self.dir / "orders.csv")[:1]
        _wr(self.dir / "orders.csv", rows)
        ds, _, s = self.solve()
        self.assertEqual((len(s.routes), len(s.unassigned)), (1, 0))

    def test_order_exactly_vehicle_capacity(self):
        self.edit("orders.csv", 0, khoi_luong_kg="2500")
        ds, _, s = self.solve()
        self.assertEqual(len(s.unassigned), 0)
        self.assertEqual([c.code for c in verify(ds, s) if not c.ok], [])

    def test_order_heavier_than_any_vehicle_is_reported_not_crash(self):
        self.edit("orders.csv", 0, khoi_luong_kg="999999")
        ds, _, s = self.solve()
        self.assertEqual([o for o, _ in s.unassigned], [ds.orders[0].id])
        self.assertTrue(s.unassigned[0][1])          # có lý do bằng lời

    def test_window_equal_to_service_time(self):
        self.edit("orders.csv", 0, gio_bat_dau="10:00", gio_ket_thuc="10:28", thoi_gian_phuc_vu_phut="28")
        ds, _, s = self.solve()
        self.assertEqual([c.code for c in verify(ds, s) if not c.ok], [])

    def test_shift_until_midnight_2400(self):
        rows = _rd(self.dir / "vehicles.csv")
        for r in rows:
            r.update(gio_bat_dau_ca="00:00", gio_ket_thuc_ca="24:00")
        _wr(self.dir / "vehicles.csv", rows)
        ds, _, s = self.solve()
        self.assertEqual(len(s.unassigned), 0)

    def test_depot_without_vehicles(self):
        rows = [r for r in _rd(self.dir / "vehicles.csv") if r["ma_kho_quan_ly"] != "K02"]
        _wr(self.dir / "vehicles.csv", rows)
        ds, _, s = self.solve()
        self.assertEqual(len(s.unassigned), 0)
        self.assertTrue(all(r.depot == "K01" for r in s.routes))


# ----------------------------------------------------------------------------- sự cố
class TestFailure(Case):
    def _no_matrix(self):
        for f in ("travel_matrix.csv", "travel_matrix_meta.json"):
            (self.dir / f).unlink(missing_ok=True)
        return load_dataset(self.dir)

    def test_osrm_unreachable_gives_clear_message(self):
        ds = self._no_matrix()
        err = requests.ConnectionError("mất mạng")
        with mock.patch("requests.Session.get", side_effect=err), mock.patch("requests.get", side_effect=err):
            with self.assertRaisesRegex(matrix.NoRoadMatrix, "Kết nối Internet"):
                matrix.road_matrix(ds, timeout=1)

    def test_osrm_error_code(self):
        ds = self._no_matrix()

        class Resp:
            status_code = 200

            def json(self):
                return {"code": "InvalidQuery", "message": "Query string malformed"}

        class Sess:
            def get(self, *a, **k):
                return Resp()

        real = matrix.OSRMProvider
        with mock.patch.object(matrix, "OSRMProvider", lambda **kw: real(session=Sess(), sleep=lambda s: None, **kw)):
            with self.assertRaisesRegex(matrix.NoRoadMatrix, "InvalidQuery"):
                matrix.road_matrix(ds, timeout=1)

    def test_corrupt_matrix_file_is_ignored(self):
        (self.dir / "travel_matrix.csv").write_text("rác,rác\n1,2\n", encoding="utf-8")
        self.assertIsNone(matrix.saved_road_matrix(load_dataset(self.dir)))

    def test_wrong_encoding_and_delimiter_are_fixable(self):
        s = (self.dir / "orders.csv").read_text(encoding="utf-8-sig")
        (self.dir / "orders.csv").write_bytes(s.encode("cp1258", errors="replace"))
        with self.assertRaises(DataLoadError) as cm:
            load_dataset(self.dir)
        self.assertTrue(cm.exception.fixable)
        (self.dir / "orders.csv").write_text(s.replace(",", ";"), encoding="utf-8-sig")
        self.assertIn("E_DELIMITER", self.codes())

    def test_missing_and_empty_files(self):
        (self.dir / "orders.csv").write_text("ma_don,vi_do\n", encoding="utf-8-sig")
        with self.assertRaisesRegex(DataLoadError, "rỗng"):
            load_dataset(self.dir)
        (self.dir / "vehicles.csv").unlink()
        with self.assertRaisesRegex(DataLoadError, "Không tìm thấy tệp vehicles.csv"):
            load_dataset(self.dir)

    def test_matrix_save_failure_does_not_stop_planning(self):
        ds = self._no_matrix()
        fake = matrix.build_estimate(ds)
        fake.source = "osrm"
        with mock.patch.object(matrix, "build_osrm", lambda *a, **k: fake), \
                mock.patch.object(type(fake), "save", side_effect=OSError("Permission denied")):
            self.assertEqual(matrix.road_matrix(ds).source, "osrm")


# ----------------------------------------------------------------------------- an toàn đầu ra
class TestOutputSafety(Case):
    def test_bug04_map_escapes_customer_names(self):
        self.edit("orders.csv", 0, ten_khach_hang='<img src=x onerror=alert(1)>')
        ds, _, s = self.solve()
        for provider in ("osm", "google"):
            html = build_map(ds, s, provider=provider, api_key="k")
            self.assertNotIn("<img src=x onerror", html, provider)
        self.assertNotIn("<img src=x onerror", build_sheets_html(ds, s))

    def test_bug05_export_neutralises_formulas(self):
        import openpyxl
        self.edit("orders.csv", 0, ten_khach_hang='=HYPERLINK("http://x.example","bấm")')
        ds, _, s = self.solve()
        with contextlib.redirect_stdout(io.StringIO()):
            files = export_all(ds, [s], self.dir / "out")
        wb = openpyxl.load_workbook(files["Excel"])
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    self.assertNotEqual(c.data_type, "f", f"{ws.title}!{c.coordinate} là công thức")
        text = (self.dir / "out" / "tuyen_or_tools.csv").read_text(encoding="utf-8-sig")
        self.assertIn("'=HYPERLINK", text)


# ----------------------------------------------------------------------------- tích hợp
class TestIntegration(unittest.TestCase):
    def test_full_pipeline_on_all_scenarios(self):
        """Đọc → kiểm tra → ma trận đã lưu → giải → tự kiểm tra → xuất → công cụ kiểm tra của TV5 → chứng từ, bản đồ."""
        sets = [BASE] + [ROOT / "data" / "scenarios" / f"S0{i}" for i in range(1, 6)]
        for src in sets:
            with self.subTest(dataset=src.name), tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp) / src.name
                shutil.copytree(src, d)
                self.assertEqual(validation.counts(validation.validate_folder(d))["ERROR"], 0)
                ds = load_dataset(d)
                mx = matrix.saved_road_matrix(ds)
                self.assertIsNotNone(mx)
                s = solve_ortools(ds, mx, TL)
                self.assertEqual([c.message for c in verify(ds, s) if not c.ok], [])
                with contextlib.redirect_stdout(io.StringIO()):
                    files = export_all(ds, [s], d / "out")
                    rep = run_tv5_checker(ds, s, d / "tv5")
                self.assertTrue(all(Path(p).is_file() for p in files.values()))
                self.assertNotIn("FAIL", rep.upper())
                self.assertEqual(build_sheets_html(ds, s).count("PHIẾU GIAO HÀNG"), len(s.assigned))
                self.assertIn("leaflet", build_map(ds, s).lower())


if __name__ == "__main__":
    unittest.main()
