# -*- coding: utf-8 -*-
"""Chạy lại thực nghiệm so sánh trên MA TRẬN ĐƯỜNG THỰC OSRM cho bộ gốc và S01-S05 (việc còn lại của TV4, TV5).

- Lấy ma trận OSRM (cần Internet lần đầu), lưu vào thư mục con duong_thuc_osrm/ của từng bộ dữ liệu,
  không ghi đè ma trận ước lượng đang dùng trong báo cáo.
- Chạy First-Fit và OR-Tools (30 giây mỗi bộ, giống Mục VI.6.2), kiểm tra lại từng kết quả,
  chạy công cụ kiem_tra_ket_qua.py của TV5 trên kết quả OR-Tools.
- Tính hệ số đường vòng và tốc độ trung bình thực tế để so với giả định 1,35 và 25 km/h.

Chạy:  python tools/chay_duong_thuc.py        (khoảng 7-8 phút, cần Internet)
Kết quả: data/kiem_thu/duong_thuc/ket_qua_duong_thuc.csv
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog.baseline import solve_first_fit  # noqa: E402
from smartlog.benchmark import osrm_matrix_for, road_stats, matrix_for  # noqa: E402
from smartlog.evaluate import kpis, verify  # noqa: E402
from smartlog.export import run_tv5_checker  # noqa: E402
from smartlog.models import load_dataset  # noqa: E402
from smartlog.solver import solve_ortools  # noqa: E402

DATA = ROOT / "data"
SETS = [("Gốc", DATA / "du_lieu_goc")] + [(s, DATA / "scenarios" / s) for s in ("S01", "S02", "S03", "S04", "S05")]
OUT = DATA / "kiem_thu" / "duong_thuc"
TIME_LIMIT = 30
COLS = ["bo_du_lieu", "nguon_ma_tran", "phuong_phap", "so_xe", "tong_km", "tong_chi_phi", "don_da_giao", "so_don",
        "don_tre", "tu_kiem_tra", "cong_cu_tv5", "he_so_duong_vong", "toc_do_tb_kmh", "ve_kho_muon_nhat"]


def run_one(name, ds, mx, source, out_dir: Path):
    rows = []
    rs = road_stats(ds, mx)
    for sol in (solve_first_fit(ds, mx), solve_ortools(ds, mx, TIME_LIMIT)):
        k = kpis(ds, sol)
        bad = [c for c in verify(ds, sol) if not c.ok]
        tv5 = ""
        if sol.method.lower().startswith("or"):
            txt = run_tv5_checker(ds, sol, out_dir / f"{name}_{source}")
            (out_dir / f"{name}_{source}" / "kiem_tra_ket_qua_tv5.txt").write_text(txt, encoding="utf-8")
            tv5 = "ĐẠT" if "KET LUAN: DAT" in txt else "KHÔNG ĐẠT"
        back = max((r.back for r in sol.routes), default=0)
        rows.append([name, source, sol.method, k["so_xe"], round(k["tong_km"], 2), round(k["tong_chi_phi"]),
                     k["don_da_giao"], k["so_don"], k["don_tre"],
                     "Đạt" if not bad else "; ".join(sorted({c.code for c in bad})), tv5,
                     rs["he_so_duong_vong"], rs["toc_do_tb_kmh"], f"{int(back) // 60:02d}:{int(back) % 60:02d}"])
        print(f"  {source:9s} {sol.method:10s} {k['so_xe']} xe, {k['tong_km']:.1f} km, {k['tong_chi_phi']:,.0f} VND, "
              f"giao {k['don_da_giao']}/{k['so_don']}, trễ {k['don_tre']}, kiểm tra: {rows[-1][9]} {tv5}")
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, folder in SETS:
        ds = load_dataset(folder, name)
        print(f"{name}: {len(ds.orders)} đơn")
        rows += run_one(name, ds, matrix_for(ds), "uoc_luong", OUT)
        mx = osrm_matrix_for(ds, log=print)   # cần Internet lần đầu; lưu vào <bộ dữ liệu>/duong_thuc_osrm/
        rows += run_one(name, ds, mx, "osrm", OUT)
    with open(OUT / "ket_qua_duong_thuc.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        w.writerows(rows)
    print(f"\nĐã ghi {OUT / 'ket_qua_duong_thuc.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
