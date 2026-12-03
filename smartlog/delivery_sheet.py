# -*- coding: utf-8 -*-
"""Phiếu giao hàng cho tài xế: mỗi xe một trang A4, in thẳng từ trình duyệt (Ctrl+P).

Nội dung lấy nguyên từ lịch trình đã tính (giờ đến, khung giờ, khối lượng), không tính lại gì.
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


_CSS = """
@page { size: A4; margin: 14mm 12mm; }
* { box-sizing: border-box; }
body { font-family: 'Be Vietnam Pro', 'Segoe UI', Arial, sans-serif; color: #14201D; margin: 0; background: #E7ECEA; }
.toolbar { position: sticky; top: 0; background: #14201D; color: #fff; padding: 10px 20px; display: flex;
  align-items: center; gap: 14px; font-size: 14px; z-index: 2; }
.toolbar button { background: #0C7A62; color: #fff; border: 0; border-radius: 8px; padding: 8px 16px; font: inherit;
  font-weight: 600; cursor: pointer; }
.sheet { background: #fff; width: 210mm; min-height: 297mm; margin: 16px auto; padding: 14mm 12mm;
  box-shadow: 0 6px 24px rgba(20,32,29,.12); page-break-after: always; }
.sheet:last-child { page-break-after: auto; }
h1 { font-size: 20px; margin: 0 0 2px; }
.sub { color: #55635E; font-size: 12.5px; margin-bottom: 14px; }
.grid { display: grid; grid-template-columns: repeat(4, 1fr); border: 1px solid #DAE1DE; border-radius: 10px;
  margin-bottom: 14px; }
.grid div { padding: 8px 12px; border-left: 1px solid #DAE1DE; }
.grid div:first-child { border-left: 0; }
.grid b { display: block; font-size: 16px; }
.grid span { color: #55635E; font-size: 11.5px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; }
th { text-align: left; color: #55635E; font-weight: 600; border-bottom: 1.5px solid #14201D; padding: 6px 5px; }
td { border-bottom: 1px solid #DAE1DE; padding: 7px 5px; vertical-align: top; }
td.num { text-align: right; white-space: nowrap; }
tr.depot td { background: #F1F4F3; font-weight: 600; }
tr.late td { background: #FCE9E6; }
.time { font-weight: 700; font-size: 13px; white-space: nowrap; }
.sign { height: 26px; min-width: 90px; }
.foot { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-top: 26px; font-size: 12px; text-align: center; }
.foot div { padding-top: 54px; border-bottom: 1px dotted #8B9793; }
.note { font-size: 11.5px; color: #55635E; margin-top: 10px; }
.note a { color: #0C7A62; }
@media print { body { background: #fff; } .toolbar { display: none; } .sheet { margin: 0; box-shadow: none; width: auto;
  min-height: auto; padding: 0; } }
"""


def build_sheets_html(ds: Dataset, sol: Solution, vehicles: Optional[Iterable[str]] = None,
                      plan_date: Optional[_dt.date] = None) -> str:
    """HTML gồm một phiếu cho mỗi xe được dùng (hoặc chỉ các xe trong `vehicles`)."""
    day = (plan_date or _dt.date.today()).strftime("%d/%m/%Y")
    want = set(vehicles) if vehicles else None
    om, dm = ds.order_map, ds.depots
    pages = []
    for r in sol.routes:
        if want and r.vehicle not in want:
            continue
        dep = dm[r.depot]
        rows = []
        n = 0
        for st in r.stops:
            if st.kind != STOP_LABEL:
                label = "Rời kho" if st.seq == 0 else "Về kho"
                t = fmt_hhmm(st.start if st.seq == 0 else st.arrive)
                rows.append(f'<tr class="depot"><td></td><td class="time">{t}</td><td colspan="6">{label}: '
                            f'{html.escape(dep.name)}</td><td></td></tr>')
                continue
            n += 1
            o = om[st.loc]
            late = st.late_min > 0
            wait = (f"<br><span style='color:#55635E;font-weight:400'>chờ tới {fmt_hhmm(st.start)}</span>"
                    if st.wait >= 1 else "")
            flag = "<b style='color:#B42318'>Dự kiến trễ</b>" if late else ""
            rows.append(
                f'<tr class="{"late" if late else ""}"><td>{n}</td><td class="time">{fmt_hhmm(st.arrive)}{wait}</td>'
                f'<td>{html.escape(o.window_text)}</td><td><b>{html.escape(o.id)}</b></td>'
                f'<td>{html.escape(o.name)}</td><td>{html.escape(o.address)}</td>'
                f'<td class="num">{_n(o.kg)} kg<br>{_n(o.m3, 2)} m³</td><td class="num">{o.service} phút</td>'
                f'<td class="sign">{flag}</td></tr>')
        pts = [(dep.lat, dep.lon)] + [(om[s].lat, om[s].lon) for s in r.orders] + [(dep.lat, dep.lon)]
        urls = gmaps_urls(pts)
        links = ", ".join(f'<a href="{html.escape(u)}">{"đoạn " + str(k) if len(urls) > 1 else "mở chỉ đường"}</a>'
                          for k, u in enumerate(urls, 1))
        pages.append(f"""
<section class="sheet">
  <h1>Phiếu giao hàng xe {html.escape(r.vehicle)}</h1>
  <div class="sub">Ngày {day}. Kho {html.escape(dep.id)}: {html.escape(dep.name)}, {html.escape(dep.address)}</div>
  <div class="grid">
    <div><b>{fmt_hhmm(r.depart)}</b><span>giờ rời kho</span></div>
    <div><b>{len(r.orders)} điểm</b><span>cần giao</span></div>
    <div><b>{_n(r.load_kg)} kg</b><span>{_n(r.load_m3, 2)} m³ hàng trên xe</span></div>
    <div><b>{fmt_hhmm(r.back)}</b><span>dự kiến về kho, {_n(r.km)} km</span></div>
  </div>
  <table>
    <thead><tr><th>TT</th><th>Giờ đến</th><th>Giờ khách nhận</th><th>Mã đơn</th><th>Khách hàng</th><th>Địa chỉ</th>
    <th style="text-align:right">Hàng</th><th style="text-align:right">Dỡ</th><th>Ký nhận</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="note">Giao theo đúng thứ tự trên. "Giờ đến" là giờ dự kiến; nếu đến sớm hơn giờ khách nhận thì chờ
  tới giờ đó mới giao. Chỉ đường trên Google Maps: {links}.</p>
  <div class="foot"><div>Thủ kho ký giao hàng</div><div>Tài xế ký nhận</div></div>
</section>""")
    if not pages:
        pages.append('<section class="sheet"><h1>Không có xe nào trong kế hoạch</h1></section>')
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Phiếu giao hàng {day}</title><style>{_CSS}</style></head><body>
<div class="toolbar"><span>Phiếu giao hàng ngày {day}: {len(pages)} xe</span>
<button onclick="window.print()">In phiếu</button></div>
{''.join(pages)}
</body></html>"""
