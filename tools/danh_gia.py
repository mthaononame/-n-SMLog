"""Đánh giá ngoại tuyến, không tải lại ma trận và không thay đầu vào."""
import argparse
import platform
import sys
import time
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog import matrix, validation  # noqa: E402
from smartlog.baseline import solve_first_fit  # noqa: E402
from smartlog.evaluate import kpis, verify  # noqa: E402
from smartlog.ils import SEED, solve_ils  # noqa: E402
from smartlog.models import load_dataset  # noqa: E402
from smartlog.solomon import solve_instance  # noqa: E402
from smartlog.solver import solve_ortools  # noqa: E402
from smartlog.stress import run_one, specs  # noqa: E402

DATA = ROOT / "data"


def save(rows, path):
    df = pd.DataFrame(rows)
    if "doc_du_lieu" in df:
        df["doc_du_lieu"] = df["doc_du_lieu"].str.replace(str(ROOT), ".", regex=False)
    df.to_csv(path, index=False, encoding="utf-8-sig", float_format="%.6f")


def quality(folder):
    counts = validation.counts(validation.validate_folder(folder))
    frames = [pd.read_csv(folder / f"{f}.csv", dtype=str, keep_default_na=False)
              for f in ("depots", "vehicles", "orders")]
    missing = sum(int(df.apply(lambda col: col.str.strip().eq("")).sum().sum()) for df in frames)
    dup = sum(int(df[key].str.strip().duplicated().sum())
              for df, key in zip(frames, ("ma_kho", "ma_xe", "ma_don")))
    locs = set(frames[0].ma_kho) | set(frames[2].ma_don)
    expected = {(a, b) for a in locs for b in locs if a != b}
    matrix_df = pd.read_csv(folder / "travel_matrix.csv", dtype=str)
    pairs = list(zip(matrix_df.ma_di, matrix_df.ma_den))
    actual = set(pairs)
    return dict(bo=folder.name, **counts, so_don=len(frames[2]), so_o=sum(df.size for df in frames),
                o_trong=missing, trung_khoa=dup, cap_can=len(expected), cap_thieu=len(expected - actual),
                cap_trung=len(pairs) - len(actual), cap_la=sum(a not in locs or b not in locs for a, b in actual))


def compare(out, seconds, repeats):
    folders = [DATA / "du_lieu_goc", *(DATA / "scenarios" / f"S0{i}" for i in range(1, 6))]
    checks = [quality(f) for f in folders]
    save(checks, out / "chat_luong.csv")
    rows = []
    for folder, qc in zip(folders, checks):
        ds = load_dataset(folder)
        mx = matrix.saved_road_matrix(ds)
        if mx is None or any(qc[k] for k in ("ERROR", "trung_khoa", "cap_thieu", "cap_trung", "cap_la")):
            raise ValueError(f"Kiểm tra đầu vào {folder.name}")
        for turn in range(repeats):
            methods = [solve_first_fit, solve_ils, solve_ortools]
            for solve in methods[turn % 3:] + methods[:turn % 3]:
                start = time.perf_counter()
                sol = solve(ds, mx) if solve is solve_first_fit else solve(ds, mx, seconds)
                elapsed = time.perf_counter() - start
                failures = [c.code for c in verify(ds, sol) if not c.ok]
                k = kpis(ds, sol)
                rows.append(dict(bo=folder.name, lan=turn + 1, **k, giay_thuc=elapsed,
                                 gioi_han_s=None if solve is solve_first_fit else seconds,
                                 so_vi_pham=len(failures), ma_loi=" ".join(sorted(set(failures))),
                                 don_bo=" ".join(sorted(o for o, _ in sol.unassigned))))
            save(rows, out / "tuyen.csv")
            print(folder.name, turn + 1, flush=True)
    df = pd.DataFrame(rows)
    summary = df.groupby(["bo", "phuong_phap"]).agg(
        so_lan=("lan", "size"), so_don=("so_don", "first"), giao_min=("don_da_giao", "min"),
        giao_max=("don_da_giao", "max"), tre_max=("don_tre", "max"),
        lan_dat=("so_vi_pham", lambda x: (x == 0).sum()),
        dung_han_tong_pct=("ty_le_dung_han_toan_bo", "median"), km_min=("tong_km", "min"),
        km_trung_vi=("tong_km", "median"), km_max=("tong_km", "max"),
        vnd_trung_vi=("tong_chi_phi", "median"), giay_trung_vi=("giay_thuc", "median"))
    save(summary.reset_index(), out / "tong_hop.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seconds", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--extra", action="store_true", help="Chạy thêm 45 kịch bản và các bài Solomon cục bộ")
    parser.add_argument("--sensitivity", action="store_true", help="Kiểm tra S02 ở 15 và 30 giây")
    args = parser.parse_args()
    if min(args.seconds, args.repeats) < 1:
        parser.error("Số lần và thời gian phải dương")
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    save([dict(python=platform.python_version(), os=platform.system(), pyvrp=version("pyvrp"),
               ortools=version("ortools"), seed_ils=SEED, seconds=args.seconds, repeats=args.repeats)],
         out / "moi_truong.csv")
    compare(out, args.seconds, args.repeats)
    if args.sensitivity:
        ds = load_dataset(DATA / "scenarios" / "S02")
        mx = matrix.saved_road_matrix(ds)
        rows = []
        for seconds in (15, 30):
            sol = solve_ils(ds, mx, seconds)
            rows.append(dict(bo="S02", gioi_han_s=seconds, **kpis(ds, sol),
                             so_vi_pham=sum(not c.ok for c in verify(ds, sol))))
        save(rows, out / "do_nhay_S02.csv")
    if args.extra:
        rows = []
        for spec in specs():
            row = run_one(replace(spec, time_limit_s=args.seconds), DATA / "kiem_thu" / spec.id)
            rows.append(row)
            save(rows, out / "mo_rong.csv")
            print(spec.id, row["ket_qua"], flush=True)
        rows = []
        for path in sorted((DATA / "benchmark" / "solomon").glob("*.txt")):
            for method in ("ils", "or"):
                rows.append(solve_instance(path, args.seconds, solver=method))
                save(rows, out / "solomon.csv")
                print(path.stem, method, flush=True)


if __name__ == "__main__":
    main()
