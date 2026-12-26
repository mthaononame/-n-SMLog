# -*- coding: utf-8 -*-
"""Trang Kết quả (Tóm tắt / Chi tiết), trang Bản đồ (Google Maps hoặc OpenStreetMap, đường thực, chỉ đường)
và hộp thoại Cài đặt. Được trộn vào MainWindow."""
from __future__ import annotations

import os
import tempfile
import threading
import webbrowser
from pathlib import Path
from typing import Dict, Optional

import pandas as pd
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QScrollArea, QSplitter,
                             QStackedWidget, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QComboBox)

from .. import APP_NAME
from ..advice import reason_advice
from ..directions import RouteGeo, fetch_all, gmaps_urls, key_ok, test_google_key
from ..evaluate import kpis, verify, vn
from ..export import run_tv5_checker, unassigned_df
from ..mapview import build_map, vehicle_colors
from ..models import fmt_hhmm
from ..solution import END_LABEL, START_LABEL, STOP_LABEL, Solution
from .components import (Button, ElideLabel, EmptyState, HoverCard, Meter, RouteStrip, Segmented, StatStrip, pill,
                         repolish)
from .osm_map import OsmMap
from .theme import C, qfont
from .widgets import DataFrameModel, FitColumns, Worker, WorkerSignals, fit_columns, make_table

try:
    if os.environ.get("SMARTLOG_NO_WEB"):
        raise ImportError("QtWebEngine bị tắt")
    from PyQt5.QtWebEngineWidgets import QWebEngineSettings, QWebEngineView
    HAS_WEB = True
except Exception:  # noqa: BLE001
    HAS_WEB = False

PROVIDERS = [("OpenStreetMap", "osm"), ("Google Maps", "google")]
PROVIDER_NAME = {"osm": "OpenStreetMap và OSRM", "google": "Google Maps"}


def _n(x, nd=1):
    return vn(x, "{:,.%df}" % nd)


def color_icon(color: str) -> QIcon:
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(6, 6, 20, 20)
    p.end()
    pm.setDevicePixelRatio(2)
    ic = QIcon()
    for mode in (QIcon.Normal, QIcon.Selected, QIcon.Active):
        ic.addPixmap(pm, mode)
    return ic


def route_stops(route, late_codes=()):
    out = []
    for st in route.stops:
        kind = "stop" if st.kind == STOP_LABEL else "depot"
        out.append((st.loc, kind, st.loc in late_codes))
    return out


def _swatch(color: str, size: int = 12) -> QLabel:
    s = QLabel()
    s.setFixedSize(size, size)
    s.setStyleSheet(f"background:{color};border-radius:{size // 2 - 1}px;")
    return s


class VehicleCard(HoverCard):
    """Thẻ tóm tắt một xe được sử dụng trong phương án. Bấm vào thẻ để xem lịch trình chi tiết."""

    def __init__(self, veh, route, color: str, on_detail, on_map, delay: int = 0, on_print=None):
        super().__init__(color, on_click=lambda: on_detail(veh.id))
        self.setToolTip("Bấm để xem lịch trình chi tiết")
        v = QVBoxLayout(self)
        v.setContentsMargins(*self.content_margins())
        v.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(_swatch(color))
        t = QLabel(veh.id)
        t.setObjectName("h2")
        top.addWidget(t)
        d = QLabel(f"Kho {veh.depot}")
        d.setObjectName("muted")
        top.addWidget(d)
        top.addStretch(1)
        late = route.late_orders
        top.addWidget(pill(f"{len(late)} đơn trễ", "err") if late else pill("Đúng hạn", "ok"))
        v.addLayout(top)

        mt = QHBoxLayout()
        mt.setSpacing(26)
        for val in (f"{fmt_hhmm(route.depart)}–{fmt_hhmm(route.back)}", f"{len(route.orders)} điểm",
                    f"{_n(route.km)} km", f"{_n(route.cost / 1e6, 2)} tr"):
            a = QLabel(val)
            a.setFont(qfont(12.5, 600))
            mt.addWidget(a)
        mt.addStretch(1)
        v.addLayout(mt)
        v.addWidget(RouteStrip(route_stops(route, set(late)), color))
        pk = route.load_kg / veh.cap_kg * 100 if veh.cap_kg else 0
        pm = route.load_m3 / veh.cap_m3 * 100 if veh.cap_m3 else 0
        v.addWidget(Meter(f"Tải trọng  {_n(route.load_kg)} / {_n(veh.cap_kg, 0)} kg", f"{_n(pk, 0)}%", pk, delay))
        v.addWidget(Meter(f"Thể tích  {_n(route.load_m3, 2)} / {_n(veh.cap_m3, 0)} m³", f"{_n(pm, 0)}%", pm, delay + 80))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        b1 = Button("Bản đồ", "ghost", "map", small=True)
        b1.clicked.connect(lambda: on_map(veh.id))
        row.addWidget(b1)
        if on_print:
            b3 = Button("In phiếu", "ghost", "printer", small=True)
            b3.setToolTip(f"In phiếu giao hàng cho tài xế xe {veh.id}")
            b3.clicked.connect(lambda: on_print([veh.id]))
            row.addWidget(b3)
        b2 = Button("Xem lịch trình", "secondary", "chevron_right", small=True)
        b2.clicked.connect(lambda: on_detail(veh.id))
        row.addWidget(b2)
        v.addLayout(row)


class ResultsMapMixin:
    # =========================================================================================== trang Kết quả
    def _tab_results(self):
        self.geos: Dict[tuple, dict] = {}
        self._auto: Dict[int, list] = {}       # id phương án: [phương án, trạng thái tự lấy đường]
        self._auto_sigs: set = set()
        outer = QStackedWidget()
        self.res_outer = outer
        b = Button("Lập kế hoạch", "primary", "play")
        b.clicked.connect(self.run_solve)
        outer.addWidget(EmptyState("result", "Chưa có kế hoạch giao hàng",
                                   "Bấm Lập kế hoạch: phần mềm tự chia đơn cho từng xe, sắp thứ tự giao và tính giờ "
                                   "đến từng điểm. Mất từ 10 giây đến 2 phút tùy số đơn.", b))
        w = QWidget()
        outer.addWidget(w)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.cb_sol = QComboBox()      # giữ để chọn kế hoạch nội bộ, không hiện trên giao diện
        self.cb_sol.hide()
        self.cb_sol.setMinimumWidth(220)
        self.cb_sol.currentIndexChanged.connect(lambda _=None: self.show_solution())
        top.addWidget(self.cb_sol)
        top.addSpacing(8)
        self.seg_view = Segmented(["Tóm tắt", "Chi tiết"])
        self.seg_view.changed.connect(self._set_res_view)
        top.addWidget(self.seg_view)
        top.addStretch(1)
        b = Button("Kiểm tra bằng công cụ TV5", "ghost", "clipboard")
        b.setToolTip("Chạy nguyên bản kiem_tra_ket_qua.py của TV5 trên kết quả đang xem")
        b.clicked.connect(self.run_tv5)
        top.addWidget(b)
        self._adv_widgets.append(b)
        bp = Button("In phiếu giao hàng", "secondary", "printer")
        bp.setToolTip("Mỗi xe một trang A4 cho tài xế (Ctrl+P)")
        bp.clicked.connect(lambda: self.print_sheets())
        top.addWidget(bp)
        be = Button("Xuất Excel", "ghost", "export")
        be.clicked.connect(self.export_results)
        top.addWidget(be)
        lay.addLayout(top)

        self.res_cards = StatStrip([("xe", "Số xe cần dùng"), ("served", "Đơn được giao"), ("ontime", "Đúng giờ / đã phân"),
                                    ("km", "Tổng quãng đường"), ("cost", "Chi phí ước tính"),
                                    ("check", "Kế hoạch hợp lệ")])
        self.res_cards["check"].setToolTip("Kế hoạch được kiểm tra lại độc lập với dữ liệu gốc: không giao trùng, "
                                           "không bỏ sót đơn, đúng kho, không quá tải, đúng giờ nhận, về kho trước "
                                           "khi hết ca.")
        lay.addWidget(self.res_cards)
        self.lbl_sol = QLabel("")
        self.lbl_sol.setWordWrap(True)
        self.lbl_sol.setSizePolicy(self.lbl_sol.sizePolicy().horizontalPolicy(), self.lbl_sol.sizePolicy().Maximum)
        lay.addWidget(self.lbl_sol)

        self.res_stack = QStackedWidget()
        lay.addWidget(self.res_stack, 1)

        # ---- Tóm tắt
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("pageInner")
        self.sum_lay = QVBoxLayout(inner)
        self.sum_lay.setContentsMargins(0, 0, 8, 8)
        self.sum_lay.setSpacing(10)
        # đơn chưa giao được để trên cùng vì là việc cần xử lý trước
        h2 = QLabel("Đơn chưa giao được")
        h2.setObjectName("section")
        self.h_un = h2
        self.sum_lay.addWidget(h2)
        self.lbl_un = QLabel("")
        self.lbl_un.setWordWrap(True)
        self.sum_lay.addWidget(self.lbl_un)
        self.tbl_un = make_table()
        hdr = {"ma_don": "Mã đơn", "ten_khach_hang": "Khách hàng", "khoi_luong_kg": "Khối lượng",
               "the_tich_m3": "Thể tích (m³)", "kho_phuc_vu": "Kho được giao", "ly_do": "Vì sao chưa giao được",
               "goi_y": "Cách xử lý"}
        self.m_un = DataFrameModel(headers=hdr)
        self.tbl_un.setModel(self.m_un)
        self.fit_un = FitColumns(self.tbl_un, {"Vì sao chưa giao được": 6, "Cách xử lý": 5}, max_height=420)
        self.sum_lay.addWidget(self.tbl_un)
        h = QLabel("Phân công theo xe")
        h.setObjectName("section")
        self.sum_lay.addWidget(h)
        self.card_grid = QGridLayout()
        self.card_grid.setHorizontalSpacing(6)
        self.card_grid.setVerticalSpacing(4)
        self.sum_lay.addLayout(self.card_grid)
        self.lbl_unused = QLabel("")
        self.lbl_unused.setObjectName("note")
        self.lbl_unused.setWordWrap(True)
        self.sum_lay.addWidget(self.lbl_unused)
        self.sum_lay.addStretch(1)
        sc.setWidget(inner)
        self.res_stack.addWidget(sc)

        # ---- Chi tiết
        det = QSplitter(Qt.Horizontal)
        left = QFrame()
        left.setObjectName("panel")
        left.setMinimumWidth(172)       # đủ chỗ cho "V01   kho K01" khi cửa sổ hẹp
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 10, 8, 8)
        lab = QLabel("Xe")
        lab.setObjectName("h3")
        lab.setContentsMargins(6, 0, 0, 4)
        ll.addWidget(lab)
        self.veh_list = QListWidget()
        self.veh_list.setObjectName("vlist")
        self.veh_list.setIconSize(QPixmap(16, 16).size())
        self.veh_list.currentRowChanged.connect(lambda _=None: self.show_vehicle_detail())
        ll.addWidget(self.veh_list, 1)
        det.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(4, 0, 0, 0)
        rl.setSpacing(10)
        hr = QHBoxLayout()
        hr.setSpacing(8)
        self.det_swatch = _swatch(C["ink3"], 14)
        hr.addWidget(self.det_swatch)
        self.lbl_vtitle = QLabel("")
        self.lbl_vtitle.setObjectName("h2")
        hr.addWidget(self.lbl_vtitle)
        self.lbl_vsub = ElideLabel()
        self.lbl_vsub.setObjectName("muted")
        hr.addWidget(self.lbl_vsub)
        hr.addStretch(1)
        b1 = Button("Xem trên bản đồ", "ghost", "map", small=True)
        b1.clicked.connect(lambda: self.focus_on_map(self._current_vehicle()))
        b2 = Button("Chỉ đường trên Google Maps", "secondary", "external", small=True)
        b2.setToolTip("Mở chỉ đường của xe này trên Google Maps trong trình duyệt (không cần API key)")
        b2.clicked.connect(lambda: self.open_gmaps(self._current_vehicle()))
        b3 = Button("In phiếu xe này", "ghost", "printer", small=True)
        b3.clicked.connect(lambda: self.print_sheets([self._current_vehicle()]) if self._current_vehicle() else None)
        hr.addWidget(b1)
        hr.addWidget(b3)
        hr.addWidget(b2)
        rl.addLayout(hr)
        self.det_strip = StatStrip([("orders", "Điểm giao"), ("km", "Quãng đường"), ("time", "Rời kho, về kho"),
                                    ("kg", "Tải trọng"), ("m3", "Thể tích"), ("cost", "Chi phí")])
        rl.addWidget(self.det_strip)
        self.det_route_box = QVBoxLayout()
        rl.addLayout(self.det_route_box)
        rl.setStretchFactor(self.det_route_box, 0)
        self.det_tabs = QTabWidget()
        self.det_tabs.setDocumentMode(True)
        self.tbl_stops = make_table()
        self.m_stops = DataFrameModel(row_color=lambda r: C["err_soft"] if r.get("Trạng thái") == "TRỄ" else
                                      (C["sunk"] if r.get("Loại") in (START_LABEL, END_LABEL) else None))
        self.tbl_stops.setModel(self.m_stops)
        self.det_tabs.addTab(self.tbl_stops, "Lịch trình")
        dirw = QWidget()
        dl = QVBoxLayout(dirw)
        dl.setContentsMargins(0, 0, 0, 0)
        dh = QHBoxLayout()
        self.lbl_dir = QLabel("")
        self.lbl_dir.setWordWrap(True)
        self.lbl_dir.setObjectName("muted")
        dh.addWidget(self.lbl_dir, 1)
        bget = Button("Lấy đường đi thực tế", "accent", "route", small=True)
        bget.clicked.connect(self.fetch_routes)
        dh.addWidget(bget, 0, Qt.AlignTop)
        dl.addLayout(dh)
        self.tree_dir = QTreeWidget()
        self.tree_dir.setHeaderLabels(["Chỉ dẫn", "Quãng đường", "Thời gian"])
        self.tree_dir.setColumnWidth(0, 520)
        self.tree_dir.setAlternatingRowColors(False)
        dl.addWidget(self.tree_dir, 1)
        self.det_tabs.addTab(dirw, "Chỉ đường từng bước")
        self.tbl_chk = make_table()
        self.m_chk = DataFrameModel(row_color=lambda r: C["err_soft"] if r.get("Kết quả") == "KHÔNG ĐẠT" else None)
        self.tbl_chk.setModel(self.m_chk)
        self.det_tabs.addTab(self.tbl_chk, "Kiểm tra điều kiện")
        rl.addWidget(self.det_tabs, 1)
        rl.addStretch(0)
        det.addWidget(right)
        det.setSizes([240, 900])
        det.setCollapsible(0, False)
        self.res_stack.addWidget(det)
        return outer

    def _set_res_view(self, i):
        from .components import fade_in
        self.res_stack.setCurrentIndex(i)
        fade_in(self.res_stack.currentWidget(), 150)

    def refresh_results(self):
        cur = self.cb_sol.currentText()
        for cb in (self.cb_sol, getattr(self, "cb_map_sol", None)):
            if cb is None:
                continue
            cb.blockSignals(True)
            cb.clear()
            cb.addItems(list(self.solutions))
            best = self._best_solution()
            if not self.sw_adv.isChecked() and best is not None:
                cb.setCurrentText(best.method)
            elif cur in self.solutions:
                cb.setCurrentText(cur)
            elif self.solutions:
                cb.setCurrentIndex(len(self.solutions) - 1)
            cb.blockSignals(False)
        self.show_solution()
        if hasattr(self, "veh_map_list"):
            self._fill_map_vehicles()

    def _current_solution(self) -> Optional[Solution]:
        return self.solutions.get(self.cb_sol.currentText())

    def _clear_grid(self):
        while self.card_grid.count():
            it = self.card_grid.takeAt(0)
            if it.widget():
                it.widget().hide()          # ẩn ngay, vì deleteLater chỉ xóa ở vòng lặp sự kiện sau
                it.widget().deleteLater()

    def show_solution(self):
        s = self._current_solution()
        self._clear_grid()
        self.veh_list.blockSignals(True)
        self.veh_list.clear()
        self.veh_list.blockSignals(False)
        if s is None or self.ds is None:
            self.res_outer.setCurrentIndex(0)
            for m in (self.m_stops, self.m_chk, self.m_un):
                m.set_df(pd.DataFrame())
            self.tree_dir.clear()
            return
        self.res_outer.setCurrentIndex(1)
        ds = self.ds
        k = kpis(ds, s)
        checks = verify(ds, s)
        bad = [c for c in checks if not c.ok]
        t = ds.totals()
        rc = self.res_cards
        nveh = len(ds.vehicles)
        rc["xe"].set(f"{k['so_xe']} / {nveh}", f"cần {t['kmin']} xe, đội có {nveh}" if t["kmin"] > nveh
                     else f"tối thiểu {t['kmin']} xe")
        rc["served"].set(f"{k['don_da_giao']} / {k['so_don']}",
                         "đủ tất cả đơn" if k["don_chua_phuc_vu"] == 0 else f"{k['don_chua_phuc_vu']} đơn chưa giao được",
                         None if k["don_chua_phuc_vu"] == 0 else "warn")
        rc["ontime"].set(f"{_n(k['ty_le_dung_han'], 0)}%" if k["don_da_giao"] else "—",
                         f"{_n(k['ty_le_dung_han_toan_bo'], 1)}% trên tổng đơn",
                         "warn" if k["don_tre"] or k["don_chua_phuc_vu"] else None)
        rc["km"].set(f"{_n(k['tong_km'])} km",
                     "ước tính đường chim bay" if self.matrix and self.matrix.is_estimate else "theo đường thực (OSRM)")
        rc["cost"].set(f"{_n(k['tong_chi_phi'] / 1e6, 2)} tr",
                       f"{_n(k['chi_phi_co_dinh'] / 1e6, 1)} theo ca, {_n(k['chi_phi_bien_doi'] / 1e6, 2)} theo km")
        rc["check"].set("Có" if not bad else "Không", f"đạt {len(checks) - len(bad)}/{len(checks)} điều kiện",
                        "ok" if not bad else "err")

        # câu kết luận dễ hiểu
        # chỉ hiện thông báo khi kế hoạch có vi phạm; số liệu bình thường đã có trên dải chỉ số
        self.lbl_sol.setText(f"Kế hoạch vi phạm {len(bad)} điều kiện." if bad else "")
        repolish(self.lbl_sol, "err")
        self.lbl_sol.setVisible(bool(bad))

        colors = vehicle_colors(ds)
        routes = {r.vehicle: r for r in s.routes}
        used = [v for v in ds.vehicles if v.id in routes]
        unused = [v for v in ds.vehicles if v.id not in routes]
        for i, v in enumerate(used):
            card = VehicleCard(v, routes[v.id], colors.get(v.id, "#333"), self.open_vehicle_detail,
                               self.focus_on_map, delay=60 * i, on_print=self.print_sheets)
            self.card_grid.addWidget(card, i // 2, i % 2)
        for c in range(2):
            self.card_grid.setColumnStretch(c, 1)
        slow = getattr(self, "_plan_factor", 1.0)
        self.lbl_unused.setText(f"Thời gian chạy xe đã tính chậm {_n(slow)} lần so với OSRM.")
        self.lbl_unused.setVisible(slow != 1.0)

        raw = unassigned_df(ds, s)
        un = pd.DataFrame({"ma_don": raw["ma_don"], "ten_khach_hang": raw["ten_khach_hang"],
                           "khoi_luong_kg": [f"{_n(x)} kg" if x != "" else "" for x in raw["khoi_luong_kg"]],
                           "ly_do": raw["ly_do"], "goi_y": [reason_advice(str(x)) for x in raw["ly_do"]]})
        self.lbl_un.hide()
        self.h_un.setVisible(bool(len(un)))
        self.tbl_un.setVisible(bool(len(un)))
        self.m_un.set_df(un)
        self.fit_un.apply()

        for v in used + unused:
            r = routes.get(v.id)
            text = f"{v.id}   kho {v.depot}\n" + (f"{len(r.orders)} đơn, {_n(r.km)} km" if r else "Không sử dụng")
            it = QListWidgetItem(color_icon(colors.get(v.id, "#333") if r else C["line_strong"]), text)
            it.setData(Qt.UserRole, v.id)
            if not r:
                it.setForeground(QBrush(QColor(C["ink3"])))
            self.veh_list.addItem(it)
        self.veh_list.setCurrentRow(0)
        self.m_chk.set_df(pd.DataFrame([{"Kết quả": "ĐẠT" if c.ok else "KHÔNG ĐẠT", "Mã": c.code,
                                         "Nội dung": c.message} for c in checks]))
        fit_columns(self.tbl_chk, 700)

    def _current_vehicle(self) -> Optional[str]:
        it = self.veh_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def open_vehicle_detail(self, vid: str):
        self.seg_view.set_index(1)
        self._set_res_view(1)
        for i in range(self.veh_list.count()):
            if self.veh_list.item(i).data(Qt.UserRole) == vid:
                self.veh_list.setCurrentRow(i)
                break

    def show_vehicle_detail(self):
        s = self._current_solution()
        vid = self._current_vehicle()
        self.tree_dir.clear()
        while self.det_route_box.count():
            it = self.det_route_box.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        self.det_tabs.setVisible(True)
        if s is None or vid is None:
            return
        ds = self.ds
        v = ds.vehicle_map[vid]
        r = next((x for x in s.routes if x.vehicle == vid), None)
        col = vehicle_colors(ds).get(vid, "#333") if r else C["line_strong"]
        self.det_swatch.setStyleSheet(f"background:{col};border-radius:6px;")
        self.lbl_vtitle.setText(vid)
        self.lbl_vsub.setText(f"Kho {v.depot}, hết ca {fmt_hhmm(v.shift_end)}")
        ds_ = self.det_strip
        if r is None:
            for c in ds_.values():
                c.set("–", "")
            ds_["orders"].set("0", "không dùng trong phương án")
            self.m_stops.set_df(pd.DataFrame())
            self.lbl_dir.setText("")
            self.det_tabs.setVisible(False)
            note = QLabel(f"Xe {vid} không được phân đơn nào trong phương án {s.method}, nên không phát sinh chi phí. "
                          "Chọn một xe khác ở danh sách bên trái để xem lịch trình.")
            note.setObjectName("note")
            note.setWordWrap(True)
            self.det_route_box.addWidget(note)
            return
        pk = r.load_kg / v.cap_kg * 100 if v.cap_kg else 0
        pm = r.load_m3 / v.cap_m3 * 100 if v.cap_m3 else 0
        ds_["orders"].set(str(len(r.orders)), f"{len(r.late_orders)} đơn trễ" if r.late_orders else "tất cả đúng hạn",
                          "err" if r.late_orders else None)
        ds_["km"].set(f"{_n(r.km)} km", "")
        ds_["time"].set(f"{fmt_hhmm(r.depart)}–{fmt_hhmm(r.back)}", f"hết ca {fmt_hhmm(v.shift_end)}")
        ds_["kg"].set(f"{_n(pk, 0)}%", f"{_n(r.load_kg)} / {_n(v.cap_kg, 0)} kg", "err" if pk > 100 else None)
        ds_["m3"].set(f"{_n(pm, 0)}%", f"{_n(r.load_m3, 2)} / {_n(v.cap_m3, 0)} m³", "err" if pm > 100 else None)
        ds_["cost"].set(f"{_n(r.cost / 1e6, 2)} tr", f"{_n(r.cost, 0)} VND")
        self.det_route_box.addWidget(RouteStrip(route_stops(r, set(r.late_orders)), col))
        om = ds.order_map
        rows = []
        for st in r.stops:
            name = ds.depots[st.loc].name if st.loc in ds.depots else om[st.loc].name
            addr = ds.depots[st.loc].address if st.loc in ds.depots else om[st.loc].address
            stop = st.kind == STOP_LABEL
            rows.append({"TT": st.seq, "Mã": st.loc, "Loại": st.kind, "Tên": name, "Địa chỉ": addr,
                         "Đến": "" if st.kind == START_LABEL else fmt_hhmm(st.arrive),
                         "Chờ (phút)": int(round(st.wait)) if st.wait else "",
                         "Bắt đầu dỡ": fmt_hhmm(st.start) if stop else ("Rời kho " + fmt_hhmm(st.start) if st.kind == START_LABEL else ""),
                         "Dỡ xong": fmt_hhmm(st.finish) if stop else ("Về kho " + fmt_hhmm(st.finish) if st.kind == END_LABEL else ""),
                         "Khung giờ": st.window, "kg": _n(st.kg) if stop else "", "m³": _n(st.m3, 2) if stop else "",
                         "km chặng": _n(st.km_from_prev, 2) if st.seq else "",
                         "Trạng thái": ("TRỄ" if st.late_min > 0 else "Đúng hạn") if stop else ""})
        self.m_stops.set_df(pd.DataFrame(rows))
        fit_columns(self.tbl_stops, 240)
        geo = self._geo_for(s.method, vid)
        if geo is None:
            self.lbl_dir.setText("Chưa có chỉ đường cho phương án này. Bấm Lấy đường đi thực tế để lấy tuyến theo "
                                 f"mạng đường thật (nguồn: {PROVIDER_NAME[self._source()]}).")
            return
        if geo.error:
            self.lbl_dir.setText(f"Không lấy được đường thực: {geo.error}")
            return
        src = "Google Routes API" if geo.provider == "google" else "OSRM, dữ liệu OpenStreetMap"
        self.lbl_dir.setText(f"Nguồn: {src}. Tổng {_n(geo.km)} km, khoảng {_n(geo.minutes, 0)} phút lái xe, chưa "
                             "gồm thời gian chờ và dỡ hàng. Bấm từng chặng để xem chỉ dẫn.")
        for k, lg in enumerate(geo.legs, start=1):
            top = QTreeWidgetItem([f"Chặng {k}: {lg.start} → {lg.end}", f"{_n(lg.km, 2)} km", f"{_n(lg.minutes, 0)} phút"])
            top.setFont(0, qfont(9.5, 600))
            for st in lg.steps:
                top.addChild(QTreeWidgetItem([st.text, f"{_n(st.km * 1000, 0)} m" if st.km < 1 else f"{_n(st.km, 1)} km",
                                              f"{_n(st.minutes, 0)} phút" if st.minutes >= 1 else "< 1 phút"]))
            self.tree_dir.addTopLevelItem(top)
        if self.tree_dir.topLevelItemCount():
            self.tree_dir.topLevelItem(0).setExpanded(True)

    def run_tv5(self):
        s = self._current_solution()
        if s is None:
            QMessageBox.information(self, APP_NAME, "Chưa có kết quả để kiểm tra.")
            return
        try:
            out = run_tv5_checker(self.ds, s, Path(tempfile.gettempdir()) / "smartlogistics_tv5")
        except Exception as exc:  # noqa: BLE001
            out = f"Không chạy được công cụ của TV5: {exc}"
        self._show_text(f"Công cụ kiem_tra_ket_qua.py (TV5) - {s.method}", out)

    # =========================================================================================== trang Bản đồ
    def _tab_map(self):
        w = QSplitter(Qt.Horizontal)
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumWidth(290)
        panel.setMaximumWidth(380)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(14, 14, 14, 14)
        pl.setSpacing(10)
        lab = QLabel("Nguồn bản đồ")
        lab.setObjectName("h3")
        pl.addWidget(lab)
        self.seg_provider = Segmented([t for t, _ in PROVIDERS])
        saved = self.settings.value("map_provider", "osm")
        self.seg_provider.set_index(1 if saved == "google" else 0, animate=False)
        self.seg_provider.changed.connect(lambda _=None: self._provider_changed())
        self.seg_provider.setToolTip("OpenStreetMap: miễn phí, hiện ngay trong app, đường đi từ OSRM (cần Internet). "
                                     "Google Maps: cần API key.")
        pl.addWidget(self.seg_provider)
        self.lbl_key = QLabel("")
        self.lbl_key.setWordWrap(True)
        pl.addWidget(self.lbl_key)
        bk = Button("Google API key", "ghost", "key", small=True)
        bk.clicked.connect(self.show_settings)
        pl.addWidget(bk, 0, Qt.AlignLeft)
        pl.addSpacing(4)
        roww = QWidget()
        row = QHBoxLayout(roww)
        row.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("Phương án")
        lab.setObjectName("h3")
        row.addWidget(lab)
        self.cb_map_sol = QComboBox()
        self.cb_map_sol.currentIndexChanged.connect(lambda _=None: (self._fill_map_vehicles(), self.refresh_map()))
        row.addWidget(self.cb_map_sol, 1)
        pl.addWidget(roww)
        roww.hide()
        self.btn_fetch = Button("Lấy đường đi thực tế", "accent", "route")
        self.btn_fetch.align_left = True
        self.btn_fetch.setToolTip("Vẽ tuyến theo mạng đường thật và lấy chỉ dẫn từng bước cho mọi xe")
        self.btn_fetch.clicked.connect(self.fetch_routes)
        pl.addWidget(self.btn_fetch)
        pl.addSpacing(4)
        lab = QLabel("Xe")
        lab.setObjectName("h3")
        pl.addWidget(lab)
        self.veh_map_list = QListWidget()
        self.veh_map_list.setObjectName("vlist")
        self.veh_map_list.setToolTip("Bỏ chọn ô để ẩn tuyến, bấm vào tên xe để làm nổi bật")
        self.veh_map_list.itemChanged.connect(lambda _=None: self.refresh_map())
        self.veh_map_list.currentRowChanged.connect(lambda _=None: self._map_focus_changed())
        pl.addWidget(self.veh_map_list, 1)
        r2 = QHBoxLayout()
        r2.setSpacing(6)
        ball = Button("Xem tất cả", "ghost", "layers", small=True)
        ball.clicked.connect(lambda: (self.veh_map_list.setCurrentRow(-1), self.refresh_map()))
        r2.addWidget(ball)
        r2.addStretch(1)
        bg = Button("Google Maps", "secondary", "external", small=True)
        bg.setToolTip("Mở chỉ đường của xe đang chọn trên Google Maps trong trình duyệt (không cần API key)")
        bg.clicked.connect(lambda: self.open_gmaps(self._map_vehicle()))
        r2.addWidget(bg)
        pl.addLayout(r2)
        bb = Button("Mở bản đồ trong trình duyệt", "ghost", "external", small=True)
        bb.clicked.connect(self.open_map_browser)
        pl.addWidget(bb, 0, Qt.AlignLeft)
        w.addWidget(panel)
        # Nền OpenStreetMap vẽ thẳng trong app; chỉ Google Maps (khi có API key) mới cần khung web nhúng.
        self.web = None
        self.osm_map = OsmMap()
        self.map_stack = QStackedWidget()
        self.map_stack.addWidget(self.osm_map)
        w.addWidget(self.map_stack)
        w.setSizes([320, 1000])
        w.setCollapsible(0, False)
        self._update_key_label()
        return w

    # ---- tiện ích bản đồ
    def _provider(self) -> str:
        return PROVIDERS[self.seg_provider.index()][1]

    def _source(self) -> str:
        """Nguồn thực sự dùng: Google chỉ khi có API key và máy chạy được khung web, còn lại là OpenStreetMap."""
        return "google" if self._provider() == "google" and key_ok(self._api_key()) and HAS_WEB else "osm"

    def _web_view(self):
        if self.web is None:
            self.web = QWebEngineView()
            st = self.web.settings()
            st.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
            st.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
            self.web.page().setBackgroundColor(QColor(C["sunk"]))
            self.map_stack.addWidget(self.web)
        return self.web

    def _api_key(self) -> str:
        return (self.settings.value("google_api_key", "") or os.environ.get("GOOGLE_MAPS_API_KEY", "")).strip()

    def _update_key_label(self):
        if self._provider() == "google":
            if key_ok(self._api_key()) and not HAS_WEB:
                self.lbl_key.setText("Máy này không chạy được khung Google Maps trong app nên bản đồ đang dùng nền "
                                     "OpenStreetMap.")
                repolish(self.lbl_key, "warn")
            elif key_ok(self._api_key()):
                self.lbl_key.setText("Đã có API key. Nền Google Maps; đường thực và chỉ dẫn từ Google Routes API.")
                repolish(self.lbl_key, "ok")
            else:
                self.lbl_key.setText("Chưa có Google API key nên bản đồ đang dùng nền OpenStreetMap. Nút Google Maps "
                                     "bên dưới vẫn mở chỉ đường được mà không cần key.")
                repolish(self.lbl_key, "warn")
        else:
            self.lbl_key.setText("")
        self.lbl_key.setVisible(bool(self.lbl_key.text()))

    def _provider_changed(self):
        self.settings.setValue("map_provider", self._provider())
        self._update_key_label()
        self.refresh_map()
        self.show_vehicle_detail()

    def _map_solution(self) -> Optional[Solution]:
        return self.solutions.get(self.cb_map_sol.currentText()) if self.solutions else None

    def _geo_for(self, method: str, vid: str):
        d = self.geos.get((method, self._source()))
        return d.get(vid) if d else None

    def _fill_map_vehicles(self):
        self.veh_map_list.blockSignals(True)
        self.veh_map_list.clear()
        s = self._map_solution()
        if s is not None and self.ds is not None:
            colors = vehicle_colors(self.ds)
            for r in s.routes:
                it = QListWidgetItem(color_icon(colors.get(r.vehicle, "#333")),
                                     f"{r.vehicle}    {len(r.orders)} đơn, {_n(r.km)} km")
                it.setData(Qt.UserRole, r.vehicle)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                self.veh_map_list.addItem(it)
        self.veh_map_list.setCurrentRow(-1)
        self.veh_map_list.blockSignals(False)

    def _map_vehicle(self) -> Optional[str]:
        it = self.veh_map_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _hidden(self) -> set:
        out = set()
        for i in range(self.veh_map_list.count()):
            it = self.veh_map_list.item(i)
            if it.checkState() != Qt.Checked:
                out.add(it.data(Qt.UserRole))
        return out

    def _map_focus_changed(self):
        self.refresh_map()

    def refresh_map(self):
        if not hasattr(self, "veh_map_list"):
            return
        if self.ds is None:
            self.map_stack.setCurrentWidget(self.osm_map)
            self.osm_map.clear()
            return
        sol, src = self._map_solution(), self._source()
        geos = self.geos.get((sol.method, src)) if sol else None
        if src == "google":
            if self._write_map_file():
                self.map_stack.setCurrentWidget(self._web_view())
                self.web.load(QUrl.fromLocalFile(str(self._map_file)))
        else:
            self.map_stack.setCurrentWidget(self.osm_map)
            self._auto_fetch(sol)
            bad = [g.vehicle for g in (geos or {}).values() if g.error]
            note = ("" if sol is None else self._auto.get(id(sol), [None, ""])[1] if geos is None else
                    f"Chưa lấy được đường đi của {', '.join(bad)}, đang nối thẳng" if bad else "")
            self.osm_map.set_data(self.ds, sol, geos, self._map_vehicle(), self._hidden(), note)

    def _write_map_file(self) -> bool:
        """Ghi bản đồ HTML (dùng cho Google Maps và nút mở trong trình duyệt)."""
        sol, src = self._map_solution(), self._source()
        geos = self.geos.get((sol.method, src)) if sol else None
        try:
            html = build_map(self.ds, sol, False, self.ed_osrm.text().strip(), geos=geos, provider=src,
                             api_key=self._api_key(), focus=self._map_vehicle(), hidden=self._hidden())
            self._map_file.write_text(html, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            self.toast(f"Không vẽ được bản đồ: {exc}", "err")
            return False
        return True

    def _auto_fetch(self, sol: Optional[Solution]):
        """Có kế hoạch là tự lấy đường thực từ OSRM ở luồng nền, mỗi phương án một lần, không khóa giao diện.
        Dùng luồng daemon riêng để không chiếm chỗ của việc khác và không giữ ứng dụng lại khi đóng."""
        if sol is None or (sol.method, "osm") in self.geos or id(sol) in self._auto:
            return
        self._auto = {k: v for k, v in self._auto.items() if self.solutions.get(v[0].method) is v[0]}
        self._auto[id(sol)] = [sol, "Đang lấy đường đi trên bản đồ…"]
        sig, ds, url = WorkerSignals(), self.ds, self.ed_osrm.text().strip()

        def done(res):
            self._auto_sigs.discard(sig)
            if self.solutions.get(sol.method) is not sol or (sol.method, "osm") in self.geos:
                return                    # đã đổi dữ liệu, lập lại kế hoạch hoặc người dùng đã lấy trước
            if any(not g.error for g in res.values()):
                self.geos[(sol.method, "osm")] = res
                self._auto.pop(id(sol), None)
            elif id(sol) in self._auto:
                self._auto[id(sol)][1] = "Chưa lấy được đường đi, đang nối thẳng. Kiểm tra mạng rồi thử lại"
            self.refresh_map()
            self.show_vehicle_detail()

        def job():
            try:
                res = fetch_all(ds, sol, "osm", "", url)
            except Exception as exc:  # noqa: BLE001
                res = {r.vehicle: RouteGeo(r.vehicle, "osrm", [], [], str(exc)) for r in sol.routes}
            try:
                sig.done.emit(res)
            except RuntimeError:          # ứng dụng đã đóng
                pass
        sig.done.connect(done)
        self._auto_sigs.add(sig)
        threading.Thread(target=job, daemon=True).start()

    def open_map_browser(self):
        if self.ds is not None and self._write_map_file():
            webbrowser.open(self._map_file.as_uri())

    def focus_on_map(self, vid: Optional[str]):
        if vid is None:
            return
        s = self._current_solution()
        if s is not None:
            self.cb_map_sol.setCurrentText(s.method)
        for i in range(self.veh_map_list.count()):
            if self.veh_map_list.item(i).data(Qt.UserRole) == vid:
                self.veh_map_list.setCurrentRow(i)
        self.tabs.setCurrentIndex(6)
        self.refresh_map()

    def open_gmaps(self, vid: Optional[str]):
        s = self._map_solution() if self.tabs.currentIndex() == 6 else self._current_solution()
        if s is None or vid is None:
            QMessageBox.information(self, APP_NAME, "Hãy chọn một xe trong danh sách trước.")
            return
        r = next((x for x in s.routes if x.vehicle == vid), None)
        if r is None:
            QMessageBox.information(self, APP_NAME, f"Xe {vid} không có tuyến trong phương án này.")
            return
        pts = [self.ds.coords(st.loc) for st in r.stops]
        urls = gmaps_urls(pts)
        if len(urls) > 1:
            QMessageBox.information(self, APP_NAME, f"Tuyến của {vid} có {len(r.orders)} điểm giao, vượt giới hạn 9 điểm "
                                                    f"dừng của Google Maps, nên được mở thành {len(urls)} đoạn nối tiếp.")
        for u in urls:
            webbrowser.open(u)

    def fetch_routes(self):
        s = self._map_solution() if self.tabs.currentIndex() == 6 else self._current_solution()
        if s is None or self.ds is None:
            QMessageBox.information(self, APP_NAME, "Chưa có kết quả. Hãy chạy tối ưu trước.")
            return
        prov = self._source()             # chưa có Google API key thì dùng OSRM
        if self._is_busy():
            return
        self._start("Đang lấy đường đi thực tế...")
        wk = Worker(fetch_all, self.ds, s, prov, self._api_key(), self.ed_osrm.text().strip(), with_log=True)
        wk.signals.log.connect(lambda m: self.statusBar().showMessage(m, 4000))
        wk.signals.done.connect(lambda res, m=s.method, p=prov: self._routes_done(m, p, res))
        wk.signals.failed.connect(lambda e: self._failed("Không lấy được đường đi", e))
        self._run_job(wk)

    def _routes_done(self, method, prov, res):
        self._stop()
        old = self.geos.get((method, prov)) or {}      # xe nào lần này lỗi thì giữ đường đã lấy trước đó
        self.geos[(method, prov)] = {v: old[v] if g.error and v in old and not old[v].error else g
                                     for v, g in res.items()}
        errs = [g for g in res.values() if g.error]
        self.refresh_map()
        self.show_vehicle_detail()
        if errs:
            QMessageBox.warning(self, APP_NAME, "Một số xe chưa lấy được đường thực:\n" +
                                "\n".join(f"- {g.vehicle}: {g.error}" for g in errs[:6]))
        else:
            self.statusBar().showMessage(f"Đã lấy đường thực cho {len(res)} xe", 6000)
            self.toast(f"Đã lấy đường đi thực tế và chỉ dẫn cho {len(res)} xe.")

    # =========================================================================================== Cài đặt
    def show_settings(self):
        d = QDialog(self)
        d.setWindowTitle("Cài đặt")
        d.resize(660, 540)
        lay = QVBoxLayout(d)
        lay.setContentsMargins(20, 6, 20, 16)
        g = QGroupBox("Google Maps Platform")
        f = QFormLayout(g)
        ed = QLineEdit(self._api_key())
        ed.setEchoMode(QLineEdit.Password)
        ed.setPlaceholderText("Dán API key (bắt đầu bằng AIza...)")
        show = Button("Hiện", "secondary", "eye", small=True)
        show.setCheckable(True)
        show.toggled.connect(lambda on: ed.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        row = QHBoxLayout()
        row.addWidget(ed, 1)
        row.addWidget(show)
        f.addRow("API key", row)
        res = QLabel("")
        res.setWordWrap(True)
        bt = Button("Kiểm tra key", "secondary", "check", small=True)

        def do_test():
            res.setText("Đang kiểm tra...")
            res.repaint()
            err = test_google_key(ed.text().strip())
            res.setText("Key dùng được với Routes API." if not err else f"Lỗi: {err}")
            repolish(res, "ok" if not err else "err")
        bt.clicked.connect(do_test)
        f.addRow(bt, res)
        help_ = QLabel(
            "Cách lấy key: vào console.cloud.google.com → tạo dự án → bật <b>Maps JavaScript API</b> và "
            "<b>Routes API</b> → gắn tài khoản thanh toán → APIs &amp; Services → Credentials → Create API key. "
            "Không giới hạn HTTP referrer cho key dùng trong ứng dụng này (bản đồ chạy từ tệp cục bộ).<br>"
            "Key chỉ lưu trên máy này (cài đặt người dùng của Windows), không ghi vào thư mục dự án.")
        help_.setWordWrap(True)
        help_.setObjectName("hint")
        f.addRow(help_)
        lay.addWidget(g)
        g2 = QGroupBox("OSRM")
        f2 = QFormLayout(g2)
        ed2 = QLineEdit(self.ed_osrm.text())
        f2.addRow("Máy chủ OSRM", ed2)
        lay.addWidget(g2)
        lay.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        for sb, txt in ((QDialogButtonBox.Save, "Lưu"), (QDialogButtonBox.Cancel, "Hủy")):
            bb.button(sb).setText(txt)
            bb.button(sb).setIcon(QIcon())
            bb.button(sb).setMinimumWidth(88)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        if d.exec_() == QDialog.Accepted:
            self.settings.setValue("google_api_key", ed.text().strip())
            self.ed_osrm.setText(ed2.text().strip())
            self.settings.setValue("osrm_url", ed2.text().strip())
            self.geos = {k: v for k, v in self.geos.items() if k[1] != "google"}
            self._update_key_label()
            self.refresh_map()
