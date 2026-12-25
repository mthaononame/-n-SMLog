# -*- coding: utf-8 -*-
"""Kiểm thử tự động phần lõi. Chạy: python -m pytest tests/test_core.py"""
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import smartlog  # noqa: E402,F401
from smartlog import datasets, matrix, validation  # noqa: E402
from smartlog.baseline import solve_first_fit  # noqa: E402
from smartlog.evaluate import kpis, verify  # noqa: E402
from smartlog.export import export_all, run_tv5_checker  # noqa: E402
from smartlog.models import DataLoadError, load_dataset  # noqa: E402
from smartlog.solver import solve_ortools  # noqa: E402

DATA = ROOT / "data"
SCEN = {s: DATA / "scenarios" / s for s in ("S01", "S02", "S03", "S04", "S05")}
TL = 3  # giây cho OR-Tools trong kiểm thử


def ds_mx(folder):
    """Bộ dữ liệu và quãng đường thực OSRM đã lưu trong thư mục (không gọi mạng)."""
    ds = load_dataset(folder)
    m = matrix.saved_road_matrix(ds)
    assert m is not None, f"Thiếu travel_matrix.csv đường thực trong {folder}"
    return ds, m


class TestData(unittest.TestCase):
    def test_validation_no_error(self):
        for f in [DATA / "du_lieu_goc", *SCEN.values()]:
            n = validation.counts(validation.validate_folder(f))
            self.assertEqual(n["ERROR"], 0, f)

    def test_s05_warnings(self):
        codes = {i.code for i in validation.validate_folder(SCEN["S05"])}
        self.assertIn("W_FEAS_ORDER_TOO_HEAVY", codes)
        self.assertIn("W_FEAS_FLEET_WEIGHT", codes)

    def test_totals_and_kmin_match_report(self):
        ds = load_dataset(DATA / "du_lieu_goc")
        t = ds.totals()
        self.assertAlmostEqual(t["tong_kg"], 3736.7, places=1)
        self.assertAlmostEqual(t["tong_m3"], 13.01, places=2)
        expect = {"S01": 4, "S02": 6, "S03": 4, "S04": 3, "S05": 7}   # Bảng cận dưới trong báo cáo
        for s, k in expect.items():
            self.assertEqual(load_dataset(SCEN[s]).totals()["kmin"], k, s)

    def test_every_dataset_has_road_matrix(self):
        """Mỗi bộ dữ liệu có sẵn quãng đường thực OSRM, phủ đủ địa điểm; ứng dụng không dùng đường chim bay."""
        for f in [DATA / "du_lieu_goc", *SCEN.values()]:
            ds = load_dataset(f)
            m = matrix.saved_road_matrix(ds)
            self.assertIsNotNone(m, f)
            self.assertEqual(m.source, "osrm", f)
            self.assertFalse(m.is_estimate, f)
        ds = load_dataset(DATA / "du_lieu_goc")
        m = matrix.saved_road_matrix(ds)
        self.assertAlmostEqual(m.km("K01", "D02"), 4.623, places=3)   # ví dụ trong báo cáo

    def test_unusable_saved_matrix_is_ignored(self):
        """Ma trận trong thư mục dữ liệu bị bỏ qua khi tọa độ đã đổi từ lúc lấy, hoặc khi là ước lượng đường chim bay."""
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "goc"
            shutil.copytree(DATA / "du_lieu_goc", folder)
            ds = load_dataset(folder)
            self.assertIsNotNone(matrix.saved_road_matrix(ds))
            self.assertEqual(matrix.moved_note(ds), "")
            ds.order_map["D03"].lat += 0.05       # người dùng sửa địa chỉ giao trong orders.csv rồi Tải lại
            self.assertIsNone(matrix.saved_road_matrix(ds))
            self.assertIn("D03", matrix.moved_note(ds))
            ds = load_dataset(folder)
            matrix.build_estimate(ds).save(folder, ds)
            self.assertIsNone(matrix.saved_road_matrix(ds))

    def test_tc_matrix_remapped_from_base(self):
        """Đơn thử đặt cùng chỗ với D05 dùng đúng quãng đường thực của D05 (các trường hợp TC)."""
        base = load_dataset(DATA / "du_lieu_goc")
        bm = matrix.saved_road_matrix(base)
        m = matrix.remap_by_location(base, base, bm)
        self.assertAlmostEqual(m.km("K01", "D05"), bm.km("K01", "D05"), places=3)

    def test_excel_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = datasets.import_excel(DATA / "mau_excel" / "Data_SmartLogistics.xlsx", tmp)
            ds = load_dataset(tmp)
            self.assertEqual(len(ds.orders), 10)
            self.assertTrue(notes)  # tệp của TV1 chưa có cột chi phí cố định


class TestFirstFit(unittest.TestCase):
    def test_reproduces_tv2_result(self):
        """Thuật toán First-Fit cho đúng kết quả 3 xe của TV2 trên 10 đơn (báo cáo Bảng 5.3)."""
        ds, mx = ds_mx(DATA / "du_lieu_goc")
        s = solve_first_fit(ds, mx)
        got = {r.vehicle: (len(r.orders), round(r.load_kg, 1)) for r in s.routes}
        self.assertEqual(got, {"V01": (7, 2323.4), "V02": (1, 580.6), "V03": (2, 832.7)})
        self.assertEqual(s.routes[1].orders, ["D09"])


class TestOrTools(unittest.TestCase):
    def check_ok(self, ds, s):
        bad = [c for c in verify(ds, s) if not c.ok]
        self.assertEqual(bad, [], [c.message for c in bad])

    def test_base_two_vehicles(self):
        ds, mx = ds_mx(DATA / "du_lieu_goc")
        s = solve_ortools(ds, mx, TL)
        self.check_ok(ds, s)
        k = kpis(ds, s)
        self.assertEqual(k["don_da_giao"], 10)
        self.assertEqual(k["so_xe"], 2)
        self.assertEqual(k["ty_le_dung_han"], 100.0)
        self.assertAlmostEqual(k["tong_km"], 82.15, delta=0.6)   # Bảng 7.8, quãng đường thực OSRM

    def test_all_scenarios_feasible_and_checked(self):
        for name, f in SCEN.items():
            ds, mx = ds_mx(f)
            s = solve_ortools(ds, mx, TL)
            self.check_ok(ds, s)
            self.assertGreaterEqual(len(s.routes), min(ds.totals()["kmin"], len(ds.vehicles)), name)

    def test_s05_d26_unassigned_with_reason(self):
        ds, mx = ds_mx(SCEN["S05"])
        s = solve_ortools(ds, mx, TL)
        why = dict(s.unassigned)
        self.assertIn("D26", why)
        self.assertIn("tải trọng", why["D26"])

    def test_wrong_depot_tc10(self):
        """TC10: đổi kho phục vụ của D01 thành K99 -> D01 không được giao, có lý do."""
        import dataclasses
        ds, mx = ds_mx(DATA / "du_lieu_goc")
        orders = [dataclasses.replace(o, allowed=["K99"]) if o.id == "D01" else o for o in ds.orders]
        ds2 = dataclasses.replace(ds, orders=orders)
        s = solve_ortools(ds2, mx, TL)
        why = dict(s.unassigned)
        self.assertIn("D01", why)
        self.assertIn("K99", why["D01"])
        self.check_ok(ds2, s)

    def test_insufficient_fleet_tc09(self):
        """TC09: 10 đơn x 1.200 kg, 4 xe 2.500 kg -> giao tối đa 8 đơn."""
        import dataclasses
        ds, mx = ds_mx(DATA / "du_lieu_goc")
        ds2 = dataclasses.replace(ds, orders=[dataclasses.replace(o, kg=1200.0) for o in ds.orders])
        s = solve_ortools(ds2, mx, TL)
        self.assertEqual(len(s.assigned), 8)
        self.assertEqual(len(s.unassigned), 2)
        self.check_ok(ds2, s)


class TestExport(unittest.TestCase):
    def test_export_and_tv5_checker(self):
        ds, mx = ds_mx(SCEN["S05"])
        s = solve_ortools(ds, mx, TL)
        with tempfile.TemporaryDirectory() as tmp:
            files = export_all(ds, [solve_first_fit(ds, mx), s], tmp, "<html></html>", None, mx)
            for p in files.values():
                self.assertTrue(Path(p).is_file())
            out = run_tv5_checker(ds, s, tmp)
            self.assertIn("KET LUAN: DAT", out)
            # trang Thong_tin ghi đúng mức chừa thời gian mà kế hoạch đã dùng
            for factor, text in ((1.0, "thông thoáng"), (1.5, "nhân 1,5")):
                files = export_all(ds, [s], tmp, matrix=mx, time_factor=factor)
                info = pd.read_excel(files["Excel"], sheet_name="Thong_tin").set_index("Mục")["Giá trị"]
                self.assertIn(text, info["Thời gian chạy xe"])


class TestBenchmarkAndSheet(unittest.TestCase):
    def test_benchmark_and_delivery_sheet(self):
        """Thực nghiệm hàng loạt: OR-Tools đạt mọi điều kiện, đi không xa hơn First-Fit; phiếu giao đủ mọi xe."""
        from smartlog.benchmark import run_benchmark
        from smartlog.delivery_sheet import build_sheets_html
        df = run_benchmark([("goc", DATA / "du_lieu_goc"), ("S04", SCEN["S04"])], time_limit_s=TL)
        orr = df[~df["phuong_phap"].str.startswith("First-Fit")].set_index("bo_du_lieu")
        ff = df[df["phuong_phap"].str.startswith("First-Fit")].set_index("bo_du_lieu")
        self.assertTrue((orr["kiem_tra"] == "Đạt").all())
        self.assertTrue((orr["tong_km"] <= ff["tong_km"] + 1e-6).all())
        ds, mx = ds_mx(DATA / "du_lieu_goc")
        s = solve_ortools(ds, mx, TL)
        html = build_sheets_html(ds, s)
        # mỗi xe một lệnh vận chuyển; mỗi đơn một phiếu giao hàng có ô ký người nhận
        self.assertEqual(html.count('class="page lvc"'), len(s.routes))
        self.assertEqual(html.count("PHIẾU GIAO HÀNG"), len(s.assigned))
        for o in s.assigned:
            self.assertIn("PGH-", html)
            self.assertIn(o, html)

    def test_recommended_time_limit(self):
        """Giới hạn thời gian tự chọn: 10 giây dưới 25 đơn, 30 giây từ 25 đơn (bộ gốc 10 đơn, S01 25 đơn)."""
        from smartlog.solver import recommended_time_limit
        self.assertEqual(recommended_time_limit(len(load_dataset(DATA / "du_lieu_goc", "goc").orders)), 10)
        self.assertEqual(recommended_time_limit(len(load_dataset(SCEN["S01"], "S01").orders)), 30)
        self.assertEqual(recommended_time_limit(24), 10)
        self.assertEqual(recommended_time_limit(99), 30)
        self.assertEqual(recommended_time_limit(100), 120)

    def test_benchmark_uses_saved_road_matrix(self):
        """Thực nghiệm dùng quãng đường thực đã lưu (không gọi mạng) và báo hệ số đường vòng, tốc độ của ma trận."""
        import shutil
        from smartlog.benchmark import road_stats, run_benchmark
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "goc"
            shutil.copytree(DATA / "du_lieu_goc", folder)
            ds = load_dataset(folder, "goc")
            m = matrix.build_estimate(ds, 1.4, 30.0)
            m.source = "osrm"  # giả lập một ma trận đường thực đã tải về trước
            m.save(folder, ds)
            self.assertAlmostEqual(road_stats(ds, m)["he_so_duong_vong"], 1.4, places=2)
            df = run_benchmark([("goc", folder)], time_limit_s=TL)
            self.assertEqual(len(df), 2)
            self.assertTrue((df["he_so_duong_vong"].round(2) == 1.4).all())
            self.assertTrue((df["toc_do_tb_kmh"].round(0) == 30).all())
            self.assertTrue((df[~df["phuong_phap"].str.startswith("First-Fit")]["kiem_tra"] == "Đạt").all())


class TestExtendedScenarios(unittest.TestCase):
    """Kiểm thử hồi quy cho các lỗi do bộ kiểm thử mở rộng (smartlog.testgen) phát hiện."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_error_data_is_reported_not_crashing(self):
        """18 kiểu dữ liệu lỗi: phát hiện đúng mã lỗi, chỉ rõ dòng, không làm sập chương trình đọc dữ liệu."""
        from smartlog.stress import run_all
        ids = [f"E{k:02d}" for k in range(1, 17)]
        df = run_all(self.root, only=ids)
        bad = df[df["ket_qua"] != "ĐẠT"]
        self.assertTrue(bad.empty, bad[["ma", "chi_tiet"]].to_string())

    def test_excel_vn_and_cp1258_files_are_converted(self):
        """Tệp lưu bằng Excel vùng Việt Nam (dấu ';', dấu phẩy thập phân) hoặc bảng mã Windows-1258 được chuyển về
        đúng dữ liệu gốc, giữ bản gốc trong thư mục _ban_goc."""
        from smartlog.datasets import normalize_folder
        from smartlog.testgen import generate, _base_small
        ref_dir = self.root / "ref"
        _base_small(ref_dir)
        ref = load_dataset(ref_dir)
        generate(self.root, ["E15", "E16"])
        for sid in ("E15", "E16"):
            with self.assertRaises(DataLoadError) as cm:
                load_dataset(self.root / sid)
            self.assertTrue(cm.exception.fixable)
            self.assertTrue(normalize_folder(self.root / sid))
            ds = load_dataset(self.root / sid)
            self.assertEqual([(o.id, o.name, o.kg, o.m3, o.lat, o.lon, o.allowed) for o in ds.orders],
                             [(o.id, o.name, o.kg, o.m3, o.lat, o.lon, o.allowed) for o in ref.orders])
            self.assertTrue(any(p.name.startswith("_ban_goc") for p in (self.root / sid).iterdir()))

    def test_depot_without_vehicles(self):
        """Kho không có xe nào trong ngày: OR-Tools không được coi kho đó là điểm giao (lỗi cũ làm sập bộ giải);
        các đơn chỉ thuộc kho đó được báo chưa giao kèm lý do."""
        from smartlog.stress import run_all
        df = run_all(self.root, only=["B08"])
        self.assertEqual(df.iloc[0]["ket_qua"], "ĐẠT", df.iloc[0]["chi_tiet"])
        self.assertEqual(df.iloc[0]["or_chua_giao"], "D001 D002 D003")


    def test_osrm_large_dataset_split_into_requests(self):
        """Chế độ đường thực với 300 đơn (304 địa điểm, vượt giới hạn 100 tọa độ/yêu cầu của OSRM): ma trận được
        ghép đủ từ nhiều yêu cầu. Máy chủ OSRM được giả lập (không cần Internet): quãng đường = 1,3 x đường chim bay."""
        from unittest import mock
        from smartlog.testgen import generate
        generate(self.root, ["Q06"])
        ds = load_dataset(self.root / "Q06")
        sizes = []

        class Resp:
            status_code = 200

            def __init__(self, data):
                self._d = data

            def json(self):
                return self._d

        class FakeOSRM:
            def get(self, url, params=None, headers=None, timeout=None):
                pts = [tuple(map(float, c.split(","))) for c in url.rsplit("/", 1)[1].split(";")]  # lon,lat
                n = len(pts)
                sizes.append(n)
                src = [int(x) for x in params["sources"].split(";")] if "sources" in params else list(range(n))
                dst = [int(x) for x in params["destinations"].split(";")] if "destinations" in params else list(range(n))
                dist = [[1300.0 * matrix.haversine_km(pts[a][1], pts[a][0], pts[b][1], pts[b][0]) for b in dst] for a in src]
                dur = [[d / (25 / 3.6) for d in r] for r in dist]
                wp = lambda idx: [{"distance": 5.0, "name": "Đường giả lập"} for _ in idx]  # noqa: E731
                return Resp({"code": "Ok", "distances": dist, "durations": dur, "sources": wp(src), "destinations": wp(dst)})

        real = matrix.OSRMProvider
        with mock.patch.object(matrix, "OSRMProvider",
                               lambda **kw: real(session=FakeOSRM(), sleep=lambda s: None, **kw)):
            m = matrix.build_osrm(ds)
        self.assertEqual(m.source, "osrm")
        self.assertGreater(len(sizes), 1)
        self.assertLessEqual(max(sizes), 100)
        ids = [d for d in ds.depots] + [o.id for o in ds.orders]
        a, b = ds.orders[0], ds.orders[-1]
        self.assertAlmostEqual(m.km(a.id, b.id), 1.3 * matrix.haversine_km(a.lat, a.lon, b.lat, b.lon), places=2)
        self.assertEqual(len([x for x in ids if x in m.index]), len(ids))


if __name__ == "__main__":
    unittest.main(verbosity=2)
