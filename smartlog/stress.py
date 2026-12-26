# -*- coding: utf-8 -*-
"""Chạy bộ kiểm thử mở rộng (data/kiem_thu, sinh bởi smartlog.testgen) và tự đối chiếu với kết quả mong đợi.

Với mỗi kịch bản: kiểm tra dữ liệu, đọc dữ liệu (không được làm sập chương trình), và nếu dữ liệu hợp lệ thì lập kế hoạch
bằng First-Fit và ILS, kiểm tra lại độc lập từng kết quả rồi so với kết quả mong đợi khai báo trong testgen.
"""
from __future__ import annotations

import dataclasses
import time
from pathlib import Path
from typing import Callable, List, Optional

import pandas as pd

from . import matrix as mxmod
from . import validation as valmod
from .baseline import solve_first_fit
from .evaluate import kpis, verify
from .models import DataLoadError, load_dataset
from .ils import ils_available, solve_plan
from .solver import ortools_available, recommended_time_limit
from .testgen import Spec, generate, specs

# lỗi ở mức cả tệp, không có số dòng cụ thể
FILE_LEVEL = {"E_FILE_MISSING", "E_COLUMN_MISSING", "E_NO_DATA", "E_DELIMITER", "E_ENCODING", "E_FILE_EMPTY",
              "E_COLUMN_DUP", "E_FIELD_COUNT"}


def run_one(spec: Spec, folder: Path, log: Optional[Callable[[str], None]] = None) -> dict:
    row = {"ma": spec.id, "nhom": spec.group, "ten": spec.title, "ky_vong": spec.expect_text}
    checks: List[tuple] = []          # (đạt?, mô tả)

    try:
        issues = valmod.validate_folder(folder, spec.id)
        checks.append((True, "chương trình kiểm tra dữ liệu chạy không lỗi"))
    except Exception as e:  # noqa: BLE001
        issues = []
        checks.append((False, f"chương trình kiểm tra dữ liệu bị lỗi {type(e).__name__}: {e}"))
    cnt = valmod.counts(issues)
    errs = sorted({i.code for i in issues if i.level == "ERROR"})
    warns = sorted({i.code for i in issues if i.level == "WARNING"})
    row.update(loi=cnt["ERROR"], canh_bao=cnt["WARNING"], ma_loi=" ".join(errs + warns))

    for c in spec.expect_error_codes:
        checks.append((c in errs, f"phát hiện lỗi {c}"))
    if not spec.expect_error_codes:
        checks.append((cnt["ERROR"] == 0, "không có lỗi chặn lập kế hoạch"))
    for c in spec.expect_warning_codes:
        checks.append((c in warns, f"cảnh báo {c}"))
    located = [i for i in issues if i.level == "ERROR" and i.code not in FILE_LEVEL]
    if located:
        ok = all(i.file and str(i.line).strip() not in ("", "0") for i in located)
        checks.append((ok, "lỗi chỉ rõ tệp và dòng cần sửa"))

    ds = None
    try:
        ds = load_dataset(folder, spec.id)
        load_msg = "đọc được"
    except DataLoadError as e:
        load_msg = f"báo lỗi đọc: {str(e).splitlines()[0]}" + (" (sửa tự động được)" if e.fixable else "")
    except Exception as e:  # noqa: BLE001
        load_msg = f"SẬP: {type(e).__name__}: {e}"
        checks.append((False, "đọc dữ liệu không làm sập chương trình"))
    row["doc_du_lieu"] = load_msg
    if cnt["ERROR"] and ds is None and not load_msg.startswith("SẬP"):
        checks.append((True, "dữ liệu lỗi bị chặn ngay khi đọc"))

    if ds is not None and cnt["ERROR"] == 0:
        if spec.remove_vehicles:
            ds = dataclasses.replace(ds, vehicles=[v for v in ds.vehicles if v.id not in spec.remove_vehicles])
        n = len(ds.orders)
        row.update(so_don=n, so_xe_doi=len(ds.vehicles), so_kho=len(ds.depots), kmin=ds.totals()["kmin"])
        mx = mxmod.build_estimate(ds, 1.35, spec.speed_kmh)
        t0 = time.perf_counter()
        ff = solve_first_fit(ds, mx)
        row["ff_giay"] = round(time.perf_counter() - t0, 2)
        kf = kpis(ds, ff)
        ff_bad = sorted({c.code for c in verify(ds, ff) if not c.ok})
        row.update(ff_xe=kf["so_xe"], ff_km=round(kf["tong_km"], 2), ff_chi_phi=round(kf["tong_chi_phi"]),
                   ff_giao=kf["don_da_giao"], ff_tre=kf["don_tre"], ff_kiem_tra="Đạt" if not ff_bad else " ".join(ff_bad))
        if ils_available() or ortools_available():
            tl = spec.time_limit_s or recommended_time_limit(n)
            if log:
                log(f"{spec.id}: {n} đơn, {len(ds.vehicles)} xe, bộ giải {tl} giây...")
            t0 = time.perf_counter()
            sol = solve_plan(ds, mx, time_limit_s=tl)
            el = time.perf_counter() - t0
            k = kpis(ds, sol)
            bad = [c for c in verify(ds, sol) if not c.ok]
            un = dict(sol.unassigned)
            row.update(bo_giai=sol.method, or_gioi_han_s=tl, or_giay=round(el, 1), or_xe=k["so_xe"], or_km=round(k["tong_km"], 2),
                       or_chi_phi=round(k["tong_chi_phi"]), or_giao=k["don_da_giao"], or_tre=k["don_tre"],
                       or_chua_giao=" ".join(sorted(un)), or_ve_kho_muon_nhat=k.get("gio_ve_muon_nhat", ""),
                       or_kiem_tra="Đạt" if not bad else " ".join(sorted({c.code for c in bad})),
                       or_ty_le_phuc_vu=round(100 * k["don_da_giao"] / n, 1) if n else 0.0,
                       chi_phi_moi_don=round(k["tong_chi_phi"] / k["don_da_giao"]) if k["don_da_giao"] else None)
            checks.append((not bad, "kết quả bộ giải đạt mọi điều kiện khi kiểm tra lại độc lập"))
            checks.append((k["don_tre"] == 0, "bộ giải không giao trễ đơn nào"))
            checks.append((el <= tl * 1.5 + 15, f"thời gian tính trong giới hạn ({el:.0f}/{tl} giây)"))
            if spec.expect_all_served is True:
                checks.append((not un, "giao đủ mọi đơn"))
            elif spec.expect_all_served is False:
                checks.append((bool(un), "có đơn chưa giao (đúng như thiết kế kịch bản)"))
            for oid in spec.expect_unserved:
                checks.append((oid in un, f"{oid} nằm trong danh sách chưa giao"))
                if oid in un and spec.expect_reason_words:
                    why = un[oid].lower()
                    checks.append((any(w in why for w in spec.expect_reason_words),
                                   f"lý do của {oid} nêu đúng nguyên nhân ({un[oid][:60]})"))
            if spec.expect_max_vehicles is not None:
                checks.append((k["so_xe"] <= spec.expect_max_vehicles, f"dùng tối đa {spec.expect_max_vehicles} xe"))
            if spec.expect_min_served_rate is not None and n:
                rate = k["don_da_giao"] / n
                checks.append((rate >= spec.expect_min_served_rate,
                               f"tỉ lệ phục vụ {100 * rate:.1f}% ≥ {100 * spec.expect_min_served_rate:.0f}%"))
    failed = [d for ok, d in checks if not ok]
    row["so_kiem_tra"] = len(checks)
    row["ket_qua"] = "ĐẠT" if not failed else "KHÔNG ĐẠT"
    row["chi_tiet"] = "; ".join(failed) if failed else "; ".join(d for _, d in checks)
    return row


def run_all(root: Path, regenerate: bool = True, only: Optional[List[str]] = None,
            log: Optional[Callable[[str], None]] = None) -> pd.DataFrame:
    root = Path(root)
    sp = generate(root, only) if regenerate else [s for s in specs() if not only or s.id in only]
    rows = []
    for s in sp:
        r = run_one(s, root / s.id, log)
        rows.append(r)
        if log:
            log(f"{s.id} {r['ket_qua']}: {r['chi_tiet'][:160]}")
    return pd.DataFrame(rows)
