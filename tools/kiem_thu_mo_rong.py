# -*- coding: utf-8 -*-
"""Sinh lại bộ dữ liệu kiểm thử mở rộng (data/kiem_thu) và chạy toàn bộ, ghi kết quả ra
data/kiem_thu/ket_qua_kiem_thu_mo_rong.csv.

    python tools/kiem_thu_mo_rong.py            # sinh lại dữ liệu và chạy tất cả (khoảng 20 phút)
    python tools/kiem_thu_mo_rong.py E15 B08    # chỉ chạy các kịch bản được nêu
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog.stress import run_all  # noqa: E402

if __name__ == "__main__":
    only = [a for a in sys.argv[1:] if not a.startswith("-")] or None
    out_dir = ROOT / "data" / "kiem_thu"
    df = run_all(out_dir, regenerate=True, only=only, log=lambda s: print(s, flush=True))
    name = "ket_qua_kiem_thu_mo_rong.csv" if not only else "ket_qua_kiem_thu_chon_loc.csv"
    df.to_csv(out_dir / name, index=False, encoding="utf-8-sig")
    ok = (df["ket_qua"] == "ĐẠT").sum()
    print(f"\nĐẠT {ok}/{len(df)} kịch bản. Kết quả: {out_dir / name}")
    sys.exit(0 if ok == len(df) else 1)
