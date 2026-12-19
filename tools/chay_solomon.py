# -*- coding: utf-8 -*-
"""Chạy bộ giải của ứng dụng trên bộ chuẩn quốc tế Solomon và so với kết quả tốt nhất đã công bố (SINTEF).

Ví dụ:
    python tools/chay_solomon.py                      # mọi bài có trong data/benchmark/solomon, 60 giây mỗi bài
    python tools/chay_solomon.py --time 120 c101 r101 # chỉ vài bài, 120 giây mỗi bài
Kết quả ghi vào data/benchmark/solomon/ket_qua_solomon.csv (hoặc tệp chỉ định bằng --out).
Tải thêm bài (đủ 56 bài): https://www.sintef.no/projectweb/top/vrptw/solomon-benchmark/ , đặt tệp .txt vào cùng thư mục.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from smartlog import solomon  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("instances", nargs="*", help="tên bài, ví dụ c101 r201 (bỏ trống = tất cả)")
    ap.add_argument("--time", type=int, default=60, help="giới hạn thời gian mỗi bài (giây), mặc định 60")
    ap.add_argument("--folder", type=Path, default=ROOT / "data" / "benchmark" / "solomon")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    out = a.out or a.folder / "ket_qua_solomon.csv"
    rows = solomon.run(a.folder, a.instances or None, a.time, out)
    if not rows:
        print("Không tìm thấy bài nào.")
        return 1
    ok = sum(r["kha_thi"] == "Có" for r in rows)
    same_veh = sum(r["chenh_xe"] == 0 for r in rows if r["chenh_xe"] != "")
    print(f"\n{ok}/{len(rows)} bài khả thi; {same_veh} bài dùng đúng số xe của kết quả tốt nhất. Đã ghi {out}")
    return 0 if ok == len(rows) else 2


if __name__ == "__main__":
    sys.exit(main())
