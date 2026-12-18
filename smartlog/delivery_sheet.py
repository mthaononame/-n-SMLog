# -*- coding: utf-8 -*-
"""Chứng từ giao hàng in từ trình duyệt (Ctrl+P), theo bố cục quen dùng ở các công ty vận tải:

1. Lệnh vận chuyển kiêm bảng kê giao hàng: mỗi xe một trang A4, tài xế giữ suốt chuyến.
2. Phiếu giao hàng từng đơn: hai phiếu trên một trang A4, khách hàng ký nhận và giữ một bản.

Mọi con số lấy nguyên từ lịch trình đã tính (giờ đến, khung giờ, khối lượng), không tính lại gì.
Các ô tài xế, biển số, số kiện, tình trạng hàng để trống cho người dùng ghi tay.
"""
from __future__ import annotations

import datetime as _dt
import html
from typing import Iterable, Optional

from .directions import gmaps_urls
from .models import Dataset, fmt_hhmm
from .solution import STOP_LABEL, Solution


def _n(x: float, nd: int = 1) -> str:
    s = f"{x:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _e(x) -> str:
    return html.escape(str(x))


_CSS = """
@page { size: A4; margin: 12mm 12mm 12mm 14mm; }
* { box-sizing: border-box; }
body { font-family: 'Times New Roman', Times, serif; color: #000; margin: 0; background: #d9dcdf; font-size: 13px; }
.toolbar { position: sticky; top: 0; z-index: 2; background: #1f2937; color: #fff; padding: 10px 20px; display: flex;
  align-items: center; gap: 18px; font: 14px 'Segoe UI', Arial, sans-serif; }
.toolbar label { display: flex; align-items: center; gap: 6px; cursor: pointer; }
.toolbar button { margin-left: auto; background: #2f6fed; color: #fff; border: 0; border-radius: 6px;
  padding: 8px 18px; font: inherit; font-weight: 600; cursor: pointer; }
.page { background: #fff; width: 210mm; min-height: 297mm; margin: 14px auto; padding: 12mm 12mm 12mm 14mm;
  box-shadow: 0 2px 10px rgba(0,0,0,.18); page-break-after: always; }
.half { height: 133mm; overflow: hidden; }
.half + .half { border-top: 1px dashed #777; padding-top: 6mm; margin-top: 4mm; }
.head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; }
.org { font-size: 12.5px; }
.org div { font-size: 12px; }
.no { text-align: right; font-size: 12.5px; white-space: nowrap; }
h1 { text-align: center; font-size: 19px; margin: 12px 0 2px; letter-spacing: .3px; }
.date { text-align: center; font-style: italic; font-size: 12.5px; margin-bottom: 10px; }
.info { width: 100%; border-collapse: collapse; margin-bottom: 8px; font-size: 12.5px; }
.info td { padding: 2px 4px; vertical-align: top; }
.info td.k { white-space: nowrap; width: 1%; }
.dots { border-bottom: 1px dotted #000; min-width: 120px; display: inline-block; }
table.list { width: 100%; border-collapse: collapse; font-size: 12px; }
table.list th, table.list td { border: 1px solid #000; padding: 4px 5px; vertical-align: top; }
table.list th { text-align: center; font-weight: bold; background: #f2f2f2; }
table.list td.c { text-align: center; }
table.list td.r { text-align: right; white-space: nowrap; }
table.list tr.sum td { font-weight: bold; }
table.list tr.dep td { font-style: italic; }
.small { font-size: 11.5px; }
.sign { display: grid; gap: 10px; margin-top: 12px; text-align: center; font-size: 12.5px; }
.sign b { display: block; }
.sign i { font-size: 11.5px; }
.sign div { height: 30mm; }
.half .sign div { height: 22mm; }
.state { font-size: 12.5px; margin-top: 8px; line-height: 1.7; }
.hide-lvc .lvc, .hide-pgh .pgh { display: none; }
@media print {
  body { background: #fff; }
  .toolbar { display: none; }
  .page { margin: 0; box-shadow: none; width: auto; min-height: auto; padding: 0; }
}
"""


def _header(dep, number: str, day: str, title: str) -> str:
    return (f'<div class="head"><div class="org">Kho xuất hàng: <b>{_e(dep.id)}</b> – {_e(dep.name)}'
            f'<div>Địa chỉ: {_e(dep.address)}</div></div>'
            f'<div class="no">Số: <b>{_e(number)}</b></div></div>'
            f'<h1>{title}</h1><div class="date">Ngày {day}</div>')


def _signs(names) -> str:
    cols = len(names)
    cells = "".join(f'<section><b>{_e(n)}</b><i>(Ký, ghi rõ họ tên)</i><div></div></section>' for n in names)
    return f'<div class="sign" style="grid-template-columns:repeat({cols},1fr)">{cells}</div>'


def build_sheets_html(ds: Dataset, sol: Solution, vehicles: Optional[Iterable[str]] = None,
                      plan_date: Optional[_dt.date] = None) -> str:
    """HTML gồm lệnh vận chuyển (mỗi xe một trang) và phiếu giao hàng từng đơn (hai phiếu một trang)."""
    d = plan_date or _dt.date.today()
    day = d.strftime("%d/%m/%Y")
    code = d.strftime("%d%m%y")
    want = set(vehicles) if vehicles else None
    om, dm = ds.order_map, ds.depots
    vmap = {v.id: v for v in ds.vehicles}
    pages = []
    n_routes = 0
    for r in sol.routes:
        if want and r.vehicle not in want:
            continue
        n_routes += 1
        dep = dm[r.depot]
        veh = vmap.get(r.vehicle)
        trip_no = f"LVC-{code}-{r.vehicle}"

        # ---- 1. Lệnh vận chuyển kiêm bảng kê giao hàng
        rows = [f'<tr class="dep"><td class="c"></td><td colspan="3">Xuất kho {_e(dep.id)}</td>'
                f'<td class="c">{fmt_hhmm(r.depart)}</td><td></td><td></td><td></td><td></td></tr>']
        stops = [st for st in r.stops if st.kind == STOP_LABEL]
        for k, st in enumerate(stops, 1):
            o = om[st.loc]
            arrive = fmt_hhmm(st.arrive)
            if st.wait >= 1:
                arrive += f'<br><span class="small">giao từ {fmt_hhmm(st.start)}</span>'
            rows.append(
                f'<tr><td class="c">{k}</td><td class="c">{_e(o.id)}</td>'
                f'<td><b>{_e(o.name)}</b><br><span class="small">{_e(o.address)}</span></td>'
                f'<td class="c">{_e(o.window_text)}</td><td class="c">{arrive}</td>'
                f'<td class="r">{_n(o.kg)}</td><td class="r">{_n(o.m3, 2)}</td><td></td><td></td></tr>')
        rows.append(f'<tr class="dep"><td class="c"></td><td colspan="3">Về kho {_e(dep.id)}</td>'
                    f'<td class="c">{fmt_hhmm(r.back)}</td><td></td><td></td><td></td><td></td></tr>')
        rows.append(f'<tr class="sum"><td colspan="5" class="c">Tổng cộng {len(stops)} điểm giao</td>'
                    f'<td class="r">{_n(r.load_kg)}</td><td class="r">{_n(r.load_m3, 2)}</td><td></td><td></td></tr>')
        pts = [(dep.lat, dep.lon)] + [(om[s].lat, om[s].lon) for s in r.orders] + [(dep.lat, dep.lon)]
        urls = gmaps_urls(pts)
        links = ", ".join(f'<a href="{_e(u)}">{"đoạn " + str(k) if len(urls) > 1 else "mở bản đồ"}</a>'
                          for k, u in enumerate(urls, 1))
        cap = (f"{_n(veh.cap_kg, 0)} kg / {_n(veh.cap_m3, 0)} m³" if veh else "")
        pages.append(f"""
<div class="page lvc">
  {_header(dep, trip_no, day, "LỆNH VẬN CHUYỂN KIÊM BẢNG KÊ GIAO HÀNG")}
  <table class="info">
    <tr><td class="k">Mã xe:</td><td><b>{_e(r.vehicle)}</b> (tải trọng {cap})</td>
        <td class="k">Biển số:</td><td><span class="dots"></span></td></tr>
    <tr><td class="k">Tài xế:</td><td><span class="dots" style="min-width:220px"></span></td>
        <td class="k">Điện thoại:</td><td><span class="dots"></span></td></tr>
    <tr><td class="k">Kho xuất:</td><td>{_e(dep.id)} – {_e(dep.name)}</td>
        <td class="k">Giờ xuất kho:</td><td><b>{fmt_hhmm(r.depart)}</b></td></tr>
    <tr><td class="k">Hàng trên xe:</td><td>{_n(r.load_kg)} kg; {_n(r.load_m3, 2)} m³</td>
        <td class="k">Dự kiến về kho:</td><td>{fmt_hhmm(r.back)} ({_n(r.km)} km)</td></tr>
  </table>
  <table class="list">
    <thead><tr><th style="width:5%">STT</th><th style="width:8%">Mã đơn</th><th>Người nhận / Địa chỉ</th>
      <th style="width:12%">Giờ nhận hàng</th><th style="width:10%">Giờ đến dự kiến</th>
      <th style="width:9%">Khối lượng (kg)</th><th style="width:8%">Thể tích (m³)</th>
      <th style="width:9%">Giờ giao thực tế</th><th style="width:11%">Người nhận ký</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="small" style="margin:6px 0 0">Giao theo đúng thứ tự trên. Chỉ đường: {links}.</p>
  {_signs(["Người lập lệnh", "Thủ kho", "Tài xế"])}
</div>""")

        # ---- 2. Phiếu giao hàng từng đơn (hai phiếu một trang A4)
        slips = []
        for st in stops:
            o = om[st.loc]
            slips.append(f"""
<div class="half">
  {_header(dep, f"PGH-{code}-{o.id}", day, "PHIẾU GIAO HÀNG")}
  <table class="info">
    <tr><td class="k">Người nhận:</td><td><b>{_e(o.name)}</b></td>
        <td class="k">Điện thoại:</td><td><span class="dots"></span></td></tr>
    <tr><td class="k">Địa chỉ giao:</td><td colspan="3">{_e(o.address)}</td></tr>
    <tr><td class="k">Giờ nhận hàng:</td><td>{_e(o.window_text)}</td>
        <td class="k">Xe / chuyến:</td><td>{_e(r.vehicle)} / {_e(trip_no)}</td></tr>
  </table>
  <table class="list">
    <thead><tr><th style="width:6%">STT</th><th style="width:14%">Mã đơn hàng</th><th>Diễn giải</th>
      <th style="width:10%">Số kiện</th><th style="width:14%">Khối lượng (kg)</th><th style="width:13%">Thể tích (m³)</th>
      </tr></thead>
    <tbody><tr><td class="c">1</td><td class="c">{_e(o.id)}</td><td>Hàng hóa theo đơn {_e(o.id)}</td><td></td>
      <td class="r">{_n(o.kg)}</td><td class="r">{_n(o.m3, 2)}</td></tr></tbody>
  </table>
  <div class="state">Tình trạng hàng khi nhận: &#9744; Nguyên vẹn, đủ số lượng &nbsp;&nbsp; &#9744; Thiếu / hư hỏng
    (ghi rõ): <span class="dots" style="min-width:230px"></span><br>
    Thời gian giao thực tế: ...... giờ ...... phút</div>
  {_signs(["Người giao hàng", "Người nhận hàng"])}
</div>""")
        for k in range(0, len(slips), 2):
            pages.append(f'<div class="page pgh">{"".join(slips[k:k + 2])}</div>')

    if not pages:
        pages.append('<div class="page"><h1>Không có xe nào trong kế hoạch</h1></div>')
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Chứng từ giao hàng ngày {day}</title><style>{_CSS}</style></head><body>
<div class="toolbar"><span>Chứng từ giao hàng ngày {day}: {n_routes} xe</span>
<label><input type="checkbox" checked onchange="document.body.classList.toggle('hide-lvc',!this.checked)">
Lệnh vận chuyển</label>
<label><input type="checkbox" checked onchange="document.body.classList.toggle('hide-pgh',!this.checked)">
Phiếu giao từng đơn</label>
<button onclick="window.print()">In</button></div>
{''.join(pages)}
</body></html>"""
