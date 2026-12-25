# -*- coding: utf-8 -*-
"""Cửa sổ chính của Smart Logistics App (PyQt5)."""
from __future__ import annotations

import dataclasses
import os
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
from PyQt5.QtCore import QLocale, QSettings, QThreadPool, Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (QAction, QApplication, QMenu, QSizePolicy, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                             QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
                             QRadioButton, QScrollArea, QSpinBox, QFrame, QStackedWidget, QSplitter, QTabWidget,
                             QTextBrowser, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, app_root, datasets
from .. import matrix as mxmod
from .. import validation as valmod
from ..advice import issue_advice
from ..config import OSRM_URL
from ..baseline import solve_first_fit
from ..evaluate import kpis, verify, vn
from ..export import export_all, kpi_df
from ..mapview import build_map
from ..models import DataLoadError, Dataset, load_dataset
from ..solution import Solution
from ..ils import ils_available, solve_plan
from ..solver import FIRST_SOLUTIONS, METAHEURISTICS, ortools_available, recommended_time_limit, solve_ortools
from . import theme
from .components import (Button, ChoiceCard, EmptyState, IconButton, NavRail, ProgressLine, RouteStepper, Segmented,
                         ShadowHost, StatStrip, Switch, Toast, WorkflowStep, fade_in, repolish)
from ..delivery_sheet import build_sheets_html
from .results_map import ResultsMapMixin
from .theme import C
from .widgets import DataFrameModel, FitColumns, Worker, fit_columns, make_table

try:
    if os.environ.get("SMARTLOG_NO_WEB"):
        raise ImportError("QtWebEngine bị tắt")
    HAS_WEB = True
except Exception:  # noqa: BLE001
    HAS_WEB = False

LEVEL_COLOR = {"ERROR": C["err_soft"], "WARNING": C["warn_soft"], "INFO": "#EEF3F9"}
ORG = "SmartLogistics"
MAP_PAGE = 6

# Tình trạng đường: hệ số nhân thời gian chạy xe của OSRM. Mức 2 lần theo trung vị thời gian thực / OSRM của 18.896 chặng
# Delhivery (docs/SO_SANH_THUAT_TOAN.md); chưa đo được riêng cho TP.HCM.
ROAD_LEVELS = (("Đường thông thoáng", 1.0), ("Đường đông: chậm 1,5 lần", 1.5), ("Kẹt xe: chậm 2 lần", 2.0))

# (tiêu đề trang, biểu tượng, chú thích khi rê chuột vào tiêu đề, nhãn trên thanh điều hướng, thuộc chế độ nâng cao)
PAGES = [("Bắt đầu", "home", "Ba bước để có kế hoạch giao hàng trong ngày.", "Bắt đầu", False),
         ("Dữ liệu đơn hàng, xe và kho", "data", "Sửa tệp CSV bằng Excel rồi bấm Tải lại.", "Dữ liệu", False),
         ("Kiểm tra dữ liệu", "check", "Phát hiện dữ liệu sai hoặc thiếu trước khi lập kế hoạch.", "Kiểm tra dữ liệu",
          True),
         ("Quãng đường giữa các điểm", "matrix", "Khoảng cách và thời gian di chuyển giữa mọi cặp địa điểm (ma trận "
          "đường đi).", "Quãng đường", True),
         ("Thiết lập thuật toán", "optimize", "Chọn phương pháp, thời gian tính và thử độ nhạy chi phí.",
          "Thuật toán", True),
         ("Kế hoạch giao hàng", "result", "Xe nào đi đâu, lúc mấy giờ, đơn nào chưa giao được và vì sao.",
          "Kế hoạch giao hàng", False),
         ("Bản đồ", "map", "Tuyến của từng xe trên bản đồ thực, kèm chỉ đường.", "Bản đồ", False),
         ("So sánh phương án", "stats", "So sánh chi phí, quãng đường và mức sử dụng xe giữa các phương án.",
          "So sánh phương án", True)]
NAV_ORDER = [0, 5, 6, 1, 2, 3, 4]   # trang So sánh phương án (7) không còn trên thanh điều hướng

# tên cột dễ hiểu cho bảng dữ liệu (tệp CSV vẫn giữ tên cột gốc)
COL_ORDERS = {"ma_don": "Mã đơn", "ten_khach_hang": "Khách hàng", "dia_chi": "Địa chỉ", "vi_do": "Vĩ độ",
              "kinh_do": "Kinh độ", "khoi_luong_kg": "Khối lượng (kg)", "the_tich_m3": "Thể tích (m³)",
              "thoi_gian_phuc_vu_phut": "Thời gian dỡ (phút)", "gio_bat_dau": "Nhận hàng từ",
              "gio_ket_thuc": "Nhận hàng đến", "kho_phuc_vu": "Kho được giao"}
COL_VEHICLES = {"ma_xe": "Mã xe", "ma_kho_quan_ly": "Thuộc kho", "tai_trong_kg": "Tải trọng (kg)",
                "the_tich_m3": "Thể tích (m³)", "gio_bat_dau_ca": "Bắt đầu ca", "gio_ket_thuc_ca": "Hết ca",
                "chi_phi_vnd_km": "Chi phí mỗi km (VND)", "chi_phi_co_dinh_vnd": "Chi phí mỗi ca (VND)"}
COL_DEPOTS = {"ma_kho": "Mã kho", "ten_kho": "Tên kho", "dia_chi": "Địa chỉ", "vi_do": "Vĩ độ", "kinh_do": "Kinh độ"}
RESULT_PAGE = 5


class _NavAdapter:
    """Giữ giao diện cũ self.tabs.setCurrentIndex(i) cho thanh điều hướng mới."""

    def __init__(self, nav):
        self.nav = nav

    def setCurrentIndex(self, i):
        self.nav.setCurrentRow(i)

    def currentIndex(self):
        return self.nav.currentRow()

    def count(self):
        return self.nav.count()


def _load_road_file(path, ds):
    """Nạp travel_matrix.csv; chỉ nhận quãng đường thực, từ chối tệp ước lượng đường chim bay."""
    m = mxmod.load_csv(path, ds)
    if m.is_estimate:
        raise ValueError("Tệp này là ma trận ước lượng theo đường chim bay. Ứng dụng chỉ dùng quãng đường thực: "
                         "chọn Đường thực OSRM hoặc một tệp travel_matrix.csv lấy từ OSRM.")
    moved = mxmod.moved_locations(ds, m)
    if moved:
        raise ValueError(f"Tệp này được lấy cho tọa độ khác của {', '.join(moved[:4])}. Hãy chọn Đường thực OSRM để lấy "
                         "lại quãng đường.")
    return m


def vnum(x, nd=1):
    return vn(x, "{:,.%df}" % nd)


class MainWindow(ResultsMapMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        theme.load_fonts()
        QApplication.instance().setFont(theme.qfont(9.5))
        self.setWindowTitle(f"{APP_NAME} {__version__} - Lập kế hoạch giao hàng đa kho")
        self.resize(1400, 880)
        self.setMinimumSize(1180, 720)
        self.setStyleSheet(theme.stylesheet())
        self.settings = QSettings(ORG, "SmartLogisticsApp")
        self.pool = QThreadPool.globalInstance()
        self.ds: Optional[Dataset] = None
        self.ds_desc = ""
        self._last_load: Optional[Tuple[Path, str, str]] = None     # bộ vừa mở (thư mục, tên, mô tả), kể cả khi đọc lỗi
        self.load_error = ""         # lý do bộ vừa mở không đọc được
        self.issues: List[valmod.Issue] = []
        self.matrix: Optional[mxmod.Matrix] = None
        self._moved_note = ""        # quãng đường đã lưu bị bỏ vì tọa độ trong tệp dữ liệu vừa sửa
        self._plan_factor = self._next_factor = 1.0     # hệ số thời gian chạy xe của kế hoạch đang có
        self.solutions: Dict[str, Solution] = {}
        self.planned_at = ""
        self.busy = False
        self.exported_to = ""
        self._map_file = Path(tempfile.gettempdir()) / "smartlogistics_map.html"

        self._adv_widgets: List[QWidget] = []   # chỉ hiện ở chế độ nâng cao
        self._build_actions()
        self._build_shell()
        builders = [self._tab_overview, self._tab_data, self._tab_validate, self._tab_matrix, self._tab_optimize,
                    self._tab_results, self._tab_map, self._tab_stats]
        for (title, icon, sub, _nl, _adv), build in zip(PAGES, builders):
            self.stack.addWidget(self._page_wrap(title, sub, build(), scroll=icon in ("home", "optimize")))
        for k in NAV_ORDER:
            title, icon, _sub, nav_label, adv = PAGES[k]
            self.nav.addItem(icon, nav_label, k, adv)
        self.nav.currentRowChanged.connect(self._show_page)
        self.tabs = _NavAdapter(self.nav)
        self.sw_adv.setChecked(self.settings.value("advanced", False, type=bool))
        self.sw_adv.toggled.connect(self._apply_mode)
        self._apply_mode(self.sw_adv.isChecked(), first=True)
        self.nav.setCurrentRow(0)
        self.statusBar().hide()
        self._fill_dataset_combo()

    # =========================================================================================== khung
    def _build_shell(self):
        """Thanh bên (cùng nền với cửa sổ), thanh tiêu đề có tuyến các bước, nội dung đặt trên một tờ bo góc."""
        root = ShadowHost()
        root.setObjectName("root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QWidget()
        side.setFixedWidth(232)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 12, 14, 14)
        sv.setSpacing(0)
        # thương hiệu: biểu tượng tuyến nhỏ + chữ, thẳng cột với biểu tượng và chữ của menu,
        # cao bằng hàng điều khiển trên thanh tiêu đề
        brand_w = QWidget()
        brand_w.setFixedHeight(36)
        brand = QHBoxLayout(brand_w)
        brand.setContentsMargins(16, 0, 0, 0)
        brand.setSpacing(8)
        mark = QLabel()
        mark.setFixedSize(22, 22)
        mark.setPixmap(theme.pixmap("route", C["accent"], 22, stroke=2.1))
        brand.addWidget(mark, 0, Qt.AlignVCenter)
        b1 = QLabel("Smart Logistics")
        b1.setObjectName("brand")
        brand.addWidget(b1, 1, Qt.AlignVCenter)
        sv.addWidget(brand_w)
        sv.addSpacing(24)
        self.nav = NavRail()
        sv.addWidget(self.nav)
        sv.addStretch(1)
        self.sw_adv = Switch("Chế độ nâng cao")
        self.sw_adv.setToolTip("Hiện thêm ba trang chuyên sâu: kiểm tra dữ liệu chi tiết, quãng đường (ma trận) và "
                               "thiết lập thuật toán")
        sv.addWidget(self.sw_adv)
        bhelp = Button("Hướng dẫn sử dụng", "ghost", "help")
        bhelp.align_left = True
        bhelp.clicked.connect(self.show_help)
        sv.addWidget(bhelp)
        sv.addSpacing(6)
        ver = QLabel(f"Phiên bản {__version__}")
        ver.setObjectName("version")
        ver.setContentsMargins(46, 0, 0, 0)
        sv.addWidget(ver)
        h.addWidget(side)

        main = QWidget()
        mv = QVBoxLayout(main)
        mv.setContentsMargins(0, 10, 14, 14)
        mv.setSpacing(10)
        header = QHBoxLayout()
        header.setContentsMargins(4, 0, 0, 0)
        header.setSpacing(8)
        self.cb_ds = QComboBox()
        self.cb_ds.setMinimumWidth(260)
        self.cb_ds.setToolTip("Bộ dữ liệu đang dùng")
        self.cb_ds.activated.connect(self._on_dataset_selected)
        header.addWidget(self.cb_ds)
        bopen = IconButton("folder", "Mở thư mục dữ liệu khác...")
        bopen.clicked.connect(self.open_folder)
        header.addWidget(bopen)
        header.addSpacing(18)
        self.stepper = RouteStepper([("data", "Dữ liệu"), ("valid", "Kiểm tra"), ("matrix", "Quãng đường"),
                                     ("solve", "Kế hoạch")])
        self.stepper.clicked.connect(lambda k: self.tabs.setCurrentIndex({"data": 1, "valid": 2, "matrix": 3,
                                                                         "solve": 5}[k]))
        header.addWidget(self.stepper)
        header.addStretch(1)
        bexp = Button("Xuất kết quả", "secondary", "export")
        bexp.clicked.connect(self.export_results)
        header.addWidget(bexp)
        self.btn_run_all = Button("Lập kế hoạch", "primary", "play")
        self.btn_run_all.setToolTip("Kiểm tra dữ liệu rồi tự chia đơn cho xe và sắp thứ tự giao (Ctrl+R)")
        self.btn_run_all.clicked.connect(self.run_solve)
        header.addWidget(self.btn_run_all)
        bmore = IconButton("more", "Thêm: mở, nhập Excel, tạo bộ dữ liệu, cài đặt, trợ giúp")
        bmore.clicked.connect(lambda: self.more_menu.exec_(bmore.mapToGlobal(bmore.rect().bottomLeft())))
        header.addWidget(bmore)
        mv.addLayout(header)

        sheet = QFrame()
        sheet.setObjectName("sheet")
        sl = QVBoxLayout(sheet)
        sl.setContentsMargins(1, 1, 1, 1)
        self.stack = QStackedWidget()
        sl.addWidget(self.stack)
        root.target = sheet
        mv.addWidget(sheet, 1)
        h.addWidget(main, 1)
        self.setCentralWidget(root)

    def _page_wrap(self, title, sub, page, scroll=False):
        w = QWidget()
        w.setObjectName("page")
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 22, 28, 22)
        v.setSpacing(0)
        t = QLabel(title)
        t.setObjectName("pageTitle")
        t.setToolTip(sub)
        v.addWidget(t)
        v.addSpacing(16)
        if scroll:
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.NoFrame)
            page.setObjectName("pageInner")
            sc.setWidget(page)
            v.addWidget(sc, 1)
        else:
            v.addWidget(page, 1)
        return w

    def _show_page(self, i):
        self.stack.setCurrentIndex(i)
        if i != MAP_PAGE:  # hiệu ứng mờ không áp dụng cho trang có bản đồ web
            fade_in(self.stack.currentWidget())

    def _set_step(self, key, state, tip=""):
        self.stepper.set_state(key, state, tip)

    def toast(self, text, kind="ok"):
        Toast.show_message(self.centralWidget(), text, kind)

    def _build_actions(self):
        self.act_open = QAction("Mở thư mục dữ liệu...", self, triggered=self.open_folder, shortcut="Ctrl+O")
        self.act_excel = QAction("Nhập từ Excel...", self, triggered=self.import_excel)
        self.act_reload = QAction("Tải lại", self, triggered=self.reload, shortcut="F5")
        self.act_validate = QAction("Kiểm tra dữ liệu", self, triggered=self.run_validation)
        self.act_matrix = QAction("Tạo ma trận quãng đường", self, triggered=self.build_matrix)
        self.act_solve = QAction("Lập kế hoạch giao hàng", self, triggered=self.run_solve, shortcut="Ctrl+R")
        self.act_print = QAction("In phiếu giao hàng", self, triggered=lambda: self.print_sheets(), shortcut="Ctrl+P")
        self.act_export = QAction("Xuất kết quả...", self, triggered=self.export_results, shortcut="Ctrl+E")

        self.more_menu = QMenu(self)
        m = self.more_menu.addMenu("Tệp")
        m.addAction(self.act_open)
        m.addAction(self.act_excel)
        m.addAction(QAction("Tạo bộ dữ liệu mới từ mẫu...", self, triggered=self.new_dataset))
        m.addAction(QAction("Mở thư mục dữ liệu trong Explorer", self, triggered=self.open_in_explorer))
        m.addAction(self.act_reload)
        m.addSeparator()
        m.addAction(self.act_export)
        m.addAction(self.act_print)
        m.addSeparator()
        m.addAction(QAction("Thoát", self, triggered=self.close))
        m = self.more_menu.addMenu("Xử lý")
        for a in (self.act_validate, self.act_matrix, self.act_solve):
            m.addAction(a)
        m.addSeparator()
        m.addAction(QAction("Cài đặt bản đồ (Google API key, OSRM)...", self, triggered=self.show_settings))
        m = self.more_menu.addMenu("Trợ giúp")
        m.addAction(QAction("Hướng dẫn sử dụng", self, triggered=self.show_help, shortcut="F1"))
        m.addAction(QAction("Màn hình chào (3 bước)", self, triggered=self.show_welcome))
        m.addAction(QAction("Giới thiệu", self, triggered=self.show_about))
        # phím tắt vẫn hoạt động dù không còn thanh menu
        for menu in self.more_menu.findChildren(QMenu):
            for a in menu.actions():
                if not a.shortcut().isEmpty():
                    self.addAction(a)

    # =========================================================================================== trang 1: bắt đầu
    def _tab_overview(self):
        """Trang Bắt đầu: ba bước bằng lời thường, mỗi bước có đúng một việc chính."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(0)
        self.lbl_ds_title = QLabel("Chưa có dữ liệu")
        self.lbl_ds_title.setObjectName("dsTitle")
        lay.addWidget(self.lbl_ds_title)
        self.lbl_ds_desc = QLabel("")
        self.lbl_ds_desc.setWordWrap(True)
        self.lbl_ds_desc.setObjectName("muted")
        lay.addWidget(self.lbl_ds_desc)
        lay.addSpacing(14)
        self.cards = StatStrip([("orders", "Đơn cần giao"), ("weight", "Tổng khối lượng"), ("volume", "Tổng thể tích"),
                                ("fleet", "Xe sẵn có"), ("kmin", "Cần ít nhất")])
        self.cards["kmin"].setToolTip("Số xe tối thiểu chỉ xét tải trọng và thể tích (cận dưới K_min). "
                                      "Thực tế có thể cần nhiều hơn vì khung giờ giao.")
        lay.addWidget(self.cards)
        lay.addSpacing(12)
        self.lbl_notes = QLabel("")
        self.lbl_notes.setWordWrap(True)
        self.lbl_notes.setObjectName("warn")
        lay.addWidget(self.lbl_notes)
        lay.addSpacing(6)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 14, 18, 10)
        cl.setSpacing(0)
        titles = ["Chọn đơn hàng cần giao", "Lập kế hoạch giao hàng", "Giao việc cho tài xế"]
        self.wf: List[WorkflowStep] = []
        for k, t in enumerate(titles):
            st = WorkflowStep(k + 1, t, first=k == 0, last=k == len(titles) - 1)
            st.title.setStyleSheet("font-size: 11.5pt;")
            st.setMinimumHeight(84)
            self.wf.append(st)
            cl.addWidget(st)
        self.wf_btn = {}

        def add(k, key, text, kind, icon, fn, tip=""):
            bt = Button(text, kind, icon)
            bt.clicked.connect(fn)
            if tip:
                bt.setToolTip(tip)
            self.wf[k].add_action(bt)
            self.wf_btn[key] = bt
        add(0, "data", "Xem dữ liệu", "ghost", None, lambda: self.tabs.setCurrentIndex(1))
        add(0, "fix", "Xem lỗi cần sửa", "secondary", "alert", lambda: self.tabs.setCurrentIndex(2))
        add(0, "open", "Chọn dữ liệu khác", "secondary", "folder", self.open_folder,
            "Mở thư mục có depots.csv, vehicles.csv, orders.csv (hoặc dùng Nhập từ Excel trong menu ⋯)")
        self.cb_road = QComboBox()
        for text, k in ROAD_LEVELS:
            self.cb_road.addItem(text, k)
        self.cb_road.setMinimumWidth(250)
        self.cb_road.setToolTip("OSRM tính thời gian khi đường thông thoáng. Chọn mức chậm hơn để kế hoạch chừa thêm "
                                "thời gian chạy xe; quãng đường không đổi.")
        self.cb_road.currentIndexChanged.connect(self._road_changed)
        self.wf[1].add_action(self.cb_road)
        add(1, "solve", "Lập kế hoạch", "primary", "play", self.run_solve)
        add(2, "res", "Xem kế hoạch", "secondary", "result", lambda: self.tabs.setCurrentIndex(RESULT_PAGE))
        add(2, "print", "In phiếu giao hàng", "secondary", "printer", lambda: self.print_sheets())
        add(2, "export", "Xuất Excel", "ghost", "export", self.export_results)
        lay.addWidget(card)
        lay.addStretch(1)
        return w

    def _overview_unreadable(self):
        """Trang Bắt đầu khi bộ dữ liệu không đọc được: nêu lỗi, khóa các bước sau."""
        self.lbl_ds_title.setText(self._last_load[1])
        self.lbl_ds_title.setToolTip(f"Thư mục: {self._data_folder()}")
        for card in self.cards.values():
            card.set("–", "")
        why = f"Không đọc được dữ liệu: {self.load_error.rstrip('.')}. Sửa tệp, lưu lại rồi bấm Tải lại (F5)."
        for k, state in (("data", "err"), ("valid", "todo"), ("matrix", "todo"), ("solve", "todo")):
            self._set_step(k, state, why if state == "err" else "")
        for step, state in zip(self.wf, ("err", "todo", "todo")):
            step.set(state, why if state == "err" else "", False)
        for key in ("solve", "res", "print", "export"):
            self.wf_btn[key].setEnabled(False)
        self.wf_btn["solve"].setText("Lập kế hoạch")
        self.wf_btn["fix"].setText("Xem lỗi cần sửa")
        self.wf_btn["fix"].setVisible(bool(valmod.counts(self.issues)["ERROR"]))
        for key, bt in self.wf_btn.items():
            bt.kind = "primary" if key == "fix" else ("ghost" if key in ("data", "export") else "secondary")
            bt.update()
        self.lbl_notes.setVisible(False)

    def refresh_overview(self):
        ds = self.ds
        if ds is None:
            if self.load_error:
                self._overview_unreadable()
            return
        t = ds.totals()
        self.lbl_ds_title.setText(f"{ds.name}")
        self.lbl_ds_title.setToolTip(f"Thư mục: {ds.folder}")
        self.lbl_ds_desc.setText(self.ds_desc or "")
        self.lbl_ds_desc.setVisible(False)
        self.cards["orders"].set(str(t["so_don"]), f"giao từ {t['so_kho']} kho: {', '.join(ds.depots)}")
        self.cards["weight"].set(f"{vnum(t['tong_kg'])} kg", f"xe chở được tổng {vnum(t['nang_luc_kg'], 0)} kg")
        self.cards["volume"].set(f"{vnum(t['tong_m3'], 2)} m³", f"xe chở được tổng {vnum(t['nang_luc_m3'], 0)} m³")
        self.cards["fleet"].set(f"{t['so_xe']} xe", ", ".join(f"{v.id} ({v.depot})" for v in ds.vehicles))
        km = t["kmin"]
        over = km is not None and km > t["so_xe"]
        self.cards["kmin"].set(f"{km} xe" if km is not None else "–",
                               "nhiều hơn số xe đang có" if over else "tính theo tải trọng và thể tích",
                               "err" if over else None)

        n = valmod.counts(self.issues or [])
        vstate = "err" if n["ERROR"] else ("warn" if n["WARNING"] else "ok")
        mstate = ("warn" if self.matrix.is_estimate else "ok") if self.matrix else (
            "err" if getattr(self, "matrix_error", "") else "todo")
        sstate = "ok" if self.solutions else "todo"
        self._set_step("data", "ok", f"{t['so_don']} đơn, {t['so_xe']} xe")
        self._set_step("valid", vstate, f"{n['ERROR']} lỗi, {n['WARNING']} cảnh báo")
        self._set_step("matrix", mstate, self.matrix.source_label if self.matrix else
                       ("Chưa có, cần Internet lần đầu" if getattr(self, "matrix_error", "") else "Đang lấy..."))
        self._set_step("solve", sstate, "Đã lập" if self.solutions else "Chưa lập")

        # bước 1: dữ liệu
        if n["ERROR"]:
            s1 = (f"{t['so_don']} đơn, {t['so_xe']} xe. Dữ liệu còn {n['ERROR']} lỗi phải sửa trước khi lập kế hoạch: "
                  "bấm Xem lỗi cần sửa để biết tệp, dòng và cột.")
        elif n["WARNING"]:
            s1 = (f"{t['so_don']} đơn giao tới {t['so_don']} điểm, {t['so_xe']} xe ở {t['so_kho']} kho. Dữ liệu dùng "
                  f"được, có {n['WARNING']} điểm cần lưu ý (có thể không giao hết đơn).")
        else:
            s1 = (f"{t['so_don']} đơn giao tới {t['so_don']} điểm, {t['so_xe']} xe ở {t['so_kho']} kho. "
                  "Dữ liệu đầy đủ, không có lỗi.")
        # bước 2: lập kế hoạch
        best = self._best_solution()
        if best is None:
            s2 = ("Phần mềm tự chia đơn cho từng xe và sắp thứ tự giao sao cho kịp giờ khách nhận, không chở quá tải, "
                  "dùng ít xe và ít km nhất.")
        else:
            k = kpis(ds, best)
            s2 = (f"Đã lập{(' lúc ' + self.planned_at) if self.planned_at else ''}: cần {k['so_xe']} xe, "
                  f"{vnum(k['tong_km'])} km, giao {k['don_da_giao']}/{k['so_don']} đơn"
                  + (", tất cả đúng giờ." if k["don_tre"] == 0 else f", {k['don_tre']} đơn trễ.")
                  + (f" {k['don_chua_phuc_vu']} đơn chưa xếp được, xem lý do trong kế hoạch."
                     if k["don_chua_phuc_vu"] else ""))
        if self.matrix is None and getattr(self, "matrix_error", ""):
            s2 = self.matrix_error
        # bước 3: giao việc
        s3 = ("Xem lịch trình từng xe, in phiếu giao hàng cho tài xế (mỗi xe một trang) và xuất Excel để lưu."
              if best is not None else "Mở được sau khi lập kế hoạch.")
        if self.exported_to:
            s3 += f" Đã xuất vào {self.exported_to}."
        st = ["err" if n["ERROR"] else ("warn" if n["WARNING"] else "ok"),
              "ok" if best is not None else "todo", "ok" if self.exported_to else "todo"]
        prev = True
        for step, state, msg in zip(self.wf, st, (s1, s2, s3)):
            step.set(state, msg, prev)
            prev = state in ("ok", "warn")
        # chỉ một nút chính: việc nên làm tiếp theo
        nxt = "fix" if n["ERROR"] else ("solve" if best is None else "print")
        for key, bt in self.wf_btn.items():
            want = "primary" if key == nxt else ("ghost" if key in ("data", "export") else "secondary")
            if bt.kind != want:
                bt.kind = want
                bt.update()
        self.wf_btn["fix"].setVisible(bool(n["ERROR"] or n["WARNING"]))
        self.wf_btn["fix"].setText("Xem lỗi cần sửa" if n["ERROR"] else "Xem điểm cần lưu ý")
        self.wf_btn["fix"].updateGeometry()
        self.wf_btn["solve"].setText("Lập lại" if best is not None else "Lập kế hoạch")
        self.wf_btn["solve"].setEnabled(not n["ERROR"])
        self.wf_btn["solve"].updateGeometry()
        for key in ("res", "print", "export"):
            self.wf_btn[key].setEnabled(best is not None)
        self.lbl_notes.setText("\n".join(ds.notes))
        self.lbl_notes.setVisible(bool(ds.notes))

    def _best_solution(self) -> Optional[Solution]:
        """Kế hoạch dùng ở chế độ cơ bản: ưu tiên giao được nhiều đơn nhất, rồi chi phí thấp nhất."""
        if not self.solutions or self.ds is None:
            return None
        return min(self.solutions.values(), key=lambda s: (len(s.unassigned), kpis(self.ds, s)["don_tre"],
                                                           kpis(self.ds, s)["tong_chi_phi"]))

    def _apply_mode(self, advanced: bool, first: bool = False):
        self.settings.setValue("advanced", bool(advanced))
        self.nav.set_advanced(advanced)
        for wdg in getattr(self, "_adv_widgets", []):
            wdg.setVisible(advanced)
        cur = self.nav.currentRow()
        if not advanced and cur >= 0 and PAGES[cur][4]:
            self.nav.setCurrentRow(0)
        if not first:
            self.refresh_results()
            self.toast("Đã bật chế độ nâng cao: thêm các trang chuyên sâu ở thanh bên." if advanced else
                       "Đã về chế độ cơ bản.", "info")

    def print_sheets(self, vehicles=None):
        """Mở phiếu giao hàng (mỗi xe một trang) trong trình duyệt để in."""
        sol = self._shown_solution()
        if self.ds is None or sol is None:
            QMessageBox.information(self, APP_NAME, "Chưa có kế hoạch. Hãy bấm Lập kế hoạch trước.")
            return
        out = Path(tempfile.gettempdir()) / "smartlogistics_phieu_giao_hang.html"
        out.write_text(build_sheets_html(self.ds, sol, vehicles), encoding="utf-8")
        webbrowser.open(out.as_uri())
        self.toast("Đã mở chứng từ giao hàng trong trình duyệt. Bấm In (hoặc Ctrl+P) để in.", "info")

    def _shown_solution(self) -> Optional[Solution]:
        if self.sw_adv.isChecked():
            return self.solutions.get(self.cb_sol.currentText()) or self._best_solution()
        return self._best_solution()

    # =========================================================================================== trang 2: dữ liệu
    def _tab_data(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        self.lbl_data_path = QLabel("")
        self.lbl_data_path.setObjectName("faint")
        top.addWidget(self.lbl_data_path, 1)
        b = Button("Nhập từ Excel", "secondary", "file")
        b.setToolTip("Tệp Excel có 3 sheet: depots, vehicles, orders (như data/mau_excel/Data_SmartLogistics.xlsx)")
        b.clicked.connect(self.import_excel)
        top.addWidget(b)
        b = Button("Mở thư mục để sửa", "secondary", "folder")
        b.setToolTip("Mở thư mục chứa các tệp CSV; sửa bằng Excel, lưu lại rồi bấm Tải lại")
        b.clicked.connect(self.open_in_explorer)
        top.addWidget(b)
        b = Button("Tải lại", "secondary", "refresh")
        b.setToolTip("Đọc lại các tệp CSV sau khi sửa (F5)")
        b.clicked.connect(self.reload)
        top.addWidget(b)
        lay.addLayout(top)
        lay.addSpacing(6)
        sub = QTabWidget()
        sub.setDocumentMode(True)
        self.tbl_dep, self.tbl_veh, self.tbl_ord = make_table(), make_table(), make_table()
        self.m_dep, self.m_veh, self.m_ord = (DataFrameModel(headers=COL_DEPOTS), DataFrameModel(headers=COL_VEHICLES),
                                              DataFrameModel(headers=COL_ORDERS))
        self.tbl_dep.setModel(self.m_dep)
        self.tbl_veh.setModel(self.m_veh)
        self.tbl_ord.setModel(self.m_ord)
        sub.addTab(self.tbl_ord, "Đơn hàng")
        sub.addTab(self.tbl_veh, "Xe")
        sub.addTab(self.tbl_dep, "Kho")
        self.data_tabs = sub
        sub.setToolTip("Sửa bằng Excel, giữ nguyên tên cột, lưu CSV UTF-8 rồi bấm Tải lại. "
                       "Quy ước từng cột: docs/DATA_GUIDE.md")
        lay.addWidget(sub, 1)
        return w

    def refresh_data_tables(self):
        f = self._data_folder()
        self.lbl_data_path.setText(f"Thư mục: {f}")
        for k, (name, model, table) in enumerate((("orders", self.m_ord, self.tbl_ord),
                                                  ("vehicles", self.m_veh, self.tbl_veh),
                                                  ("depots", self.m_dep, self.tbl_dep))):
            try:
                df = pd.read_csv(f / f"{name}.csv", encoding="utf-8-sig", dtype=str).fillna("")
            except Exception as exc:  # noqa: BLE001
                df = pd.DataFrame({"Lỗi": [str(exc)]})
            model.set_df(df)
            fit_columns(table)
            self.data_tabs.setTabText(k, f"{['Đơn hàng', 'Xe', 'Kho'][k]}  {len(df)}")

    # =========================================================================================== trang 3: kiểm tra
    def _tab_validate(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        b = Button("Kiểm tra lại", "primary", "check")
        b.clicked.connect(self.run_validation)
        top.addWidget(b)
        b2 = Button("Lưu báo cáo...", "secondary", "save")
        b2.setToolTip("Lưu validation_report.csv")
        b2.clicked.connect(self.save_validation)
        top.addWidget(b2)
        top.addStretch(1)
        lay.addLayout(top)
        self.lbl_val = QLabel("Chưa kiểm tra")
        self.lbl_val.setWordWrap(True)
        self.lbl_val.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.lbl_val.setToolTip("ERROR: dữ liệu sai, phải sửa trước khi lập kế hoạch. WARNING: hợp lệ nhưng có thể không "
                                "giao hết. INFO: không cần sửa. Chương trình kiểm tra: validate_data.py của TV1.")
        lay.addWidget(self.lbl_val)
        self.tbl_val = make_table()
        self.m_val = DataFrameModel(row_color=lambda r: LEVEL_COLOR.get(r.get("Mức", ""), None))
        self.tbl_val.setModel(self.m_val)
        self.fit_val = FitColumns(self.tbl_val, {"Nội dung": 6, "Cách xử lý": 5}, shrink={"Mã": 90, "Cột": 100})
        lay.addWidget(self.tbl_val, 1)
        lay.addStretch(0)
        return w

    def run_validation(self, silent=False):
        folder = self._data_folder()
        if folder is None:
            self._need_ds()
            return
        try:
            self.issues = valmod.validate_folder(folder, self._last_load[1])
        except Exception as exc:  # noqa: BLE001 - tệp hỏng tới mức chương trình kiểm tra cũng không đọc được
            self.issues = []
            self.load_error = self.load_error or f"{type(exc).__name__}: {exc}"
        df = pd.DataFrame([{"Mức": i.level, "Tệp": i.file, "Dòng": i.line, "Cột": i.column, "Mã": i.code,
                            "Nội dung": valmod.readable(i.message), "Cách xử lý": issue_advice(i.code, i.column)} for i in self.issues],
                          columns=["Mức", "Tệp", "Dòng", "Cột", "Mã", "Nội dung", "Cách xử lý"])
        self.m_val.set_df(df)
        self.tbl_val.setVisible(len(df) > 0)
        self.fit_val.apply()
        n = valmod.counts(self.issues)
        if n["ERROR"]:
            self.lbl_val.setText(f"Có {n['ERROR']} lỗi phải sửa trước khi lập kế hoạch, kèm {n['WARNING']} cảnh báo "
                                 f"và {n['INFO']} ghi chú. Các dòng tô đỏ bên dưới cho biết tệp, dòng và cột cần sửa.")
            repolish(self.lbl_val, "err")
        elif self.ds is None:
            self.lbl_val.setText(f"Không đọc được dữ liệu: {self.load_error}")
            repolish(self.lbl_val, "err")
        elif n["WARNING"]:
            self.lbl_val.setText(f"Dữ liệu hợp lệ nhưng có {n['WARNING']} cảnh báo: có thể không giao hết đơn. "
                                 f"Ghi chú: {n['INFO']}.")
            repolish(self.lbl_val, "warn")
        else:
            self.lbl_val.setText(f"Dữ liệu hợp lệ, không có lỗi hay cảnh báo. Ghi chú: {n['INFO']}.")
            repolish(self.lbl_val, "ok")
        self.refresh_overview()
        if not silent:
            self.statusBar().showMessage("Đã kiểm tra dữ liệu", 5000)

    def save_validation(self):
        if not self.issues and not self._need_ds():
            return
        p, _ = QFileDialog.getSaveFileName(self, "Lưu báo cáo kiểm tra", str(self._data_folder() / "validation_report.csv"),
                                           "CSV (*.csv)")
        if p:
            valmod.save_report(self.issues, p)
            self.toast(f"Đã lưu {p}")

    # =========================================================================================== trang 4: ma trận
    def _tab_matrix(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        box = QGroupBox("Nguồn khoảng cách và thời gian")
        g = QGridLayout(box)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        self.rb_osrm = QRadioButton("Đường thực OSRM (cần Internet)")
        self.rb_osrm.setToolTip("Quãng đường và thời gian theo mạng đường thật, dữ liệu © OpenStreetMap contributors. "
                                "Lấy xong được lưu vào thư mục dữ liệu, lần sau không cần mạng.")
        self.rb_file = QRadioButton("Tệp travel_matrix.csv đường thực có sẵn")
        self.rb_file.setToolTip("Định dạng của TV4; tệp ước lượng đường chim bay không được chấp nhận")
        self.rb_osrm.setChecked(True)
        grp = QButtonGroup(self)
        for rb in (self.rb_osrm, self.rb_file):
            grp.addButton(rb)
        g.addWidget(self.rb_osrm, 2, 0, 1, 5)
        lab = QLabel("Máy chủ OSRM")
        lab.setObjectName("muted")
        g.addWidget(lab, 3, 1)
        self.ed_osrm = QLineEdit(self.settings.value("osrm_url", OSRM_URL))
        g.addWidget(self.ed_osrm, 3, 2, 1, 3)
        g.addWidget(self.rb_file, 4, 0, 1, 5)
        lab = QLabel("Tệp")
        lab.setObjectName("muted")
        g.addWidget(lab, 5, 1)
        self.ed_mfile = QLineEdit()
        self.ed_mfile.setPlaceholderText("Đường dẫn tới travel_matrix.csv")
        g.addWidget(self.ed_mfile, 5, 2, 1, 2)
        bb = Button("Chọn tệp...", "secondary", "file", small=True)
        bb.clicked.connect(self._pick_matrix_file)
        g.addWidget(bb, 5, 4)
        g.setColumnMinimumWidth(0, 18)
        g.setColumnStretch(3, 1)
        lay.addWidget(box)
        row = QHBoxLayout()
        b = Button("Tạo ma trận", "primary", "matrix")
        b.clicked.connect(self.build_matrix)
        row.addWidget(b)
        b2 = Button("Lưu vào thư mục dữ liệu", "secondary", "save")
        b2.clicked.connect(self.save_matrix)
        row.addWidget(b2)
        row.addStretch(1)
        self.seg_mview = Segmented(["Khoảng cách (km)", "Thời gian (phút)"])
        self.seg_mview.changed.connect(lambda _=None: self.refresh_matrix_table())
        row.addWidget(self.seg_mview)
        lay.addLayout(row)
        self.lbl_matrix = QLabel("Chưa có ma trận")
        self.lbl_matrix.setWordWrap(True)
        self.lbl_matrix.setObjectName("note")
        self.lbl_matrix.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(self.lbl_matrix)
        self.tbl_mx = make_table(stretch_last=False)
        self.m_mx = DataFrameModel()
        self.tbl_mx.setModel(self.m_mx)
        lay.addWidget(self.tbl_mx, 1)
        return w

    def _pick_matrix_file(self):
        start = str(self.ds.folder) if self.ds else str(app_root())
        p, _ = QFileDialog.getOpenFileName(self, "Chọn travel_matrix.csv", start, "CSV (*.csv)")
        if p:
            self.ed_mfile.setText(p)
            self.rb_file.setChecked(True)

    def build_matrix(self, auto=False):
        if not self._need_ds() or self._is_busy():
            return
        ds = self.ds
        if self.rb_file.isChecked():
            fn, args, label = _load_road_file, (self.ed_mfile.text().strip(), ds), "Đang nạp ma trận..."
            if not args[0]:
                QMessageBox.warning(self, APP_NAME, "Chưa chọn tệp travel_matrix.csv")
                return
        else:
            self.settings.setValue("osrm_url", self.ed_osrm.text().strip())
            fn, args, label = mxmod.build_osrm, (ds, self.ed_osrm.text().strip()), "Đang lấy quãng đường thực từ OSRM..."
        self._start(label)
        wk = Worker(fn, *args)
        wk.signals.done.connect(self._matrix_done)
        wk.signals.failed.connect(lambda e: self._failed("Không tạo được ma trận", e))
        self._run_job(wk)

    def _fetch_road_matrix(self):
        """Bộ dữ liệu chưa có quãng đường thực: lấy từ OSRM (cần Internet) và lưu vào thư mục dữ liệu."""
        if self.ds is None or self.matrix is not None or self.busy:
            return
        ds = self.ds
        self._start(f"Đang lấy quãng đường thực từ OSRM cho {len(ds.location_ids())} địa điểm...")
        wk = Worker(mxmod.road_matrix, ds, self.ed_osrm.text().strip())
        wk.signals.done.connect(self._matrix_done)
        wk.signals.failed.connect(self._road_failed)
        self._run_job(wk)

    def _road_failed(self, err):
        self._stop()
        self.matrix = None
        self.matrix_error = ((self._moved_note or "Chưa có quãng đường thực: cần Internet ở lần mở đầu tiên của bộ dữ "
                              "liệu này.") + " Kết nối mạng rồi bấm Tải lại (F5), hoặc nạp tệp travel_matrix.csv ở "
                             "trang Quãng đường.")
        self._log(f"Không lấy được quãng đường thực: {err}")
        self.refresh_matrix_table()
        self.refresh_overview()
        self.toast(self.matrix_error, "err")

    def _matrix_done(self, m):
        self._stop()
        self.matrix_error = ""
        self._had_solutions = bool(self.solutions)
        if self.ds is not None and m.source == "osrm" and mxmod.saved_road_matrix(self.ds) is None:
            try:
                m.save(self.ds.folder, self.ds)
            except OSError:
                pass
        self.matrix = m
        self.solutions = {}
        self.refresh_matrix_table()
        self.refresh_results()
        self.refresh_overview()
        self.statusBar().showMessage(f"Ma trận: {m.source_label}", 8000)
        had = bool(getattr(self, "_had_solutions", False))
        moved, self._moved_note = self._moved_note, ""
        self.toast((moved.replace("nên phải lấy lại quãng đường", "nên ứng dụng đã lấy lại quãng đường từ OSRM")
                    if moved and m.source == "osrm" else f"Đã có quãng đường: {m.source_label}.")
                   + (" Các kết quả cũ đã được xóa vì quãng đường thay đổi." if had else ""))

    def refresh_matrix_table(self):
        m = self.matrix
        if m is None:
            self.lbl_matrix.setText(getattr(self, "matrix_error", "") or
                                    "Chưa có quãng đường thực. Chọn nguồn ở trên rồi bấm Tạo ma trận.")
            repolish(self.lbl_matrix, "note")
            self.m_mx.set_df(pd.DataFrame())
            return
        df = m.km_table() if self.seg_mview.index() == 0 else m.min_table()
        df = df.reset_index().rename(columns={"index": "Từ \\ Đến"})
        self.m_mx.set_df(df)
        self.tbl_mx.resizeColumnsToContents()
        txt = (f"Nguồn: <b>{m.source_label}</b>. {len(m.ids)} địa điểm, "
               f"{len(m.ids) * (len(m.ids) - 1)} cặp đi và đến, quãng đường theo mạng đường"
               + (f", lấy ngày {'/'.join(reversed(str(m.meta['created_utc'])[:10].split('-')))}"
                  if m.meta.get("created_utc") else "")
               + ". Thời gian là thời gian chạy theo hồ sơ ô tô, chưa tính ùn tắc. "
               "Dữ liệu bản đồ © OpenStreetMap contributors.")
        self.lbl_matrix.setText(txt)
        repolish(self.lbl_matrix, "warn" if m.is_estimate else "ok")

    def save_matrix(self):
        if self.matrix is None or not self._need_ds():
            QMessageBox.information(self, APP_NAME, "Chưa có ma trận để lưu.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu ma trận", str(self.ds.folder))
        if folder:
            p = self.matrix.save(folder, self.ds)
            self.toast(f"Đã lưu {p}")

    # =========================================================================================== trang 5: tối ưu
    def _tab_optimize(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lab = QLabel("Phương pháp")
        lab.setObjectName("h3")
        lay.addWidget(lab)
        mrow = QHBoxLayout()
        mrow.setSpacing(14)
        c1 = ChoiceCard("First-Fit", "Phương án cơ sở để so sánh, không xét khung giờ.")
        c1.setToolTip("Phân đơn theo kho hợp lệ gần nhất, chọn xe đầu tiên còn đủ tải trọng và thể tích, "
                      "sắp tuyến theo láng giềng gần nhất.")
        c2 = ChoiceCard("ILS", "Tối ưu đầy đủ ràng buộc: tải, thể tích, khung giờ, chi phí.")
        c2.setToolTip("Đa kho, kho phục vụ, tải trọng, thể tích, khung giờ, giờ hết ca, chi phí cố định và theo "
                      "km. Đơn không phục vụ được ghi kèm lý do.")
        self.ck_ff, self.ck_or = c1.check, c2.check
        self.ck_ff.setChecked(True)
        self.ck_or.setChecked(True)
        if not (ils_available() or ortools_available()):
            self.ck_or.setChecked(False)
            self.ck_or.setEnabled(False)
            c2.desc.setText(c2.desc.text() + " Chưa cài thư viện pyvrp.")
        mrow.addWidget(c1, 1)
        mrow.addWidget(c2, 1)
        lay.addLayout(mrow)
        # ứng dụng lập kế hoạch bằng ILS (OR-Tools dự phòng); First-Fit chỉ dùng khi máy chưa cài cả hai
        self.ck_ff.setChecked(not (ils_available() or ortools_available()))
        for wdg in (lab, c1, c2):
            wdg.hide()
        cols = QHBoxLayout()
        cols.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(0)

        box2 = QGroupBox("Tham số bộ giải")
        f = QFormLayout(box2)
        f.setHorizontalSpacing(12)
        f.setVerticalSpacing(10)
        self.cb_solver = QComboBox()
        self.cb_solver.addItem("ILS (khuyến nghị)", "ils")
        if ortools_available():
            self.cb_solver.addItem("OR-Tools (đối chứng)", "or")
        self.cb_solver.setToolTip("ILS xáo trộn nhẹ kế hoạch rồi sửa lại, lặp rất nhiều lần và giữ kế hoạch tốt nhất. Khi máy chưa cài pyvrp, ứng dụng tự "
                                  "chuyển sang OR-Tools.")
        f.addRow("Bộ giải", self.cb_solver)
        self.sp_tl = QSpinBox()
        self.sp_tl.setRange(1, 3600)
        self.sp_tl.setValue(int(self.settings.value("time_limit", 10)))
        self.sp_tl.setSuffix(" giây")
        self.ck_tl_auto = QCheckBox("Tự chọn theo số đơn")
        self.ck_tl_auto.setToolTip("10 giây cho bộ dưới 25 đơn, 30 giây từ 25 đơn, 2 phút từ 100 đơn. Thực nghiệm "
                                   "cho thấy bộ lớn cần thêm thời gian để giảm chi phí; bộ nhỏ chạy lâu hơn không "
                                   "cho kết quả tốt hơn.")
        self.ck_tl_auto.setChecked(self.settings.value("time_limit_auto", True, type=bool))
        self.ck_tl_auto.toggled.connect(self._sync_time_limit)
        tlrow = QHBoxLayout()
        tlrow.setSpacing(10)
        tlrow.addWidget(self.sp_tl)
        tlrow.addWidget(self.ck_tl_auto)
        tlrow.addStretch(1)
        f.addRow("Giới hạn thời gian giải", tlrow)
        self.cb_first = QComboBox()
        self.cb_first.addItems(list(FIRST_SOLUTIONS))
        f.addRow("Chiến lược nghiệm ban đầu", self.cb_first)
        self.cb_meta = QComboBox()
        self.cb_meta.addItems(list(METAHEURISTICS))
        f.addRow("Cải thiện nghiệm", self.cb_meta)
        self._or_rows = [w_ for c_ in (self.cb_first, self.cb_meta) for w_ in (c_, f.labelForField(c_))]
        self.cb_solver.currentIndexChanged.connect(self._sync_solver)
        self._sync_solver()
        left.addWidget(box2)
        cols.addLayout(left, 1)

        box3 = QGroupBox("Thử độ nhạy chi phí")
        f3 = QFormLayout(box3)
        f3.setHorizontalSpacing(12)
        f3.setVerticalSpacing(10)
        self.ck_override = QCheckBox("Ghi đè chi phí cho mọi xe")
        self.ck_override.setToolTip("Chỉ áp dụng cho lần chạy này, không sửa dữ liệu gốc. "
                                    "Tên phương án sẽ kèm giá trị F và c.")
        f3.addRow(self.ck_override)
        self.sp_fixed = QSpinBox()
        self.sp_fixed.setRange(0, 99_999_999)
        self.sp_fixed.setSingleStep(100_000)
        self.sp_fixed.setValue(800_000)
        self.sp_fixed.setSuffix(" VND/xe/ca")
        f3.addRow("Chi phí cố định F", self.sp_fixed)
        self.sp_ckm = QSpinBox()
        self.sp_ckm.setRange(0, 1_000_000)
        self.sp_ckm.setSingleStep(1000)
        self.sp_ckm.setValue(12_000)
        self.sp_ckm.setSuffix(" VND/km")
        f3.addRow("Chi phí theo km c", self.sp_ckm)
        for wd in (self.sp_fixed, self.sp_ckm):
            wd.setEnabled(False)
            wd.setLocale(QLocale(QLocale.Vietnamese, QLocale.Vietnam))
            wd.setGroupSeparatorShown(True)
        self.ck_override.toggled.connect(lambda on: (self.sp_fixed.setEnabled(on), self.sp_ckm.setEnabled(on)))
        rc = QVBoxLayout()
        rc.addWidget(box3)
        rc.addStretch(1)
        cols.addLayout(rc, 1)
        lay.addLayout(cols)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.btn_solve = Button("Lập kế hoạch", "primary", "play")
        self.btn_solve.clicked.connect(self.run_solve)
        row.addWidget(self.btn_solve)
        self.progress = ProgressLine()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        row.addWidget(self.progress, 1)
        lay.addLayout(row)
        lab = QLabel("Nhật ký chạy")
        lab.setObjectName("h3")
        lay.addWidget(lab)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setObjectName("log")
        self.txt_log.setReadOnly(True)
        self.txt_log.setMinimumHeight(160)
        self.txt_log.setPlaceholderText("Nhật ký xuất hiện ở đây khi lập kế hoạch.")
        lay.addWidget(self.txt_log, 1)
        return w

    def _log(self, s: str):
        self.txt_log.appendPlainText(s)

    def road_factor(self) -> float:
        return float(self.cb_road.currentData() or 1.0)

    def _road_changed(self, *_):
        """Đổi tình trạng đường thì kế hoạch cũ không còn khớp: nhắc lập lại, chưa xóa kế hoạch đang xem."""
        if self.solutions and self.road_factor() != self._plan_factor:
            self.toast("Đã đổi tình trạng đường. Bấm Lập lại để tính kế hoạch mới.", "info")

    def _sync_solver(self, *_):
        """Hai lựa chọn tìm kiếm chỉ có ở OR-Tools nên ẩn đi khi dùng ILS."""
        for w_ in self._or_rows:
            w_.setVisible(self.cb_solver.currentData() == "or")

    def _sync_time_limit(self, *_):
        """Chế độ tự chọn: đặt giới hạn thời gian giải theo số đơn của bộ dữ liệu đang mở."""
        auto = self.ck_tl_auto.isChecked()
        self.settings.setValue("time_limit_auto", auto)
        self.sp_tl.setEnabled(not auto)
        if auto:
            n = len(self.ds.orders) if self.ds is not None else 0
            self.sp_tl.setValue(recommended_time_limit(n))
        else:
            self.sp_tl.setValue(int(self.settings.value("time_limit", self.sp_tl.value())))

    def run_solve(self):
        if not self._need_ds() or self._is_busy():
            return
        if self.issues is None or not hasattr(self, "_validated_for") or self._validated_for != str(self.ds.folder):
            self.run_validation(silent=True)
            self._validated_for = str(self.ds.folder)
        if valmod.counts(self.issues)["ERROR"]:
            QMessageBox.warning(self, APP_NAME, f"Dữ liệu còn {valmod.counts(self.issues)['ERROR']} lỗi nên chưa lập "
                                                "được kế hoạch. Trang Kiểm tra dữ liệu cho biết tệp, dòng và cột "
                                                "cần sửa. Sửa bằng Excel, lưu lại rồi bấm Tải lại (F5).")
            self.tabs.setCurrentIndex(2)
            return
        if self.matrix is None:
            QMessageBox.information(self, APP_NAME, getattr(self, "matrix_error", "") or
                                    "Chưa có quãng đường thực giữa các điểm. Kết nối Internet rồi bấm Tải lại (F5), "
                                    "hoặc nạp tệp ở trang Quãng đường (bật Chế độ nâng cao).")
            self.tabs.setCurrentIndex(3)
            return
        try:
            self.matrix.check_covers(self.ds)
        except mxmod.MatrixMismatch as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            self.tabs.setCurrentIndex(3)
            return
        methods = [self.cb_solver.currentData()] if ils_available() or ortools_available() else ["ff"]
        ds = self.ds
        if self.ck_override.isChecked():
            F, c = float(self.sp_fixed.value()), float(self.sp_ckm.value())
            ds = dataclasses.replace(ds, vehicles=[dataclasses.replace(v, fixed_cost=F, cost_km=c) for v in ds.vehicles])
        self._sync_time_limit()
        if not self.ck_tl_auto.isChecked():
            self.settings.setValue("time_limit", self.sp_tl.value())
        params = dict(time_limit_s=self.sp_tl.value(), first_solution=FIRST_SOLUTIONS[self.cb_first.currentText()],
                      metaheuristic=METAHEURISTICS[self.cb_meta.currentText()])
        factor = self.road_factor()
        mx = self.matrix if factor == 1.0 else self.matrix.scaled(factor)
        self._next_factor = factor
        tag = ""
        if self.ck_override.isChecked():
            tag = f" [F={vnum(self.sp_fixed.value(), 0)}, c={vnum(self.sp_ckm.value(), 0)}]"

        def job(log):
            out = []
            if "ff" in methods:
                log("First-Fit: đang phân xe...")
                s = solve_first_fit(ds, mx)
                s.method += tag
                out.append(s)
                log(f"First-Fit: {len(s.routes)} xe, {len(s.unassigned)} đơn chưa phục vụ")
            if "ils" in methods or "or" in methods:
                if "or" in methods:
                    s = solve_ortools(ds, mx, log=log, **params)
                else:
                    s = solve_plan(ds, mx, params["time_limit_s"], log=log)
                name = s.method
                s.method += tag
                out.append(s)
                log(f"{name}: {len(s.routes)} xe, {len(s.unassigned)} đơn chưa phục vụ")
            return out

        self.txt_log.clear()
        self._log(f"Bộ dữ liệu: {ds.name}; ma trận: {mx.source_label}")
        if factor != 1.0:
            self._log(f"Thời gian chạy xe: nhân {vnum(factor, 1)} so với OSRM")
        self._start("Đang lập kế hoạch...")
        wk = Worker(job, with_log=True)
        wk.signals.log.connect(self._log)
        wk.signals.done.connect(self._solve_done)
        wk.signals.failed.connect(lambda e: self._failed("Lỗi khi lập kế hoạch", e))
        self._run_job(wk)

    def _solve_done(self, sols: List[Solution]):
        self._stop()
        self.geos = {}
        if self._next_factor != self._plan_factor:
            self.solutions.clear()      # kế hoạch theo thời gian khác nhau không so chi phí với nhau được
            self._plan_factor = self._next_factor
        for s in sols:
            self.solutions[s.method] = s
            bad = [c for c in verify(self.ds, s) if not c.ok]
            self._log(f"Tự kiểm tra {s.method}: {'ĐẠT' if not bad else f'{len(bad)} mục KHÔNG ĐẠT'}")
        self.refresh_results()
        self.refresh_map()
        self.refresh_stats()
        import datetime as _dt
        self.planned_at = _dt.datetime.now().strftime("%H:%M")
        self.refresh_overview()
        self.tabs.setCurrentIndex(RESULT_PAGE)
        best = self._best_solution()
        if best is not None:
            k = kpis(self.ds, best)
            self.toast(f"Đã lập kế hoạch: cần {k['so_xe']} xe, giao {k['don_da_giao']}/{k['so_don']} đơn"
                       + (", tất cả đúng giờ." if k["don_tre"] == 0 else f", {k['don_tre']} đơn trễ."),
                       "ok" if not best.unassigned and k["don_tre"] == 0 else "warn")

    # =========================================================================================== trang 8: thống kê
    def _tab_stats(self):
        self.stats_stack = QStackedWidget()
        b = Button("Lập kế hoạch", "primary", "play")
        b.clicked.connect(self.run_solve)
        self.stats_stack.addWidget(EmptyState("stats", "Chưa có phương án để so sánh",
                                              "Lập kế hoạch với First-Fit và ILS để so sánh số xe, quãng đường, "
                                              "chi phí và mức sử dụng tải trọng.", b))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("Bảng chỉ số")
        lab.setObjectName("h3")
        ll.addWidget(lab)
        self.tbl_kpi = make_table()
        self.m_kpi = DataFrameModel()
        self.tbl_kpi.setModel(self.m_kpi)
        ll.addWidget(self.tbl_kpi, 1)
        bclr = Button("Xóa các kết quả đã chạy", "ghost", "trash", small=True)
        bclr.clicked.connect(self.clear_solutions)
        ll.addWidget(bclr, 0, Qt.AlignLeft)
        split.addWidget(left)
        try:
            from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
            self.fig = Figure(figsize=(6, 6), dpi=100, facecolor=C["sheet"])
            self.canvas = FigureCanvasQTAgg(self.fig)
            self.canvas.setStyleSheet(f"background:{C['sheet']};")
            split.addWidget(self.canvas)
        except Exception:  # noqa: BLE001
            self.fig = None
            split.addWidget(QLabel("Cần thư viện matplotlib để vẽ biểu đồ."))
        split.setSizes([520, 760])
        lay.addWidget(split, 1)
        self.stats_stack.addWidget(w)

        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(12)
        self.seg_stats = Segmented(["Phương án đang mở", "Thực nghiệm mọi bộ dữ liệu"])
        pv.addWidget(self.seg_stats, 0, Qt.AlignLeft)
        outer = QStackedWidget()
        outer.addWidget(self.stats_stack)
        outer.addWidget(self._bench_view())
        self.seg_stats.changed.connect(lambda i: (outer.setCurrentIndex(i), fade_in(outer.currentWidget(), 150)))
        pv.addWidget(outer, 1)
        return page

    def _bench_view(self):
        """Chạy First-Fit và ILS trên dữ liệu gốc và S01–S05, cùng ma trận cho mỗi bộ, kiểm tra lại từng kết quả."""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.seg_road = Segmented(["Quãng đường đã lưu", "Lấy lại từ OSRM"])
        self.seg_road.setToolTip("Quãng đường đã lưu: quãng đường thực OSRM trong thư mục từng bộ dữ liệu (như báo "
                                 "cáo), không cần mạng.\nLấy lại từ OSRM: tải lại quãng đường thực cho mọi bộ (cần "
                                 "Internet) và ghi đè bản đã lưu.")
        row.addWidget(self.seg_road)
        self.btn_bench = Button("Chạy thực nghiệm", "primary", "play")
        self.btn_bench.setToolTip("Chạy cả hai phương pháp trên dữ liệu gốc và 5 kịch bản S01–S05. Thời gian tính "
                                  "ILS cho mỗi bộ lấy theo trang Thuật toán.")
        self.btn_bench.clicked.connect(self.run_bench)
        row.addWidget(self.btn_bench)
        self.bench_progress = ProgressLine()
        row.addWidget(self.bench_progress, 1)
        bsave = Button("Lưu bảng CSV", "secondary", "save")
        bsave.clicked.connect(self.save_bench)
        row.addWidget(bsave)
        v.addLayout(row)
        self.lbl_bench = QLabel("Mỗi bộ dữ liệu dùng chung một ma trận cho cả hai phương pháp; mọi kết quả được kiểm "
                                "tra lại độc lập với dữ liệu gốc.")
        self.lbl_bench.setObjectName("note")
        self.lbl_bench.setWordWrap(True)
        self.lbl_bench.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        v.addWidget(self.lbl_bench)
        self.tbl_bench = make_table()
        self.m_bench = DataFrameModel()
        self.tbl_bench.setModel(self.m_bench)
        v.addWidget(self.tbl_bench, 1)
        self.bench_df = None
        return w

    def run_bench(self):
        if self.busy:
            self.toast("Đang xử lý tác vụ khác, vui lòng chờ.", "info")
            return
        sets = [(n.split(" - ")[0].replace(" (10 đơn)", ""), f) for n, f, _d in datasets.builtin_datasets()]
        tl = None if self.ck_tl_auto.isChecked() else self.sp_tl.value()
        self.busy = True
        self.btn_bench.set_busy(True, "Đang chạy")
        self.btn_bench.setEnabled(False)
        self.seg_road.setEnabled(False)
        self.bench_progress.setRange(0, 0)
        self.lbl_bench.setText(f"Đang chạy {len(sets)} bộ dữ liệu, thời gian tính mỗi bộ "
                               + ("tự chọn theo số đơn..." if tl is None else f"tối đa {tl} giây..."))
        repolish(self.lbl_bench, "note")
        from ..benchmark import run_benchmark
        road = "osrm" if self.seg_road.index() == 1 else "saved"
        self._bench_road = road
        wk = Worker(run_benchmark, sets, tl, with_log=True, road=road)
        wk.signals.log.connect(lambda m: self.lbl_bench.setText("Đang chạy: " + m) if not m.startswith(" ") else None)
        wk.signals.done.connect(self._bench_done)
        wk.signals.failed.connect(lambda e: (self._bench_end(), self._failed(
            "Chưa chạy xong thực nghiệm", e.replace("RuntimeError: ", ""))))
        self._run_job(wk)

    def _bench_end(self):
        self.busy = False
        self.btn_bench.set_busy(False, "Chạy lại thực nghiệm")
        self.btn_bench.setEnabled(True)
        self.seg_road.setEnabled(True)
        self.bench_progress.setRange(0, 1)
        self.bench_progress.setValue(0)

    def _bench_done(self, df):
        from ..benchmark import pretty
        self._bench_end()
        self.bench_df = df
        show = pretty(df).copy()
        for col, nd in (("Quãng đường (km)", 1), ("Tỉ lệ phục vụ (%)", 1), ("Đúng hạn (%)", 1),
                        ("Sử dụng tải (%)", 1), ("Sử dụng thể tích (%)", 1), ("Thời gian giải (s)", 1)):
            show[col] = [vnum(x, nd) for x in show[col]]
        show["Tổng chi phí (VND)"] = [vnum(x, 0) for x in show["Tổng chi phí (VND)"]]
        drop = ["Nguồn ma trận"]
        if getattr(self, "_bench_road", "saved") == "osrm":
            show["Hệ số đường vòng"] = [vnum(x, 2) for x in show["Hệ số đường vòng"]]
            show["Tốc độ TB (km/h)"] = [vnum(x, 1) for x in show["Tốc độ TB (km/h)"]]
        else:
            drop += [c for c in ("Hệ số đường vòng", "Tốc độ TB (km/h)") if c in show]
        self.m_bench.set_df(show.drop(columns=drop))
        fit_columns(self.tbl_bench, 220)
        ok = int((df["kiem_tra"] == "Đạt").sum())
        orr = df[~df["phuong_phap"].str.startswith("First-Fit")]
        ff = df[df["phuong_phap"].str.startswith("First-Fit")].set_index("bo_du_lieu")
        saving = [(1 - r.tong_km / ff.loc[r.bo_du_lieu, "tong_km"]) * 100 for r in orr.itertuples()
                  if r.bo_du_lieu in ff.index and ff.loc[r.bo_du_lieu, "tong_km"]]
        msg = f"Xong {df['bo_du_lieu'].nunique()} bộ dữ liệu: {ok}/{len(df)} kết quả đạt mọi điều kiện."
        if getattr(self, "_bench_road", "saved") == "osrm" and "he_so_duong_vong" in df:
            hs = df.drop_duplicates("bo_du_lieu")
            msg += (f" Đường thực: hệ số đường vòng {vnum(hs['he_so_duong_vong'].min(), 2)}–"
                    f"{vnum(hs['he_so_duong_vong'].max(), 2)}, tốc độ trung bình {vnum(hs['toc_do_tb_kmh'].min(), 0)}–"
                    f"{vnum(hs['toc_do_tb_kmh'].max(), 0)} km/h (báo cáo giả định 1,35 và 25 km/h).")
        if saving:
            msg += (f" ILS đi ít hơn First-Fit từ {vnum(min(saving), 0)}% đến {vnum(max(saving), 0)}% quãng "
                    "đường.")
        self.lbl_bench.setText(msg)
        repolish(self.lbl_bench, "ok")
        self.toast("Đã chạy xong thực nghiệm.")

    def save_bench(self):
        if self.bench_df is None:
            QMessageBox.information(self, APP_NAME, "Chưa có kết quả thực nghiệm. Hãy bấm Chạy thực nghiệm trước.")
            return
        p, _ = QFileDialog.getSaveFileName(self, "Lưu bảng thực nghiệm", "thuc_nghiem_smart_logistics.csv",
                                           "CSV (*.csv)")
        if p:
            self.bench_df.to_csv(p, index=False, encoding="utf-8-sig")
            self.toast(f"Đã lưu {p}")

    def _mpl_style(self):
        import matplotlib
        from matplotlib import font_manager
        if not getattr(self, "_mpl_ready", False):
            for f in (app_root() / "assets" / "fonts").glob("*.ttf"):
                try:
                    font_manager.fontManager.addfont(str(f))
                except Exception:  # noqa: BLE001
                    pass
            self._mpl_ready = True
        fams = {f.name for f in font_manager.fontManager.ttflist}
        matplotlib.rcParams.update({
            "font.family": "Be Vietnam Pro" if "Be Vietnam Pro" in fams else "DejaVu Sans",
            "font.size": 9, "axes.edgecolor": C["line_strong"], "axes.labelcolor": C["ink2"],
            "xtick.color": C["ink2"], "ytick.color": C["ink2"], "axes.titlesize": 10.5, "axes.titleweight": "semibold",
            "axes.titlecolor": C["ink"], "axes.titlelocation": "left", "axes.titlepad": 12,
            "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
            "grid.color": "#E3E9E6", "grid.linewidth": 0.8, "legend.frameon": False, "axes.facecolor": C["sheet"]})

    def refresh_stats(self):
        if self.ds is None or not self.solutions:
            self.stats_stack.setCurrentIndex(0)
            self.m_kpi.set_df(pd.DataFrame())
            return
        self.stats_stack.setCurrentIndex(1)
        sols = list(self.solutions.values())
        df = kpi_df(self.ds, sols).rename(columns={"chi_so": "Chỉ số"})
        km = self.ds.totals()["kmin"]
        df.loc[len(df)] = ["Cận dưới số xe K_min"] + [str(km)] * len(sols)
        self.m_kpi.set_df(df)
        fit_columns(self.tbl_kpi)
        if self.fig is None:
            return
        self._mpl_style()
        self.fig.clear()
        ax1 = self.fig.add_subplot(2, 1, 1)
        ax2 = self.fig.add_subplot(2, 1, 2)
        vids = [v.id for v in self.ds.vehicles]
        width = 0.78 / max(1, len(sols))
        cmap = [C["ink3"], C["accent"], "#2563A8", "#DD8A12", "#7A5AB5", "#D1495B"]
        for k, s in enumerate(sols):
            used = {r.vehicle: r for r in s.routes}
            vals = [(used[v].load_kg / used[v].cap_kg * 100) if v in used else 0 for v in vids]
            xs = [i + (k - (len(sols) - 1) / 2) * width for i in range(len(vids))]
            ax1.bar(xs, vals, width=width * 0.9, label=s.method, color=cmap[k % len(cmap)], zorder=3)
        ax1.axhline(100, color=C["err"], lw=1, ls=(0, (4, 3)), zorder=4)
        ax1.set_xticks(range(len(vids)))
        ax1.set_xticklabels(vids)
        ax1.set_ylabel("% tải trọng")
        ax1.set_title("Mức sử dụng tải trọng theo xe")
        ax1.legend(fontsize=8, loc="upper right", ncol=len(sols))
        names = [s.method for s in sols]
        fixed = [kpis(self.ds, s)["chi_phi_co_dinh"] / 1e6 for s in sols]
        var = [kpis(self.ds, s)["chi_phi_bien_doi"] / 1e6 for s in sols]
        ax2.bar(names, fixed, label="Chi phí cố định", color=C["primary"], width=0.5, zorder=3)
        ax2.bar(names, var, bottom=fixed, label="Chi phí theo km", color=C["accent"], width=0.5, zorder=3)
        for i, (a, b) in enumerate(zip(fixed, var)):
            ax2.text(i, a + b, vn(a + b, "{:,.2f}") + " tr", ha="center", va="bottom", fontsize=9, color=C["ink"])
        ax2.set_ylabel("Triệu đồng")
        ax2.set_title("Cơ cấu tổng chi phí")
        ax2.legend(fontsize=8, loc="upper right")
        ax2.margins(y=0.18)
        ax2.tick_params(axis="x", labelsize=8.5)
        self.fig.tight_layout(pad=1.6, h_pad=2.4)
        self.canvas.draw_idle()

    def clear_solutions(self):
        self.solutions = {}
        self.exported_to = ""
        self.refresh_results()
        self.refresh_stats()
        self.refresh_map()
        self.refresh_overview()

    # =========================================================================================== dữ liệu: mở, nạp
    def _fill_dataset_combo(self):
        self.cb_ds.clear()
        self._ds_items = datasets.builtin_datasets()
        for name, path, desc in self._ds_items:
            self.cb_ds.addItem(name, (str(path), desc))
        last = self.settings.value("last_folder", "")
        if last and Path(last).is_dir() and not any(str(p) == last for _, p, _ in self._ds_items):
            self.cb_ds.addItem(f"Thư mục: {Path(last).name}", (last, ""))
            self.cb_ds.setCurrentIndex(self.cb_ds.count() - 1)
        if self.cb_ds.count():
            self._on_dataset_selected(self.cb_ds.currentIndex())

    def _sync_dataset_combo(self, folder: Path, name: str, desc: str):
        """Ô chọn dữ liệu luôn hiện đúng bộ đang mở, kể cả khi mở bằng thư mục, Excel hay tạo mới."""
        try:
            key = str(Path(folder).resolve())
        except OSError:
            key = str(folder)
        self.cb_ds.blockSignals(True)
        for i in range(self.cb_ds.count()):
            d = self.cb_ds.itemData(i)
            try:
                same = d and str(Path(d[0]).resolve()) == key
            except OSError:
                same = False
            if same:
                self.cb_ds.setCurrentIndex(i)
                break
        else:
            self.cb_ds.addItem(name if name.startswith("Thư mục") else f"Thư mục: {name}", (str(folder), desc))
            self.cb_ds.setCurrentIndex(self.cb_ds.count() - 1)
        self.cb_ds.blockSignals(False)

    def _on_dataset_selected(self, idx):
        data = self.cb_ds.itemData(idx)
        if data:
            self.load_folder(Path(data[0]), self.cb_ds.itemText(idx), data[1])

    def open_folder(self):
        if self._is_busy():         # đổi dữ liệu giữa chừng thì kết quả đang tính sẽ gắn nhầm vào bộ mới
            return
        start = self.settings.value("last_folder", str(app_root() / "data"))
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa depots.csv, vehicles.csv, orders.csv", start)
        if not folder:
            return
        if not (Path(folder) / "orders.csv").is_file():
            QMessageBox.warning(self, APP_NAME, "Thư mục không có orders.csv (cần depots.csv, vehicles.csv, orders.csv).")
            return
        self.settings.setValue("last_folder", folder)
        self.cb_ds.addItem(f"Thư mục: {Path(folder).name}", (folder, ""))
        self.cb_ds.setCurrentIndex(self.cb_ds.count() - 1)
        self.load_folder(Path(folder), Path(folder).name, "")

    def import_excel(self):
        if self._is_busy():
            return
        p, _ = QFileDialog.getOpenFileName(self, "Chọn tệp Excel có sheet depots, vehicles, orders", str(app_root()),
                                           "Excel (*.xlsx *.xlsm)")
        if not p:
            return
        out = QFileDialog.getExistingDirectory(self, "Chọn thư mục để lưu CSV chuyển đổi", str(Path(p).parent))
        if not out:
            return
        try:
            notes = datasets.import_excel(p, out)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"Không nhập được tệp Excel:\n{exc}")
            return
        if notes:
            QMessageBox.information(self, APP_NAME, "\n".join(notes))
        self.settings.setValue("last_folder", out)
        self.cb_ds.addItem(f"Excel: {Path(p).stem}", (out, ""))
        self.cb_ds.setCurrentIndex(self.cb_ds.count() - 1)
        self.load_folder(Path(out), Path(p).stem, "")

    def new_dataset(self):
        if self._is_busy():
            return
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục (trống) để tạo bộ dữ liệu mới", str(Path.home()))
        if not folder:
            return
        if any((Path(folder) / f).exists() for f in ("orders.csv", "vehicles.csv", "depots.csv")):
            if QMessageBox.question(self, APP_NAME, "Thư mục đã có tệp dữ liệu. Ghi đè?") != QMessageBox.Yes:
                return
        datasets.create_from_template(folder)
        QMessageBox.information(self, APP_NAME, "Đã tạo bộ dữ liệu mới từ mẫu (sao chép dữ liệu gốc). Hãy sửa các tệp CSV "
                                                "bằng Excel theo hướng dẫn trong docs/DATA_GUIDE.md rồi bấm 'Tải lại'.")
        self.cb_ds.addItem(f"Thư mục: {Path(folder).name}", (folder, ""))
        self.cb_ds.setCurrentIndex(self.cb_ds.count() - 1)
        self.load_folder(Path(folder), Path(folder).name, "")
        self.open_in_explorer()

    def reload(self):
        if self._last_load is not None and not self._is_busy():
            self.load_folder(*self._last_load)

    def _data_folder(self) -> Optional[Path]:
        """Thư mục của bộ dữ liệu vừa mở, kể cả khi bộ đó không đọc được."""
        return self._last_load[0] if self._last_load is not None else None

    def _show_unreadable(self, why: str):
        """Bộ vừa mở không đọc được: bỏ kết quả của bộ trước, hiện tệp và lỗi của chính bộ này để sửa rồi Tải lại."""
        folder, name, desc = self._last_load
        self.ds, self.ds_desc, self.matrix, self.load_error = None, desc, None, why
        self._sync_dataset_combo(folder, name, desc)
        self.solutions, self.geos = {}, {}
        self.exported_to = self.planned_at = self._moved_note = ""
        self.matrix_error = "Chưa lấy quãng đường vì bộ dữ liệu này chưa đọc được."
        self.refresh_data_tables()
        self.run_validation(silent=True)
        self.refresh_matrix_table()
        self.refresh_results()
        self.refresh_stats()
        self.refresh_map()

    def load_folder(self, folder: Path, name: str, desc: str):
        self._last_load = (Path(folder), name, desc)
        try:
            ds = load_dataset(folder, name)
        except DataLoadError as exc:
            self._show_unreadable(str(exc))
            if getattr(exc, "fixable", False):
                box = QMessageBox(QMessageBox.Warning, APP_NAME, f"Không đọc được dữ liệu:\n{exc}", parent=self)
                bfix = box.addButton("Chuyển về định dạng chuẩn", QMessageBox.AcceptRole)
                box.addButton("Để tôi tự sửa", QMessageBox.RejectRole)
                box.exec_()
                if box.clickedButton() is bfix:
                    try:
                        changed = datasets.normalize_folder(folder)
                    except Exception as e2:  # noqa: BLE001
                        QMessageBox.critical(self, APP_NAME, f"Chưa chuyển được định dạng: {e2}")
                        return
                    self.toast(f"Đã chuyển {', '.join(changed)} về định dạng chuẩn; bản gốc ở thư mục _ban_goc.", "ok")
                    self.load_folder(folder, name, desc)
                return
            QMessageBox.critical(self, APP_NAME, f"Không đọc được dữ liệu:\n{exc}\n\nHãy sửa tệp rồi bấm 'Tải lại'.")
            return
        except Exception as exc:  # noqa: BLE001  - dữ liệu bất thường: báo lỗi thay vì làm sập ứng dụng
            self._show_unreadable(f"{type(exc).__name__}: {exc}")
            QMessageBox.critical(self, APP_NAME, f"Không đọc được dữ liệu trong thư mục {folder}:\n"
                                 f"{type(exc).__name__}: {exc}\n\nKiểm tra lại ba tệp depots.csv, vehicles.csv, "
                                 "orders.csv (mở bằng Excel, lưu kiểu CSV UTF-8) rồi bấm 'Tải lại'.")
            return
        self.ds, self.ds_desc, self.load_error = ds, desc, ""
        self._sync_dataset_combo(Path(folder), name, desc)
        self.solutions = {}
        self.exported_to = ""
        self.planned_at = ""
        self.geos = {}
        self.matrix = None
        self.issues = []
        self.refresh_data_tables()
        self.run_validation(silent=True)
        self._validated_for = str(folder)
        # quãng đường thực: tệp OSRM đã lưu trong thư mục dữ liệu; chưa có thì lấy từ OSRM ở luồng nền rồi lưu lại.
        # Không dùng đường chim bay.
        self.matrix_error = ""
        m = mxmod.saved_road_matrix(ds)
        self._moved_note = "" if m is not None else mxmod.moved_note(ds)
        if m is not None:
            self.ed_mfile.setText(str(mxmod.find_saved_matrix(ds)))
        elif not valmod.counts(self.issues or [])["ERROR"]:
            # dữ liệu còn lỗi thì chưa lấy quãng đường (sửa dữ liệu xong, Tải lại sẽ lấy)
            QTimer.singleShot(0, self._fetch_road_matrix)
        self.matrix = m
        self._sync_time_limit()
        self.refresh_matrix_table()
        self.refresh_results()
        self.refresh_stats()
        self.refresh_overview()
        self.refresh_map()
        self.statusBar().showMessage(f"Đã nạp {ds.name}: {len(ds.orders)} đơn, {len(ds.vehicles)} xe, "
                                     f"{len(ds.depots)} kho", 8000)

    def open_in_explorer(self):
        if self._data_folder() is None:
            return
        p = str(self._data_folder())
        try:
            if sys.platform.startswith("win"):
                os.startfile(p)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", p])
            else:
                subprocess.Popen(["xdg-open", p])
        except Exception as exc:  # noqa: BLE001
            QMessageBox.information(self, APP_NAME, f"Thư mục: {p}\n({exc})")

    # =========================================================================================== xuất
    def export_results(self):
        if self.ds is None or not self.solutions:
            QMessageBox.information(self, APP_NAME, "Chưa có kế hoạch để xuất. Hãy bấm Lập kế hoạch trước.")
            return
        start = str(Path(self.ds.folder) / "ket_qua")
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục xuất kết quả", str(Path(self.ds.folder)))
        if not folder:
            return
        sol = self._shown_solution() or list(self.solutions.values())[-1]
        try:
            # Đường thực của OSRM được phép lưu kèm (ghi nguồn OSM); kết quả Google không lưu ra tệp theo điều khoản.
            html = build_map(self.ds, sol, False, geos=self.geos.get((sol.method, "osm")))
            files = export_all(self.ds, list(self.solutions.values()), folder, html, self.issues, self.matrix,
                               time_factor=self._plan_factor)
            ph = Path(folder) / "phieu_giao_hang.html"
            ph.write_text(build_sheets_html(self.ds, sol), encoding="utf-8")
            files["Phiếu giao hàng (mở bằng trình duyệt để in)"] = str(ph)
        except PermissionError:
            QMessageBox.critical(self, APP_NAME, "Không ghi được tệp (có thể tệp Excel đang mở). Đóng tệp rồi thử lại.")
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"Lỗi khi xuất kết quả:\n{exc}")
            return
        _ = start
        self.exported_to = folder
        self.refresh_overview()
        msg = "\n".join(f"- {k}: {Path(v).name}" for k, v in files.items())
        self.toast(f"Đã xuất {len(files)} tệp vào {folder}")
        QMessageBox.information(self, APP_NAME, f"Đã xuất vào {folder}:\n{msg}")

    # =========================================================================================== tiện ích
    def _need_ds(self) -> bool:
        if self.ds is None:
            QMessageBox.information(self, APP_NAME, f"Bộ dữ liệu này chưa đọc được: {self.load_error}\n\nSửa tệp, lưu lại "
                                    "rồi bấm Tải lại (F5)." if self.load_error else "Chưa nạp bộ dữ liệu.")
            return False
        return True

    def _is_busy(self) -> bool:
        if self.busy:
            self.toast("Đang xử lý tác vụ khác, vui lòng chờ.", "info")
        return self.busy

    def _start(self, msg):
        self.busy = True
        self.progress.setRange(0, 0)
        for a in (self.act_solve, self.act_matrix, self.act_open, self.act_excel, self.act_reload):
            a.setEnabled(False)
        self.btn_solve.setEnabled(False)
        self.btn_solve.set_busy(True, "Đang lập kế hoạch")
        self.btn_run_all.setEnabled(False)
        self.btn_run_all.set_busy(True, "Đang lập kế hoạch")
        self.wf_btn["solve"].setEnabled(False)
        self.wf_btn["solve"].set_busy(True, "Đang lập kế hoạch")
        self.cb_ds.setEnabled(False)
        self.statusBar().showMessage(msg)
        QApplication.setOverrideCursor(Qt.BusyCursor)

    def _run_job(self, wk: Worker):
        """Chạy tác vụ ở luồng nền và giữ tham chiếu tới nó: nếu không, Python có thể dọn mất hàm nhận kết quả trước khi
        tín hiệu tới nơi, và ứng dụng kẹt ở trạng thái đang xử lý."""
        self._job = wk
        self.pool.start(wk)

    def _stop(self):
        self.busy = False
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        for a in (self.act_solve, self.act_matrix, self.act_open, self.act_excel, self.act_reload):
            a.setEnabled(True)
        self.btn_solve.setEnabled(True)
        self.btn_solve.set_busy(False, "Lập kế hoạch")
        self.btn_run_all.setEnabled(True)
        self.btn_run_all.set_busy(False, "Lập kế hoạch")
        self.wf_btn["solve"].setEnabled(True)
        self.wf_btn["solve"].set_busy(False, "Lập lại" if self.solutions else "Lập kế hoạch")
        self.cb_ds.setEnabled(True)
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Xong", 4000)

    def _failed(self, title, err):
        self._stop()
        self._log(f"{title}: {err}")
        QMessageBox.critical(self, APP_NAME, f"{title}:\n{err}")

    def _show_text(self, title, text):
        d = QDialog(self)
        d.setWindowTitle(title)
        d.resize(900, 600)
        lay = QVBoxLayout(d)
        t = QPlainTextEdit(text)
        t.setReadOnly(True)
        t.setObjectName("log")
        lay.addWidget(t)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Đóng")
        bb.button(QDialogButtonBox.Close).setIcon(QIcon())
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec_()

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_welcomed", False):
            self._welcomed = True
            if not self.settings.value("welcome_seen", False, type=bool) and not os.environ.get("SMARTLOG_NO_WELCOME"):
                QTimer.singleShot(450, self.show_welcome)

    def show_welcome(self):
        """Màn hình chào lần đầu: ba bước để có kế hoạch giao hàng."""
        from .components import Illustration
        d = QDialog(self)
        d.setWindowTitle("Chào mừng")
        d.setFixedWidth(560)
        v = QVBoxLayout(d)
        v.setContentsMargins(32, 26, 32, 22)
        v.setSpacing(10)
        v.addWidget(Illustration("route"), 0, Qt.AlignHCenter)
        t = QLabel("Lập kế hoạch giao hàng trong ba bước")
        t.setObjectName("h2")
        t.setStyleSheet("font-size: 14pt;")
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        sub = QLabel("Phần mềm tự chia đơn cho từng xe và sắp thứ tự giao sao cho kịp giờ khách nhận, không chở quá "
                     "tải, dùng ít xe và ít km nhất.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignCenter)
        sub.hide()
        v.addSpacing(6)
        steps = [("Chọn đơn hàng cần giao", "Chọn bộ dữ liệu ở ô trên cùng, hoặc mở thư mục, tệp Excel của bạn."),
                 ("Bấm Lập kế hoạch", "Mất khoảng 10 giây (30 giây nếu từ 25 đơn, 2 phút nếu từ 100 đơn). Dữ liệu được kiểm tra trước, có lỗi sẽ chỉ rõ chỗ sửa."),
                 ("Giao việc cho tài xế", "Xem lịch trình từng xe, in phiếu giao hàng, mở chỉ đường trên Google Maps.")]
        for k, (a, b) in enumerate(steps, 1):
            row = QHBoxLayout()
            row.setSpacing(12)
            num = QLabel(str(k))
            num.setFixedSize(26, 26)
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(f"background:{C['accent_soft']};color:{C['accent_ink']};border-radius:13px;"
                              "font-weight:600;")
            row.addWidget(num, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(1)
            la = QLabel(a)
            la.setObjectName("h3")
            lb = QLabel(b)
            lb.setObjectName("muted")
            lb.setWordWrap(True)
            col.addWidget(la)
            lb.hide()
            row.addLayout(col, 1)
            v.addLayout(row)
        v.addSpacing(10)
        bot = QHBoxLayout()
        ck = QCheckBox("Không hiện lại")
        ck.setChecked(True)
        bot.addWidget(ck)
        bot.addStretch(1)
        bh = Button("Xem hướng dẫn", "ghost", "help")
        bh.clicked.connect(lambda: (d.accept(), self.show_help()))
        bot.addWidget(bh)
        bs = Button("Bắt đầu", "primary")
        bs.clicked.connect(d.accept)
        bot.addWidget(bs)
        v.addLayout(bot)
        d.finished.connect(lambda _=None: self.settings.setValue("welcome_seen", ck.isChecked()))
        d.open()
        self._welcome = d

    def show_help(self):
        d = QDialog(self)
        d.setWindowTitle("Hướng dẫn sử dụng")
        d.resize(860, 680)
        lay = QVBoxLayout(d)
        lay.setContentsMargins(20, 16, 20, 16)
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        for name, fname in (("Hướng dẫn nhanh", "docs/HUONG_DAN_NHANH.md"), ("Tài liệu đầy đủ", "README.md")):
            tb = QTextBrowser()
            tb.setOpenExternalLinks(True)
            f = app_root() / fname
            tb.setMarkdown(f.read_text(encoding="utf-8") if f.is_file() else f"Không tìm thấy {fname}")
            tabs.addTab(tb, name)
        lay.addWidget(tabs)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Đóng")
        bb.button(QDialogButtonBox.Close).setIcon(QIcon())
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec_()

    def show_about(self):
        QMessageBox.about(self, APP_NAME, f"<b>{APP_NAME} {__version__}</b><br>Đồ án học phần Smart Logistics.<br>"
                                          "Phân xe và tối ưu tuyến giao hàng đa kho có xét tải trọng, thể tích, kho phục vụ, "
                                          "khung giờ và chi phí.<br><br>Dùng mã nguồn của nhóm: validate_data.py (TV1), "
                                          "travel_lookup.py và build_travel_matrix.py (TV4), kiem_tra_ket_qua.py (TV5).<br>"
                                          "Bộ giải: ILS (PyVRP), dự phòng Google OR-Tools. Bản đồ: Folium, © OpenStreetMap contributors.<br>"
                                          "Phông chữ: Be Vietnam Pro (SIL Open Font License).")
