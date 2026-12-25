# -*- coding: utf-8 -*-
"""Mọi mã lỗi và mọi lý do chưa giao đều phải có gợi ý xử lý riêng. Chạy: python -m pytest tests/test_advice.py"""
import re
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog import matrix  # noqa: E402
from smartlog.advice import (  # noqa: E402
    COLUMN_ADVICE, DEFAULT_ISSUE, DEFAULT_REASON, ISSUE_ADVICE, issue_advice, reason_advice)
from smartlog.baseline import solve_first_fit  # noqa: E402
from smartlog.models import load_dataset  # noqa: E402
from smartlog.solution import diagnose  # noqa: E402
from smartlog.solver import solve_ortools  # noqa: E402
from smartlog.validation import readable  # noqa: E402

SOURCES = [ROOT / "smartlog" / "vendor" / "validate_data.py", ROOT / "smartlog" / "validation.py"]
CODES = sorted({c for p in SOURCES for c in re.findall(r"""["']([EWI]_[A-Z0-9_]+)["']""",
                                                       p.read_text(encoding="utf-8"))})


@pytest.fixture(scope="module")
def s05():
    ds = load_dataset(ROOT / "data" / "scenarios" / "S05")
    mx = matrix.saved_road_matrix(ds)
    assert mx is not None
    return ds, mx


def assert_reasons(sol, prefix=""):
    assert sol.unassigned
    for oid, why in sol.unassigned:
        assert why.startswith(prefix), (oid, why)
        assert reason_advice(why) != DEFAULT_REASON, (oid, why)


def test_codes_match_sources():
    assert len(CODES) > 30
    assert set(CODES) == set(ISSUE_ADVICE)      # không thiếu mã, cũng không còn mã đã bỏ


@pytest.mark.parametrize("code", CODES)
def test_issue_advice(code):
    text = issue_advice(code)
    assert text != DEFAULT_ISSUE and len(text) < 90
    if code.startswith("I_"):
        assert text == "Không cần sửa."


def test_column_advice_and_unknown_code():
    for (code, col), text in COLUMN_ADVICE.items():
        assert code in CODES and len(text) < 90
        assert issue_advice(code, col) == text != issue_advice(code)
    assert issue_advice("E_EMPTY", "dia_chi") == ISSUE_ADVICE["E_EMPTY"]
    assert issue_advice("E_MA_LA") == DEFAULT_ISSUE
    assert issue_advice("I_MA_LA") == "Không cần sửa."
    assert reason_advice("Lý do lạ") == DEFAULT_REASON
    # nội dung lỗi trên màn hình: số kiểu Việt Nam, còn giá trị người dùng nhập trong tệp thì giữ nguyên
    assert readable("Đơn D26 nặng 2900.0 kg > tải trọng lớn nhất của xe có thể phục vụ (2500 kg) -> không xe nào chở được") \
        == "Đơn D26 nặng 2.900 kg, vượt tải trọng lớn nhất của xe có thể phục vụ (2.500 kg), không xe nào chở được"
    assert readable("có tổng 90.72 m3 > tổng thể tích 60 m3") == "có tổng 90,72 m³, vượt tổng thể tích 60 m³"
    assert readable("Đơn D003: khoi_luong_kg = -120.0 phải > 0") == "Đơn D003: khoi_luong_kg = -120.0 phải > 0"


def test_first_fit_s05(s05):
    assert_reasons(solve_first_fit(*s05))


def test_diagnose_every_branch(s05):
    """Dựng dữ liệu để gọi đủ các nhánh của diagnose()."""
    ds, mx = s05
    v = replace(ds.vehicles[0], cap_kg=1000.0, cap_m3=10.0, shift_start=480, shift_end=1080)
    o = replace(ds.orders[0], allowed=[v.depot], kg=1.0, m3=0.1, service=10, tw_start=480, tw_end=1080)
    other = next(d for d in ds.depots if d != v.depot)
    big = replace(ds.orders[1], allowed=[v.depot], kg=1000.0)
    cases = [
        (replace(o, allowed=[]), [], "Dữ liệu: đơn không khai báo"),
        (replace(o, allowed=["K99"]), [], "Dữ liệu: kho phục vụ"),
        (replace(o, allowed=[other]), [], "Không có xe nào thuộc kho"),
        (replace(o, kg=1001.0), [], "Thiếu tải trọng"),
        (replace(o, m3=11.0), [], "Thiếu thể tích"),
        (replace(o, tw_end=485), [], "Khung giờ"),
        (replace(o, tw_start=0, tw_end=60), [], "Không kịp khung giờ"),
        (o, [big], "Thiếu năng lực đội xe"),
        (o, [], "Không xếp được"),
    ]
    for order, rest, prefix in cases:
        why = diagnose(replace(ds, vehicles=[v], orders=[order, *rest]), mx, order)
        assert why.startswith(prefix), why
        assert reason_advice(why) != DEFAULT_REASON, why


def test_first_fit_own_reason(s05):
    """Hai xe 10 kg, đơn 4 + 4 + 6 + 6 kg: tổng tải vừa đủ nhưng First-Fit không còn chỗ cho đơn 6 kg cuối."""
    ds, mx = s05
    vs = [replace(ds.vehicles[0], id=i, cap_kg=10.0, cap_m3=10.0, shift_start=0, shift_end=1439)
          for i in ("V01", "V02")]
    os_ = [replace(o, allowed=[vs[0].depot], kg=w, m3=0.1, service=1, tw_start=0, tw_end=1439)
           for o, w in zip(sorted(ds.orders, key=lambda x: x.id), (4.0, 4.0, 6.0, 6.0))]
    assert_reasons(solve_first_fit(replace(ds, vehicles=vs, orders=os_), mx), "First-Fit:")


def test_solver_input_errors(s05):
    """Ba lý do riêng của solve_ortools khi đầu vào không dùng được (trả về ngay, không chạy tối ưu)."""
    ds, mx = s05
    nan = replace(ds, orders=[replace(ds.orders[0], kg=float("nan")), *ds.orders[1:]])
    assert_reasons(solve_ortools(nan, mx), "Dữ liệu có giá trị không phải số")
    assert_reasons(solve_ortools(replace(ds, vehicles=[]), mx), "Không có xe hợp lệ")
    lost = replace(ds, orders=[replace(ds.orders[0], id="D999"), *ds.orders[1:]])
    assert_reasons(solve_ortools(lost, mx), "Ma trận thiếu địa điểm")
