# -*- coding: utf-8 -*-
"""Hệ thiết kế của Smart Logistics App: màu, phông chữ, biểu tượng nét và stylesheet (QSS).

Ý tưởng: nền xám khoáng ánh xanh lục, nội dung đặt trên một "tờ" sáng bo góc; màu nhấn xanh lục đậm
(tín hiệu "đi", màu tuyến đường); nút chính màu mực tối. Phông Be Vietnam Pro (thiết kế cho tiếng Việt).
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Dict

from PyQt5.QtCore import QByteArray, QRectF, Qt
from PyQt5.QtGui import QFont, QFontDatabase, QIcon, QPainter, QPixmap

from .. import app_root

# ------------------------------------------------------------------------------------------------ màu
C = dict(
    canvas="#E7ECEA",      # nền ứng dụng, thanh bên, thanh tiêu đề
    sheet="#FBFCFB",       # tờ nội dung
    raised="#FFFFFF",      # thẻ, ô nhập
    sunk="#F1F4F3",        # vùng lõm: tiêu đề bảng, nhật ký, rãnh
    line="#DAE1DE",
    line_strong="#C3CDC9",
    ink="#14201D",
    ink2="#55635E",
    ink3="#8B9793",
    accent="#0C7A62",
    accent_hover="#09654F",
    accent_soft="#DDEFE8",
    accent_ink="#06513F",
    primary="#17241F",     # nút chính (mực)
    primary_hover="#26362F",
    warn="#9A5B00",
    warn_soft="#FBF0DB",
    warn_line="#EFD3A0",
    err="#B42318",
    err_soft="#FCE9E6",
    err_line="#F3C0B9",
)

# màu xe: phân biệt tốt trên nền sáng và trên bản đồ, cùng độ đậm
VEHICLE_PALETTE = ["#2563A8", "#D1495B", "#1F9D63", "#7A5AB5", "#DD8A12", "#178F9B", "#A0553A", "#C24C93",
                   "#6E7F1E", "#4B5A66", "#3F51B5", "#B8860B", "#8E3B46", "#2E7D32", "#5D4037"]

# ------------------------------------------------------------------------------------------------ phông
FAMILY = "Be Vietnam Pro"
_weights: Dict[int, tuple] = {}


def load_fonts():
    """Nạp Be Vietnam Pro đi kèm ứng dụng. Trên Windows mỗi độ đậm có thể thành một họ riêng
    ("Be Vietnam Pro SemiBold"), nên ghi lại cách gọi đúng cho từng độ đậm."""
    global FAMILY
    d = app_root() / "assets" / "fonts"
    ok = False
    for f in sorted(d.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(f)) >= 0:
            ok = True
    fams = set(QFontDatabase().families())
    if not ok or not any(x.startswith("Be Vietnam Pro") for x in fams):
        FAMILY = "Segoe UI"
    for w, suffix in ((400, ""), (500, " Medium"), (600, " SemiBold"), (700, " Bold")):
        sep = FAMILY + suffix
        if suffix and sep in fams:
            _weights[w] = (sep, 400)
        else:
            _weights[w] = (FAMILY, w)


def qfont(pt: float, weight: int = 400) -> QFont:
    fam, w = _weights.get(weight, (FAMILY, weight))
    f = QFont(fam)
    f.setPointSizeF(pt)
    f.setWeight({400: QFont.Normal, 500: QFont.Medium, 600: QFont.DemiBold, 700: QFont.Bold}.get(w, QFont.Normal))
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def _css_font(weight: int) -> str:
    fam, w = _weights.get(weight, (FAMILY, weight))
    return f"font-family: '{fam}'; font-weight: {w};"


# ------------------------------------------------------------------------------------------------ biểu tượng nét
_ICONS = {
    "overview": '<rect x="3" y="3" width="7.5" height="9" rx="1.8"/><rect x="13.5" y="3" width="7.5" height="5" rx="1.8"/>'
                '<rect x="13.5" y="11" width="7.5" height="10" rx="1.8"/><rect x="3" y="15" width="7.5" height="6" rx="1.8"/>',
    "data": '<rect x="3" y="4" width="18" height="16" rx="2.2"/><path d="M3 9.5h18M3 14.8h18M9 9.5V20"/>',
    "check": '<path d="M12 3l7.5 3v5.3c0 4.4-3.1 8.1-7.5 9.7-4.4-1.6-7.5-5.3-7.5-9.7V6L12 3z"/><path d="M8.8 12.2l2.2 2.2 4.3-4.4"/>',
    "matrix": '<rect x="3" y="3" width="18" height="18" rx="2.2"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/>',
    "optimize": '<circle cx="6" cy="18.5" r="2.4"/><circle cx="18" cy="5.5" r="2.4"/>'
                '<path d="M8.4 18.5H16a3.4 3.4 0 0 0 0-6.8H8a3.4 3.4 0 0 1 0-6.8h7.6"/>',
    "result": '<path d="M10.5 6H21M10.5 12H21M10.5 18H21"/><path d="M3.5 6l1.6 1.6L8 4.8M3.5 12l1.6 1.6L8 10.8M3.5 18l1.6 1.6L8 16.8"/>',
    "map": '<path d="M9 4L3.5 6.2v13.6L9 17.6l6 2.4 5.5-2.2V4.2L15 6.4 9 4z"/><path d="M9 4v13.6M15 6.4V20"/>',
    "stats": '<path d="M3 20.5h18"/><rect x="5" y="11" width="3.2" height="6.5" rx="1"/>'
             '<rect x="10.4" y="5" width="3.2" height="12.5" rx="1"/><rect x="15.8" y="13.5" width="3.2" height="4" rx="1"/>',
    "play": '<path d="M7.5 5.2v13.6c0 .8.9 1.3 1.6.8l10-6.8c.6-.4.6-1.2 0-1.6l-10-6.8c-.7-.5-1.6 0-1.6.8z" fill="currentColor"/>',
    "export": '<path d="M12 14.5V3.5M7.5 8L12 3.5 16.5 8"/><path d="M4.5 13.5v5a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-5"/>',
    "folder": '<path d="M3 7.2A2.2 2.2 0 0 1 5.2 5h3.9l2.1 2.4h7.6A2.2 2.2 0 0 1 21 9.6v8.2a2.2 2.2 0 0 1-2.2 2.2H5.2A2.2 2.2 0 0 1 3 17.8z"/>',
    "refresh": '<path d="M19.5 11A7.6 7.6 0 0 0 5.6 7M4.5 3.8V7.6h3.8"/><path d="M4.5 13a7.6 7.6 0 0 0 13.9 4M19.5 20.2v-3.8h-3.8"/>',
    "external": '<path d="M14 4h6v6M20 4l-8.5 8.5"/><path d="M18 13.5V18a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4.5"/>',
    "pin": '<path d="M12 21s-6.8-6-6.8-11.2a6.8 6.8 0 0 1 13.6 0C18.8 15 12 21 12 21z"/><circle cx="12" cy="9.6" r="2.4"/>',
    "settings": '<path d="M4 6.5h9.5M17.5 6.5H20M4 12h3.5M11.5 12H20M4 17.5h11.5M19.5 17.5h.5"/>'
                '<circle cx="15.5" cy="6.5" r="2"/><circle cx="9.5" cy="12" r="2"/><circle cx="17.5" cy="17.5" r="2"/>',
    "chevron": '<path d="M6.5 9.5l5.5 5.5 5.5-5.5"/>',
    "chevron_up": '<path d="M6.5 14.5L12 9l5.5 5.5"/>',
    "chevron_right": '<path d="M9.5 6.5l5.5 5.5-5.5 5.5"/>',
    "tick": '<path d="M5.5 12.5l4.2 4.2L18.5 8"/>',
    "truck": '<path d="M3 6.5h11v10H3zM14 9.5h4l3 3.4v3.6h-7"/><circle cx="7" cy="17.5" r="1.9"/><circle cx="17.5" cy="17.5" r="1.9"/>',
    "alert": '<path d="M10.3 4.3L2.9 17.2A2 2 0 0 0 4.6 20h14.8a2 2 0 0 0 1.7-2.8L13.7 4.3a2 2 0 0 0-3.4 0z"/><path d="M12 9.5v4M12 16.8v.1"/>',
    "close": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.2M12 7.8v.1"/>',
    "ok": '<circle cx="12" cy="12" r="9"/><path d="M8.2 12.3l2.6 2.6 5-5.2"/>',
    "layers": '<path d="M12 3.5l8.5 4.6-8.5 4.6-8.5-4.6L12 3.5z"/><path d="M3.5 12.4l8.5 4.6 8.5-4.6M3.5 16.4l8.5 4.6 8.5-4.6"/>',
    "clipboard": '<rect x="5" y="4.5" width="14" height="16.5" rx="2"/><path d="M9 4.5V3h6v1.5M9 13l2.2 2.2L15.5 11"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="M11 12l8.5-8.5M16 7l3 3"/>',
    "route": '<circle cx="5" cy="6" r="2.2"/><circle cx="19" cy="18" r="2.2"/><path d="M7.2 6H15a3 3 0 0 1 0 6H9a3 3 0 0 0 0 6h7.8"/>',
    "save": '<path d="M5 3.5h11l3.5 3.5v11.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2z"/><path d="M8 3.5v5h7v-5M7.5 20.5v-6h9v6"/>',
    "file": '<path d="M6 3h8l5 5v11.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19.5v-15A1.5 1.5 0 0 1 6.5 3z"/><path d="M14 3v5h5"/>',
    "nav": '<path d="M12 3l7 18-7-4-7 4 7-18z"/>',
    "more": '<circle cx="5.5" cy="12" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/>'
             '<circle cx="18.5" cy="12" r="1.4" fill="currentColor"/>',
    "printer": '<path d="M7 9V3.5h10V9"/><rect x="3.5" y="9" width="17" height="8" rx="2"/>'
               '<path d="M7 14.5h10V21H7z"/><path d="M17 12h.01"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.6M12 17.2v.1"/>',
    "home": '<path d="M4 10.5L12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5H5.5A1.5 1.5 0 0 1 4 19z"/><path d="M9.5 20.5v-6h5v6"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
}


def svg(name: str, color: str, stroke: float = 1.8) -> str:
    body = _ICONS.get(name, _ICONS["info"]).replace("currentColor", color)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def pixmap(name: str, color: str, size: int = 18, dpr: float = 2.0, stroke: float = 1.8) -> QPixmap:
    from PyQt5.QtSvg import QSvgRenderer
    r = QSvgRenderer(QByteArray(svg(name, color, stroke).encode()))
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, size * dpr, size * dpr))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(name: str, color: str = None, size: int = 18, selected: str = None) -> QIcon:
    ic = QIcon()
    ic.addPixmap(pixmap(name, color or C["ink2"], size), QIcon.Normal)
    ic.addPixmap(pixmap(name, C["ink3"], size), QIcon.Disabled)
    if selected:
        ic.addPixmap(pixmap(name, selected, size), QIcon.Selected)
    return ic


def _asset_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "smartlogistics_ui"
    d.mkdir(parents=True, exist_ok=True)
    for name, color, fname in (("chevron", C["ink2"], "chev_down.svg"), ("chevron_up", C["ink2"], "chev_up.svg"),
                               ("tick", "#ffffff", "tick.svg"), ("chevron_right", C["ink3"], "branch_closed.svg"),
                               ("chevron", C["ink3"], "branch_open.svg")):
        p = d / fname
        txt = svg(name, color, 2.4 if name == "tick" else 2.0)
        if not p.exists() or p.read_text(encoding="utf-8") != txt:
            p.write_text(txt, encoding="utf-8")
    return d


# ------------------------------------------------------------------------------------------------ stylesheet
_QSS = """
* { font-family: '%(family)s'; }
QWidget { font-size: 9.5pt; color: %(ink)s; }
QMainWindow, QWidget#root { background: %(canvas)s; }
QFrame#sheet { background: %(sheet)s; border: 1px solid %(line)s; border-radius: 14px; }
QWidget#page, QWidget#pageInner { background: %(sheet)s; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
QToolTip { background: %(primary)s; color: #ffffff; border: none; padding: 6px 8px; border-radius: 6px; font-size: 9pt; }

QMenuBar { background: %(canvas)s; padding: 2px 6px; }
QMenuBar::item { padding: 4px 10px; border-radius: 6px; background: transparent; color: %(ink2)s; }
QMenuBar::item:selected { background: #DCE3E0; color: %(ink)s; }
QMenu { background: %(raised)s; border: 1px solid %(line)s; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 26px 7px 12px; border-radius: 6px; }
QMenu::item:selected { background: %(accent_soft)s; color: %(accent_ink)s; }
QMenu::separator { height: 1px; background: %(line)s; margin: 5px 8px; }
QStatusBar { background: %(canvas)s; color: %(ink3)s; font-size: 8.5pt; }
QStatusBar::item { border: none; }

QLabel#brand { font-size: 11pt; %(semi)s color: %(ink)s; }
QLabel#version { color: %(ink3)s; font-size: 8pt; }
QLabel#pageTitle { font-size: 17pt; %(semi)s color: %(ink)s; }
QLabel#pageSub { color: %(ink2)s; font-size: 9.5pt; }
QLabel#h2 { font-size: 11.5pt; %(semi)s color: %(ink)s; }
QLabel#h3 { font-size: 10pt; %(semi)s color: %(ink)s; }
QLabel#muted, QLabel#hint { color: %(ink2)s; }
QLabel#faint { color: %(ink3)s; font-size: 8.5pt; }
QLabel#section { font-size: 11pt; %(semi)s color: %(ink)s; padding: 14px 0 6px 0; }
QLabel#dsTitle { font-size: 14pt; %(semi)s color: %(ink)s; }

QLabel#ok, QLabel#warn, QLabel#err, QLabel#note { border-radius: 10px; padding: 10px 14px; }
QLabel#ok { color: %(accent_ink)s; background: %(accent_soft)s; border: 1px solid #BFE0D4; }
QLabel#warn { color: #7A4700; background: %(warn_soft)s; border: 1px solid %(warn_line)s; }
QLabel#err { color: #8F1D14; background: %(err_soft)s; border: 1px solid %(err_line)s; }
QLabel#note { color: %(ink2)s; background: %(sunk)s; border: 1px solid %(line)s; }

QLabel#pillOk, QLabel#pillWarn, QLabel#pillErr, QLabel#pillMuted, QLabel#pillInfo {
    border-radius: 10px; padding: 2px 9px; font-size: 8.5pt; %(medium)s }
QLabel#pillOk { background: %(accent_soft)s; color: %(accent_ink)s; }
QLabel#pillWarn { background: %(warn_soft)s; color: #7A4700; }
QLabel#pillErr { background: %(err_soft)s; color: #8F1D14; }
QLabel#pillMuted { background: %(sunk)s; color: %(ink2)s; }
QLabel#pillInfo { background: #E3ECF7; color: #1E4E86; }

QFrame#card { background: %(raised)s; border: 1px solid %(line)s; border-radius: 12px; }
QFrame#strip { background: %(raised)s; border: 1px solid %(line)s; border-radius: 12px; }
QFrame#vsep { background: %(line)s; border: none; }
QFrame#panel { background: %(sunk)s; border: 1px solid %(line)s; border-radius: 12px; }
QLabel#statLabel { color: %(ink2)s; font-size: 8.5pt; }
QLabel#statValue { color: %(ink)s; font-size: 16pt; %(semi)s }
QLabel#statSub { color: %(ink3)s; font-size: 8.5pt; }

/* nút chuẩn của Qt (hộp thoại); các nút trong app được vẽ bởi components.Button */
QPushButton { background: %(raised)s; border: 1px solid %(line_strong)s; border-radius: 8px; padding: 7px 14px; %(medium)s }
QPushButton:hover { background: %(sunk)s; }
QPushButton:pressed { background: #E4EAE7; }
QPushButton:default { background: %(primary)s; color: #ffffff; border-color: %(primary)s; }
QPushButton:disabled { color: %(ink3)s; }

QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {
    background: %(raised)s; border: 1px solid %(line_strong)s; border-radius: 8px; padding: 5px 10px; min-height: 22px;
    selection-background-color: %(accent_soft)s; selection-color: %(ink)s; }
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover { border-color: #A9B6B1; }
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1.5px solid %(accent)s; }
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { color: %(ink3)s; background: %(sunk)s; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url(%(assets)s/chev_down.svg); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: %(raised)s; border: 1px solid %(line)s; padding: 4px; outline: 0;
    selection-background-color: %(accent_soft)s; selection-color: %(accent_ink)s; }
QComboBox QAbstractItemView::item { min-height: 28px; padding: 0 8px; border-radius: 6px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 22px; border: none; background: transparent; }
QAbstractSpinBox::up-button { subcontrol-position: top right; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; }
QAbstractSpinBox::up-arrow { image: url(%(assets)s/chev_up.svg); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url(%(assets)s/chev_down.svg); width: 10px; height: 10px; }

QCheckBox, QRadioButton { spacing: 10px; background: transparent; }
QCheckBox::indicator, QListView::indicator, QTreeView::indicator { width: 16px; height: 16px; border: 1.5px solid %(line_strong)s;
    border-radius: 5px; background: %(raised)s; }
QCheckBox::indicator:hover { border-color: %(accent)s; }
QCheckBox::indicator:checked, QListView::indicator:checked { background: %(accent)s; border-color: %(accent)s;
    image: url(%(assets)s/tick.svg); }
QCheckBox::indicator:disabled { background: %(sunk)s; border-color: %(line)s; }
QRadioButton::indicator { width: 15px; height: 15px; border-radius: 9px; border: 1.5px solid %(line_strong)s; background: %(raised)s; }
QRadioButton::indicator:hover { border-color: %(accent)s; }
QRadioButton::indicator:checked { width: 8px; height: 8px; border: 5px solid %(accent)s; border-radius: 9px; background: #ffffff; }

QGroupBox { background: %(raised)s; border: 1px solid %(line)s; border-radius: 12px; margin-top: 30px;
    padding: 16px 16px 12px 16px; font-size: 10pt; %(semi)s }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 0px; top: 6px; padding: 0;
    color: %(ink)s; font-size: 10.5pt; %(semi)s }

QTableView, QTreeWidget, QTreeView { background: %(raised)s; border: 1px solid %(line)s; border-radius: 10px;
    gridline-color: transparent; selection-background-color: %(accent_soft)s; selection-color: %(ink)s; outline: 0; }
QTableView::item { padding: 0 10px; border-bottom: 1px solid #EDF1EF; }
QTableView::item:hover, QTreeView::item:hover { background: #F3F7F5; }
QTableView::item:selected, QTreeView::item:selected { background: %(accent_soft)s; color: %(ink)s; }
QTreeView::item { padding: 5px 4px; }
QTreeView::branch:has-children:closed { image: url(%(assets)s/branch_closed.svg); }
QTreeView::branch:has-children:open { image: url(%(assets)s/branch_open.svg); }
QHeaderView { background: transparent; }
QHeaderView::section { background: %(raised)s; color: %(ink2)s; border: none; border-bottom: 1px solid %(line)s;
    padding: 8px 10px; font-size: 8.5pt; %(medium)s }
QTableCornerButton::section { background: %(raised)s; border: none; border-bottom: 1px solid %(line)s; }
QPlainTextEdit, QTextBrowser { background: %(sunk)s; border: 1px solid %(line)s; border-radius: 10px; padding: 8px;
    selection-background-color: %(accent_soft)s; selection-color: %(ink)s; }
QPlainTextEdit#log { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9pt; color: %(ink2)s; }

QTabWidget::pane { border: none; border-top: 1px solid %(line)s; top: -1px; background: transparent; padding-top: 10px; }
QTabBar { qproperty-drawBase: 0; }
QTabBar::tab { background: transparent; padding: 8px 2px; margin-right: 22px; color: %(ink2)s; border: none;
    border-bottom: 2px solid transparent; %(medium)s }
QTabBar::tab:hover { color: %(ink)s; }
QTabBar::tab:selected { color: %(ink)s; border-bottom: 2px solid %(accent)s; }

QProgressBar { border: none; background: %(sunk)s; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: %(accent)s; border-radius: 3px; }

QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 12px; }
QSplitter::handle:vertical { height: 12px; }

QListWidget#vlist { background: transparent; border: none; outline: 0; }
QListWidget#vlist::item { padding: 9px 8px; border-radius: 8px; margin: 1px 0; color: %(ink)s; }
QListWidget#vlist::item:hover { background: #EEF2F0; }
QListWidget#vlist::item:selected { background: %(raised)s; color: %(ink)s; border: 1px solid %(line)s; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #CAD3CF; border-radius: 3px; min-height: 32px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: #A8B4AF; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #CAD3CF; border-radius: 3px; min-width: 32px; margin: 2px 0; }
QScrollBar::handle:horizontal:hover { background: #A8B4AF; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

QDialog { background: %(sheet)s; }
QMessageBox { background: %(sheet)s; }
"""


_CACHE = {}


def stylesheet() -> str:
    if "qss" in _CACHE:
        return _CACHE["qss"]
    vals = dict(C)
    vals.update(family=_weights.get(400, (FAMILY, 400))[0], semi=_css_font(600), medium=_css_font(500),
                assets=_asset_dir().as_posix())
    _CACHE["qss"] = _QSS % vals
    return _CACHE["qss"]
