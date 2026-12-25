# -*- coding: utf-8 -*-
"""Thành phần giao diện vẽ tay, có chuyển động phản hồi thao tác của người dùng.

- Button: nút có chuyển màu khi rê chuột, co nhẹ khi nhấn, vòng xoay khi đang xử lý, viền focus khi dùng bàn phím.
- Segmented: nút chuyển chế độ có "con trượt".
- NavRail: thanh điều hướng có khối chọn trượt theo mục.
- RouteStepper: các bước quy trình vẽ như một tuyến metro; đoạn đã xong tô màu và chạy dần.
- WorkflowStep: một bước trong tuyến quy trình dọc ở trang Tổng quan.
- StatStrip: dải số liệu chia ô bằng đường mảnh.
- RouteStrip: thứ tự ghé của một xe, vẽ như tuyến có điểm dừng.
- Meter: thanh mức sử dụng chạy lên khi xuất hiện.
- Toast: thông báo ngắn trượt vào góc dưới.
- EmptyState: màn hình trống có hướng dẫn bước tiếp theo.
"""
from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

from PyQt5 import sip
from PyQt5.QtCore import (QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation,
                          pyqtSignal)
from PyQt5.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (QAbstractButton, QApplication, QCheckBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                             QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip,
                             QVBoxLayout, QWidget)

from .theme import C, pixmap, qfont

EASE = QEasingCurve.OutCubic


def mix(a: str, b: str, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(int(ca.red() + (cb.red() - ca.red()) * t), int(ca.green() + (cb.green() - ca.green()) * t),
                  int(ca.blue() + (cb.blue() - ca.blue()) * t), int(ca.alpha() + (cb.alpha() - ca.alpha()) * t))


_running: Dict[int, QVariantAnimation] = {}


def _hold(a: QVariantAnimation):
    """Giữ tham chiếu Python tới hiệu ứng cho tới khi nó chạy xong hoặc bị Qt xóa. Thiếu bước này, khi widget đang chờ
    xóa (deleteLater), bộ dọn rác của Python có thể dọn hàm nhận giá trị trong lúc hiệu ứng còn chạy và ứng dụng sập."""
    key = id(a)
    _running[key] = a

    def drop(*_):
        _running.pop(key, None)
    a.finished.connect(drop)
    a.destroyed.connect(drop)


def anim(owner, start, end, ms, on_value, curve=EASE, on_done=None) -> QVariantAnimation:
    a = QVariantAnimation(owner)
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.setDuration(ms)
    a.setEasingCurve(curve)
    a.valueChanged.connect(on_value)
    if on_done:
        a.finished.connect(on_done)
    _hold(a)
    a.start(QVariantAnimation.DeleteWhenStopped)
    return a


def _safe_opacity(eff):
    def f(v):
        try:
            eff.setOpacity(v)
        except RuntimeError:
            pass
    return f


def fade_widget(w: QWidget, start: float = 0.0, ms: int = 170, attr: str = "_fade"):
    """Hiện dần một widget; dừng hiệu ứng cũ nếu còn chạy và gỡ hiệu ứng khi xong."""
    prev = getattr(w, attr, None)
    if prev is not None:
        try:
            prev.stop()
        except RuntimeError:
            pass
    eff = QGraphicsOpacityEffect(w)
    eff.setOpacity(start)
    w.setGraphicsEffect(eff)

    def done():
        try:
            if w.graphicsEffect() is eff:
                w.setGraphicsEffect(None)
        except RuntimeError:
            pass
    a = QVariantAnimation(w)
    a.setStartValue(float(start))
    a.setEndValue(1.0)
    a.setDuration(ms)
    a.setEasingCurve(EASE)
    a.valueChanged.connect(_safe_opacity(eff))
    a.finished.connect(done)
    _hold(a)
    setattr(w, attr, a)
    a.start(QVariantAnimation.DeleteWhenStopped)


def fade_in(w: QWidget, ms: int = 170):
    """Hiện dần một trang khi chuyển trang."""
    fade_widget(w, 0.0, ms)


def repolish(w: QWidget, name: Optional[str] = None):
    """Đổi objectName rồi áp lại stylesheet để Qt tính lại cả nền, viền và lề."""
    from .theme import stylesheet
    if name is not None:
        w.setObjectName(name)
    w.setStyleSheet(stylesheet())
    w.update()


# ================================================================================================ Button
_KINDS = {
    "primary": (C["primary"], C["primary_hover"], "#000000", "#FFFFFF", None),
    "accent": (C["accent"], C["accent_hover"], C["accent_ink"], "#FFFFFF", None),
    "secondary": (C["raised"], "#EEF2F0", "#E2E8E5", C["ink"], C["line_strong"]),
    "ghost": ("#00FFFFFF", "#E2E8E5", "#D6DEDA", C["ink2"], None),
    "soft": (C["accent_soft"], "#CDE7DD", "#BFE0D4", C["accent_ink"], None),
}


class Button(QPushButton):
    """Nút vẽ tay. kind: primary (mực), accent (xanh lục), secondary (viền), ghost (trong suốt), soft."""

    def __init__(self, text: str = "", kind: str = "secondary", icon: Optional[str] = None, parent=None,
                 small: bool = False):
        super().__init__(text, parent)
        self.kind = kind
        self.icon_name = icon
        self.small = small
        self._h = 0.0
        self._p = 0.0
        self._kbd = False
        self._busy = False
        self._spin = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(qfont(9 if small else 9.5, 500))
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._ha: Optional[QVariantAnimation] = None
        self._pa: Optional[QVariantAnimation] = None
        self._left = False

    @property
    def align_left(self):
        return self._left

    @align_left.setter
    def align_left(self, on: bool):
        self._left = on
        self.setSizePolicy(QSizePolicy.Expanding if on else QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.update()

    # ---- chuyển động
    def _go(self, attr, target, ms):
        cur = getattr(self, attr)
        old = self._ha if attr == "_h" else self._pa
        if old is not None:
            try:
                old.stop()
            except RuntimeError:
                pass
        a = anim(self, cur, target, ms, lambda v, at=attr: (setattr(self, at, v), self.update()))
        if attr == "_h":
            self._ha = a
        else:
            self._pa = a

    def enterEvent(self, e):
        self._go("_h", 1.0, 140)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._go("_h", 0.0, 220)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self._go("_p", 1.0, 70)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._go("_p", 0.0, 180)
        super().mouseReleaseEvent(e)

    def focusInEvent(self, e):
        self._kbd = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._kbd = False
        super().focusOutEvent(e)

    def set_busy(self, busy: bool, text: Optional[str] = None):
        self._busy = busy
        if text is not None:
            self.setText(text)
            self.updateGeometry()
        self._timer.start() if busy else self._timer.stop()
        self.update()

    def _tick(self):
        self._spin = (self._spin + 7.5) % 360
        self.update()

    # ---- kích thước và vẽ
    def sizeHint(self):
        fm = QFontMetrics(self.font())
        pad = 12 if self.small else 16
        w = fm.horizontalAdvance(self.text()) + 2 * pad
        if self.icon_name or self._busy:
            w += 16 + (8 if self.text() else 0)
        if not self.text():
            w = 32 if self.small else 36
        return QSize(w, 30 if self.small else 36)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        bg, hover, press, fg, border = _KINDS.get(self.kind, _KINDS["secondary"])
        if self.isCheckable() and self.isChecked():
            bg, hover, press, fg, border = _KINDS["soft"]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled() and not self._busy:
            p.setOpacity(0.42)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._p > 0:
            s = 0.025 * self._p
            r = r.adjusted(r.width() * s / 2, r.height() * s, -r.width() * s / 2, -r.height() * s)
        col = mix(bg, hover, self._h)
        if self._p > 0:
            col = mix(col.name(QColor.HexArgb), press, self._p * 0.7)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        if self.kind in ("primary", "accent", "secondary") and self.isEnabled():
            sh = QPainterPath()
            sh.addRoundedRect(r.translated(0, 1 + 0.6 * self._h * (1 - self._p)), 8, 8)
            p.fillPath(sh, QColor(20, 32, 29, int((34 if self.kind != "secondary" else 14) * (1 - self._p))))
        p.fillPath(path, col)
        if self.kind in ("primary", "accent"):
            p.setPen(QPen(QColor(255, 255, 255, 26), 1))
            p.drawLine(QPointF(r.left() + 6, r.top() + 0.8), QPointF(r.right() - 6, r.top() + 0.8))
        if border:
            p.setPen(QPen(mix(border, "#A3B0AB", self._h), 1))
            p.drawPath(path)
        if self._kbd and self.hasFocus():
            p.setPen(QPen(QColor(C["accent"]), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)
        # nội dung
        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self.text())
        has_ic = bool(self.icon_name) or self._busy
        gap = 8 if (has_ic and self.text()) else 0
        total = tw + (16 if has_ic else 0) + gap
        if self._left:
            gap = 12 if has_ic else 0
        x = (r.left() + 17) if self._left else (r.center().x() - total / 2)
        cy = r.center().y()
        fgc = QColor(fg)
        if self.kind == "ghost":
            fgc = mix(C["ink2"], C["ink"], self._h)
        if self._busy:
            p.setPen(QPen(fgc, 2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(x + 2, cy - 6, 12, 12), int(-self._spin * 16), int(-270 * 16))
            x += 16 + gap
        elif self.icon_name:
            p.drawPixmap(QPointF(x, cy - 8), pixmap(self.icon_name, fgc.name(), 16))
            x += 16 + gap
        p.setPen(fgc)
        p.setFont(self.font())
        p.drawText(QRectF(x, r.top(), tw + 2, r.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()


class IconButton(Button):
    def __init__(self, icon: str, tooltip: str, parent=None, kind: str = "ghost"):
        super().__init__("", kind, icon, parent)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)


# ================================================================================================ Segmented
class Segmented(QWidget):
    changed = pyqtSignal(int)

    def __init__(self, options: Sequence[str], parent=None, icons: Optional[Sequence[str]] = None):
        super().__init__(parent)
        self.options = list(options)
        self.icons = list(icons) if icons else [None] * len(self.options)
        self._i = 0
        self._x = 0.0
        self._hover = -1
        self.setFont(qfont(9.25, 500))
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._a = None

    def _widths(self) -> List[float]:
        fm = QFontMetrics(self.font())
        return [fm.horizontalAdvance(t) + 32 + (22 if ic else 0) for t, ic in zip(self.options, self.icons)]

    def _lefts(self) -> List[float]:
        out, x = [], 3.0
        for w in self._widths():
            out.append(x)
            x += w
        return out

    def sizeHint(self):
        return QSize(int(sum(self._widths()) + 6), 36)

    def index(self) -> int:
        return self._i

    def set_index(self, i: int, animate: bool = True, emit: bool = False):
        if not 0 <= i < len(self.options):
            return
        changed = i != self._i
        self._i = i
        target = self._lefts()[i]
        if self._a is not None:
            try:
                self._a.stop()
            except RuntimeError:
                pass
        if animate and self.isVisible():
            self._a = anim(self, self._x, target, 240, lambda v: (setattr(self, "_x", v), self.update()))
        else:
            self._x = target
            self.update()
        if emit and changed:
            self.changed.emit(i)

    def showEvent(self, e):
        self._x = self._lefts()[self._i]
        super().showEvent(e)

    def _hit(self, x) -> int:
        for k, (l, w) in enumerate(zip(self._lefts(), self._widths())):
            if l <= x < l + w:
                return k
        return -1

    def mouseMoveEvent(self, e):
        h = self._hit(e.pos().x())
        if h != self._hover:
            self._hover = h
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        k = self._hit(e.pos().x())
        if k >= 0:
            self.set_index(k, emit=True)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            self.set_index(self._i + (1 if e.key() == Qt.Key_Right else -1), emit=True)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(C["line"]), 1))
        p.setBrush(QColor("#E6EBE9"))
        p.drawRoundedRect(r, 10, 10)
        ws = self._widths()
        # con trượt
        th = QRectF(self._x, 3, ws[self._i], r.height() - 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 18))
        p.drawRoundedRect(th.translated(0, 1), 8, 8)
        p.setBrush(QColor(C["raised"]))
        p.drawRoundedRect(th, 8, 8)
        if self.hasFocus():
            p.setPen(QPen(QColor(C["accent"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(th, 8, 8)
        p.setFont(self.font())
        fm = QFontMetrics(self.font())
        for k, (l, w, t, ic) in enumerate(zip(self._lefts(), ws, self.options, self.icons)):
            sel = k == self._i
            col = C["ink"] if sel else (C["ink"] if k == self._hover else C["ink2"])
            tw = fm.horizontalAdvance(t) + (22 if ic else 0)
            x = l + (w - tw) / 2
            if ic:
                p.drawPixmap(QPointF(x, r.center().y() - 8), pixmap(ic, C["accent"] if sel else col, 16))
                x += 22
            p.setPen(QColor(col))
            p.drawText(QRectF(x, 0, tw, r.height()), Qt.AlignVCenter | Qt.AlignLeft, t)
        p.end()


# ================================================================================================ NavRail
class NavRail(QWidget):
    """Thanh điều hướng. Mỗi mục gắn với một trang; mục thuộc nhóm "Nâng cao" chỉ hiện khi bật chế độ nâng cao.
    setCurrentRow / currentRow / currentRowChanged làm việc theo chỉ số TRANG (không phải vị trí hàng)."""
    currentRowChanged = pyqtSignal(int)
    ROW = 40
    GAP = 2
    HEAD = 34

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: List[Tuple[str, str, int, bool]] = []   # (biểu tượng, nhãn, trang, nâng cao)
        self.advanced = False
        self._cur = -1
        self._y = 0.0
        self._ind = 1.0       # độ hiện của khối chọn (ẩn khi trang hiện tại không có trên thanh)
        self._hover = -1
        self._a = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.font_n = qfont(9.75, 500)
        self.font_s = qfont(9.75, 600)
        self.font_h = qfont(8.5, 500)

    # ---- dữ liệu
    def addItem(self, icon_name: str, text: str, page: Optional[int] = None, advanced: bool = False):
        self.items.append((icon_name, text, len(self.items) if page is None else page, advanced))
        self._relayout()

    def set_advanced(self, on: bool):
        self.advanced = on
        self._relayout()
        self._y = self._row_y(self._cur) if self._row_y(self._cur) is not None else self._y
        self.update()

    def _rows(self):
        """Danh sách (y, item) theo thứ tự hiển thị; chèn tiêu đề nhóm 'Nâng cao' trước mục nâng cao đầu tiên."""
        out, y, head = [], 0.0, False
        for it in self.items:
            if it[3] and not self.advanced:
                continue
            if it[3] and not head:
                head = True
                out.append((y, None))
                y += self.HEAD
            out.append((y, it))
            y += self.ROW + self.GAP
        return out, y

    def _relayout(self):
        _, h = self._rows()
        self.setFixedHeight(int(h))
        self.update()

    def _row_y(self, page):
        for y, it in self._rows()[0]:
            if it is not None and it[2] == page:
                return y
        return None

    def count(self):
        return len(self.items)

    def currentRow(self):
        return self._cur

    def setCurrentRow(self, page: int):
        if page == self._cur:
            return
        first = self._cur < 0
        self._cur = page
        ty = self._row_y(page)
        if self._a is not None:
            try:
                self._a.stop()
            except RuntimeError:
                pass
        if ty is None:
            self._ind = 0.0
        else:
            if first or not self.isVisible() or self._ind == 0.0:
                self._y = ty
                self._ind = 1.0
                self.update()
            else:
                self._a = anim(self, self._y, ty, 260, lambda v: (setattr(self, "_y", v), self.update()))
        self.update()
        self.currentRowChanged.emit(page)

    # ---- tương tác
    def _hit(self, y):
        for ry, it in self._rows()[0]:
            if it is not None and ry <= y < ry + self.ROW:
                return it[2]
        return -1

    def mouseMoveEvent(self, e):
        h = self._hit(e.pos().y())
        self.setCursor(Qt.PointingHandCursor if h >= 0 else Qt.ArrowCursor)
        if h != self._hover:
            self._hover = h
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        k = self._hit(e.pos().y())
        if k >= 0:
            self.setCurrentRow(k)

    def keyPressEvent(self, e):
        pages = [it[2] for _, it in self._rows()[0] if it is not None]
        if self._cur in pages and e.key() in (Qt.Key_Down, Qt.Key_Up):
            k = pages.index(self._cur) + (1 if e.key() == Qt.Key_Down else -1)
            if 0 <= k < len(pages):
                self.setCurrentRow(pages[k])
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        rows, _ = self._rows()
        for y, it in rows:
            if it is None:
                p.setPen(QPen(QColor(C["line"]), 1))
                p.drawLine(QPointF(12, y + 10), QPointF(w - 12, y + 10))
                p.setFont(self.font_h)
                p.setPen(QColor(C["ink3"]))
                p.drawText(QRectF(18, y + 12, w - 20, self.HEAD - 12), Qt.AlignVCenter | Qt.AlignLeft, "Nâng cao")
                continue
            if it[2] == self._hover and it[2] != self._cur:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#DDE4E1"))
                p.drawRoundedRect(QRectF(0, y, w, self.ROW), 9, 9)
        if self._cur >= 0 and self._row_y(self._cur) is not None:
            r = QRectF(0.5, self._y + 0.5, w - 1, self.ROW - 1)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 14))
            p.drawRoundedRect(r.translated(0, 1), 9, 9)
            p.setBrush(QColor(C["raised"]))
            p.setPen(QPen(QColor(C["line"]), 1))
            p.drawRoundedRect(r, 9, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["accent"]))
            p.drawRoundedRect(QRectF(7, self._y + 12, 3, self.ROW - 24), 1.5, 1.5)
        for y, it in rows:
            if it is None:
                continue
            ic, text, page, _adv = it
            sel = page == self._cur
            col = C["accent"] if sel else C["ink2"]
            p.drawPixmap(QPointF(18, y + (self.ROW - 18) / 2), pixmap(ic, col, 18))
            p.setPen(QColor(C["ink"] if (sel or page == self._hover) else C["ink2"]))
            p.setFont(self.font_s if sel else self.font_n)
            p.drawText(QRectF(46, y, w - 50, self.ROW), Qt.AlignVCenter | Qt.AlignLeft, text)
        p.end()


class Switch(QAbstractButton):
    """Công tắc bật/tắt có nhãn; núm trượt mượt khi đổi trạng thái."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(qfont(9.25, 500))
        self._t = 0.0
        self._a = None
        self.toggled.connect(self._go)

    def _go(self, on):
        if self._a is not None:
            try:
                self._a.stop()
            except RuntimeError:
                pass
        if self.isVisible():
            self._a = anim(self, self._t, 1.0 if on else 0.0, 200, lambda v: (setattr(self, "_t", v), self.update()))
        else:
            self._t = 1.0 if on else 0.0

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self.text()) + 100, 40)

    def paintEvent(self, _):
        """Biểu tượng và nhãn thẳng cột với các mục điều hướng; công tắc nằm sát mép phải."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        on = self.isChecked()
        p.drawPixmap(QPointF(18, h / 2 - 9), pixmap(getattr(self, "icon_name", "layers"),
                                                     C["accent"] if on else C["ink2"], 18))
        p.setFont(self.font())
        p.setPen(QColor(C["ink"] if on else C["ink2"]))
        p.drawText(QRectF(46, 0, w - 46 - 48, h), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        tr = QRectF(w - 44, h / 2 - 9, 32, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(mix("#C9D2CE", C["accent"], self._t))
        p.drawRoundedRect(tr, 9, 9)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(tr.left() + 9 + 14 * self._t, tr.center().y()), 7, 7)
        if self.hasFocus():
            p.setPen(QPen(QColor(C["accent"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(tr.adjusted(-2, -2, 2, 2), 11, 11)
        p.end()


# ================================================================================================ trạng thái bước
STATE_COLOR = {"ok": C["accent"], "warn": "#C98208", "err": C["err"], "todo": C["line_strong"]}


def draw_node(p: QPainter, c: QPointF, r: float, state: str, label: str = ""):
    """Nút tròn của một điểm dừng/bước: rỗng khi chưa làm, đặc kèm ký hiệu khi đã có trạng thái."""
    if state == "todo":
        p.setPen(QPen(QColor(C["line_strong"]), 2))
        p.setBrush(QColor(C["raised"]))
        p.drawEllipse(c, r, r)
        if label:
            p.setPen(QColor(C["ink3"]))
            p.setFont(qfont(max(6.5, r * 0.62), 600))
            p.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignCenter, label)
        return
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(STATE_COLOR[state]))
    p.drawEllipse(c, r, r)
    pen = QPen(QColor("#FFFFFF"), max(1.6, r * 0.2), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = r * 0.42
    if state == "ok":
        path = QPainterPath(QPointF(c.x() - s, c.y() + 0.05 * r))
        path.lineTo(c.x() - s * 0.25, c.y() + s * 0.75)
        path.lineTo(c.x() + s, c.y() - s * 0.65)
        p.drawPath(path)
    elif state == "warn":
        p.drawLine(QPointF(c.x(), c.y() - s), QPointF(c.x(), c.y() + s * 0.2))
        p.drawPoint(QPointF(c.x(), c.y() + s * 0.85))
    else:
        p.drawLine(QPointF(c.x() - s * 0.8, c.y() - s * 0.8), QPointF(c.x() + s * 0.8, c.y() + s * 0.8))
        p.drawLine(QPointF(c.x() + s * 0.8, c.y() - s * 0.8), QPointF(c.x() - s * 0.8, c.y() + s * 0.8))


class ElideLabel(QLabel):
    """Nhãn một dòng: thiếu chỗ thì rút gọn bằng dấu ba chấm, rê chuột để xem đủ chữ."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setText(text)

    def setText(self, text: str):
        self._full = text
        self._fit()
        self.updateGeometry()

    def _fit(self):
        shown = QFontMetrics(self.font()).elidedText(self._full, Qt.ElideRight, max(0, self.width()))
        if shown != self.text():
            super().setText(shown)
        self.setToolTip(self._full if shown != self._full else "")

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self._full) + 2, super().sizeHint().height())

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()


class RouteStepper(QWidget):
    """Thanh tiến trình các bước, vẽ như một tuyến có điểm dừng. Bấm vào điểm dừng để mở trang tương ứng.

    Cửa sổ hẹp thì đoạn nối ngắn lại; hẹp nữa thì chỉ bước đang tới có chữ, tên các bước khác hiện khi rê chuột."""
    clicked = pyqtSignal(str)
    R = 8.5
    GAP = 30
    GAP_MIN = 18

    def __init__(self, stops: Sequence[Tuple[str, str]], parent=None):
        super().__init__(parent)
        self.stops = list(stops)
        self.states: Dict[str, str] = {k: "todo" for k, _ in self.stops}
        self.tips: Dict[str, str] = {}
        self._prog = 0.0
        self._a = None
        self._hover = -1
        self.setFont(qfont(9, 500))
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def _text_widths(self):
        fm = QFontMetrics(self.font())
        return [fm.horizontalAdvance(label) for _k, label in self.stops]

    def _place(self, widths, gap):
        """Vị trí từng bước: (tâm nút, chỗ bắt đầu chữ, độ rộng chữ); độ rộng 0 là bước không ghi chữ."""
        out, x = [], self.R + 2
        for tw in widths:
            tx = x + self.R + (7 if tw else -2)
            out.append((x, tx, tw))
            x = tx + tw + gap + self.R
        return out

    @staticmethod
    def _span(place) -> int:
        return int(math.ceil(place[-1][1] + place[-1][2] + 4))

    def _layout(self):
        widths = self._text_widths()
        full = self._place(widths, self.GAP)
        over = self._span(full) - self.width()
        if over <= 0:
            return full
        gap = self.GAP - over / (len(widths) - 1)
        if gap >= self.GAP_MIN:
            return self._place(widths, gap)
        now = next((i for i, (k, _) in enumerate(self.stops) if self.states[k] not in ("ok", "warn")), len(widths) - 1)
        return self._place([tw if i == now else 0 for i, tw in enumerate(widths)], self.GAP)

    def sizeHint(self):
        return QSize(self._span(self._place(self._text_widths(), self.GAP)), 36)

    def minimumSizeHint(self):
        return QSize(self._span(self._place([0] * (len(self.stops) - 1) + [max(self._text_widths())], self.GAP)), 36)

    def set_state(self, key: str, state: str, tip: str = ""):
        self.states[key] = state
        self.tips[key] = tip
        n = 0
        for k, _ in self.stops:
            if self.states.get(k) in ("ok", "warn"):
                n += 1
            else:
                break
        target = max(0.0, n - 1.0)
        if abs(target - self._prog) > 1e-6:
            if self._a is not None:
                try:
                    self._a.stop()
                except RuntimeError:
                    pass
            self._a = anim(self, self._prog, target, 520, lambda v: (setattr(self, "_prog", v), self.update()),
                           QEasingCurve.InOutCubic)
        self.update()

    def _hit(self, pos) -> int:
        for i, (cx, tx, tw) in enumerate(self._layout()):
            if cx - self.R - 4 <= pos.x() <= tx + tw + 4:
                return i
        return -1

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            i = self._hit(e.pos())
            key, label = self.stops[i] if i >= 0 else ("", "")
            tip = self.tips.get(key, "")
            if i >= 0 and not self._layout()[i][2]:         # bước đang không ghi chữ: báo tên bước
                tip = f"{label}: {tip}" if tip else label
            if tip:
                QToolTip.showText(e.globalPos(), tip, self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)

    def mouseMoveEvent(self, e):
        h = self._hit(e.pos())
        if h != self._hover:
            self._hover = h
            self.setCursor(Qt.PointingHandCursor if h >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._hit(e.pos())
        if i >= 0:
            self.clicked.emit(self.stops[i][0])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lay = self._layout()
        cy = self.height() / 2
        # đoạn nối
        for i in range(len(lay) - 1):
            x0 = lay[i][1] + lay[i][2] + 8
            x1 = lay[i + 1][0] - self.R - 6
            p.setPen(QPen(QColor(C["line_strong"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x0, cy), QPointF(x1, cy))
            f = max(0.0, min(1.0, self._prog - i))
            if f > 0:
                p.setPen(QPen(QColor(C["accent"]), 2.5, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(x0, cy), QPointF(x0 + (x1 - x0) * f, cy))
        for i, ((k, label), (cx, tx, tw)) in enumerate(zip(self.stops, lay)):
            st = self.states.get(k, "todo")
            draw_node(p, QPointF(cx, cy), self.R, st, str(i + 1))
            if not tw:
                continue
            p.setFont(self.font())
            p.setPen(QColor(C["ink"] if (st != "todo" or i == self._hover) else C["ink2"]))
            p.drawText(QRectF(tx, 0, tw + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, label)
            if i == self._hover:
                p.setPen(QPen(QColor(C["ink3"]), 1))
                p.drawLine(QPointF(tx, cy + 10), QPointF(tx + tw, cy + 10))
        p.end()


class WorkflowStep(QWidget):
    """Một bước của tuyến quy trình dọc (trang Tổng quan): nút trạng thái nối với bước trước/sau."""
    GUTTER = 44

    def __init__(self, number: int, title: str, first=False, last=False, parent=None):
        super().__init__(parent)
        self.number, self.first, self.last = number, first, last
        self.state = "todo"
        self.prev_done = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(self.GUTTER + 8, 10, 4, 14)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("h3")
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        col.addWidget(self.title)
        col.addWidget(self.status)
        lay.addLayout(col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)
        self.setMinimumHeight(62)

    def add_action(self, b: QWidget):
        self.actions.addWidget(b, 0, Qt.AlignVCenter)

    def set(self, state: str, status: str, prev_done: bool):
        self.state, self.prev_done = state, prev_done
        self.status.setText(status)
        # chỉ hiện dòng trạng thái khi có lỗi cần người dùng xử lý
        self.status.setVisible(state == "err" and bool(status))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x, cy, r = 22.0, 24.0, 12.0
        done = self.state in ("ok", "warn")
        if not self.first:
            p.setPen(QPen(QColor(C["accent"] if self.prev_done and done else C["line"]), 2.5))
            p.drawLine(QPointF(x, 0), QPointF(x, cy - r - 3))
        if not self.last:
            p.setPen(QPen(QColor(C["accent"] if done else C["line"]), 2.5))
            p.drawLine(QPointF(x, cy + r + 3), QPointF(x, self.height()))
        draw_node(p, QPointF(x, cy), r, self.state, str(self.number))
        p.end()


# ================================================================================================ số liệu
_NUM = re.compile(r"^(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(.*)$")


def _parse_vn(text: str):
    """'3.736,7 kg' -> (3736.7, 1, ' kg'); không phải số (hoặc giờ dạng 09:05) -> None."""
    m = _NUM.match(text or "")
    if not m or m.group(3).startswith(":"):
        return None
    nd = len(m.group(2) or "")
    val = float(m.group(1).replace(".", "") + ("." + m.group(2) if m.group(2) else ""))
    return val, nd, m.group(3)


def _fmt_vn(v: float, nd: int) -> str:
    return f"{v:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


class StatCell(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(3)
        self.title = QLabel(title)
        self.title.setObjectName("statLabel")
        self.value = QLabel("–")
        self.value.setObjectName("statValue")
        self.sub = QLabel("")
        self.sub.setObjectName("statSub")
        self.sub.setWordWrap(True)
        v.addWidget(self.title)
        v.addWidget(self.value)
        v.addWidget(self.sub)
        self.sub.setVisible(False)   # chỉ giữ nhãn và con số, không thêm dòng chú thích nhỏ
        v.addStretch(1)
        self._tone = None

    def set(self, value: str, sub: str = "", tone: Optional[str] = None):
        changed = value != self.value.text()
        self.sub.setText(sub)
        self.set_tone(tone)
        if getattr(self, "_count", None) is not None:
            try:
                self._count.stop()
            except RuntimeError:
                pass
            self._count = None
        num = _parse_vn(value)
        if changed and self.isVisible() and num is not None:
            target, nd, rest = num
            old = _parse_vn(self.value.text())
            start = old[0] if (old and old[2] == rest) else 0.0
            self.value.setText(_fmt_vn(start, nd) + rest)
            self._count = anim(self, start, target, 650,
                               lambda v: self.value.setText(_fmt_vn(v, nd) + rest), QEasingCurve.OutCubic,
                               on_done=lambda: self.value.setText(value))
        else:
            self.value.setText(value)
            if changed and self.isVisible():
                fade_widget(self.value, 0.15, 320)

    def set_tone(self, tone: Optional[str]):
        col = {"ok": C["accent"], "warn": C["warn"], "err": C["err"]}.get(tone or "")
        self.value.setStyleSheet(f"color: {col};" if col else "")


class StatStrip(QFrame):
    """Dải số liệu: các ô cùng một khung, phân cách bằng đường mảnh (không phải nhiều thẻ rời có bóng)."""

    def __init__(self, items: Sequence[Tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setObjectName("strip")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.cells: Dict[str, StatCell] = {}
        for k, (key, title) in enumerate(items):
            if k:
                sep = QFrame()
                sep.setObjectName("vsep")
                sep.setFixedWidth(1)
                h.addWidget(sep)
            c = StatCell(title)
            self.cells[key] = c
            h.addWidget(c, 1)

    def __getitem__(self, key) -> StatCell:
        return self.cells[key]

    def values(self):
        return self.cells.values()


# ================================================================================================ tuyến của một xe
class RouteStrip(QWidget):
    """Thứ tự ghé của một xe: đường màu của xe, kho là ô vuông, điểm giao là vòng tròn; đơn trễ viền đỏ.
    Tự xuống dòng khi tuyến dài. Đường được vẽ dần khi xuất hiện lần đầu."""
    MIN_STEP = 50
    ROW_H = 44

    def __init__(self, stops: Sequence[Tuple[str, str, bool]], color: str, parent=None):
        super().__init__(parent)
        self.stops = list(stops)
        self.color = color
        self._t = 1.0
        self._shown = False
        sp = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self.f_lab = qfont(8, 500)
        self.f_dep = qfont(8, 700)

    def _per_row(self, w: int) -> int:
        return max(2, int((w - 24) // self.MIN_STEP) + 1)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        n = len(self.stops)
        per = self._per_row(w)
        rows = 1 if n <= per else math.ceil((n - 1) / (per - 1))
        return rows * self.ROW_H

    def sizeHint(self):
        return QSize(360, self.heightForWidth(360))

    def showEvent(self, e):
        if not self._shown:
            self._shown = True
            self._t = 0.0
            anim(self, 0.0, 1.0, 700, lambda v: (setattr(self, "_t", v), self.update()), QEasingCurve.OutQuart)
        super().showEvent(e)

    def paintEvent(self, _):
        n = len(self.stops)
        if n < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        per = self._per_row(w)
        pad = 12
        # chia các điểm vào các hàng; hàng sau bắt đầu bằng điểm cuối của hàng trước
        rows: List[List[int]] = []
        if n <= per:
            rows = [list(range(n))]
        else:
            i = 0
            while i < n - 1:
                rows.append(list(range(i, min(n, i + per))))
                i += per - 1
        step = min(96.0, (w - 2 * pad) / max(1, (min(n, per) - 1)))
        # hàng sau bắt đầu bằng điểm cuối của hàng trước (vẽ lại ở đầu hàng mới)
        segs = []
        for ri, row in enumerate(rows):
            y = ri * self.ROW_H + 12
            pts = [QPointF(pad + j * step, y) for j in range(len(row))]
            segs.append(pts)
        total = sum(len(s) - 1 for s in segs)
        drawn = self._t * total
        col = QColor(self.color)
        k = 0
        for ri, pts in enumerate(segs):
            for j in range(len(pts) - 1):
                f = max(0.0, min(1.0, drawn - k))
                k += 1
                if f <= 0:
                    continue
                a, b = pts[j], pts[j + 1]
                p.setPen(QPen(col, 4, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, QPointF(a.x() + (b.x() - a.x()) * f, a.y()))
            if ri < len(segs) - 1:
                # nối xuống hàng sau bằng nét đứt mảnh
                p.setPen(QPen(col, 1.5, Qt.DotLine))
                p.drawLine(QPointF(pts[-1].x() + 8, pts[-1].y()), QPointF(w - 4, pts[-1].y()))
                p.drawLine(QPointF(2, segs[ri + 1][0].y()), QPointF(segs[ri + 1][0].x() - 8, segs[ri + 1][0].y()))
        # điểm dừng
        k = 0
        for ri, row in enumerate(rows):
            for j, idx in enumerate(row):
                c = segs[ri][j]
                reached = (k + j) <= drawn + 0.01
                code, kind, late = self.stops[idx]
                op = 1.0 if (self._t >= 1 or reached) else 0.2
                p.setOpacity(op)
                if kind == "depot":
                    p.setPen(Qt.NoPen)
                    p.setBrush(col)
                    p.drawRoundedRect(QRectF(c.x() - 7, c.y() - 7, 14, 14), 3.5, 3.5)
                    p.setBrush(QColor("#FFFFFF"))
                    p.drawRoundedRect(QRectF(c.x() - 2.5, c.y() - 2.5, 5, 5), 1.2, 1.2)
                else:
                    p.setPen(QPen(QColor(C["err"]) if late else col, 2.6))
                    p.setBrush(QColor("#FFFFFF"))
                    p.drawEllipse(c, 5.5, 5.5)
                p.setFont(self.f_dep if kind == "depot" else self.f_lab)
                p.setPen(QColor(C["err"] if late else (C["ink"] if kind == "depot" else C["ink2"])))
                p.drawText(QRectF(c.x() - 26, c.y() + 9, 52, 16), Qt.AlignHCenter | Qt.AlignTop, code)
                p.setOpacity(1.0)
            k += len(row) - 1
        p.end()


class Meter(QWidget):
    """Mức sử dụng (tải trọng/thể tích): nhãn trái, số phải, thanh mảnh chạy lên khi xuất hiện."""

    def __init__(self, label: str, value_text: str, pct: float, delay: int = 0, parent=None):
        super().__init__(parent)
        self.label, self.value_text, self.pct = label, value_text, pct
        self._v = 0.0
        self._delay = delay
        self._shown = False
        self.setFixedHeight(30)
        self.f1 = qfont(8.5, 400)
        self.f2 = qfont(8.5, 600)
        self.color = C["accent"] if pct < 85 else ("#C98208" if pct <= 100 else C["err"])

    def showEvent(self, e):
        if not self._shown:
            self._shown = True
            t = QTimer(self)              # thuộc về thanh này nên bị hủy theo khi lập lại kế hoạch
            t.setSingleShot(True)
            t.timeout.connect(self._grow)
            t.start(self._delay)
        super().showEvent(e)

    def _grow(self):
        anim(self, 0.0, min(100.0, self.pct), 750, lambda v: (setattr(self, "_v", v), self.update()),
             QEasingCurve.OutQuart)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setFont(self.f1)
        p.setPen(QColor(C["ink2"]))
        p.drawText(QRectF(0, 0, w, 16), Qt.AlignLeft | Qt.AlignVCenter, self.label)
        p.setFont(self.f2)
        p.setPen(QColor(C["ink"] if self.pct <= 100 else C["err"]))
        p.drawText(QRectF(0, 0, w, 16), Qt.AlignRight | Qt.AlignVCenter, self.value_text)
        track = QRectF(0, 21, w, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E4EAE7"))
        p.drawRoundedRect(track, 3, 3)
        if self._v > 0:
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(QRectF(0, 21, max(6.0, w * self._v / 100), 6), 3, 3)
        p.end()


# ================================================================================================ thông báo
class Toast(QFrame):
    """Thông báo ngắn ở góc dưới bên phải cửa sổ: trượt lên và hiện dần, tự ẩn."""
    _current = None

    @classmethod
    def show_message(cls, parent: QWidget, text: str, kind: str = "ok", ms: int = 3600):
        old = cls._current
        if old is not None and not sip.isdeleted(old):
            old._dispose()
        t = cls(parent, text, kind)
        cls._current = t
        t._run(ms)
        return t

    def __init__(self, parent, text, kind):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setStyleSheet(f"QFrame{{background:{C['primary']};border-radius:12px;}}"
                           "QLabel{color:#F3F6F5;background:transparent;}")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 11, 16, 11)
        h.setSpacing(10)
        ic = QLabel()
        col = {"ok": "#5FD3A9", "warn": "#F4B740", "err": "#FF8A7A", "info": "#9EC5F7"}.get(kind, "#5FD3A9")
        ic.setPixmap(pixmap({"ok": "ok", "warn": "alert", "err": "alert", "info": "info"}.get(kind, "info"), col, 18))
        h.addWidget(ic, 0, Qt.AlignTop)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setFont(qfont(9.25, 500))
        lab.setMaximumWidth(380)
        h.addWidget(lab, 1)
        self.adjustSize()
        self.eff = QGraphicsOpacityEffect(self)
        self.eff.setOpacity(0.0)
        self.setGraphicsEffect(self.eff)
        self._left = 1.0
        self._col = col

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(self._col)
        c.setAlpha(170)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        w = (self.width() - 24) * self._left
        p.drawRoundedRect(QRectF(12, self.height() - 4, max(0.0, w), 2), 1, 1)
        p.end()

    def _place(self, dy=0.0):
        par = self.parentWidget()
        x = par.width() - self.width() - 28
        y = par.height() - self.height() - 40 + dy
        self.move(int(x), int(y))

    # Mọi hiệu ứng và hẹn giờ đều là con của chính thông báo và gọi về phương thức (không dùng lambda giữ self),
    # nên khi thông báo bị xóa thì chúng bị xóa theo. Bản cũ dùng QTimer.singleShot + lambda: khi nhiều thông báo
    # nối nhau (ví dụ chuyển định dạng tệp rồi tải lại), hiệu ứng có thể gọi vào thông báo đã xóa và làm sập ứng
    # dụng (bộ kiểm thử giao diện tests/ui_kiem_thu.py phát hiện).
    def _run(self, ms):
        self._place(18)
        self.show()
        self.raise_()
        self._anims = [anim(self, 0.0, 1.0, 260, self._step_in),
                       anim(self, 1.0, 0.0, ms, self._step_bar, QEasingCurve.Linear)]
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._out)
        self._timer.start(ms)
        self._leaving = False

    def _step_in(self, v):
        self.eff.setOpacity(v)
        self._place(18 * (1 - v))

    def _step_bar(self, v):
        self._left = v
        self.update()

    def _step_out(self, v):
        self.eff.setOpacity(v)

    def _out(self):
        if sip.isdeleted(self) or getattr(self, "_leaving", True):
            return
        self._leaving = True
        self._anims.append(anim(self, 1.0, 0.0, 220, self._step_out, on_done=self._dispose))

    def _dispose(self):
        """Dừng mọi hiệu ứng, ẩn rồi xóa thông báo."""
        if sip.isdeleted(self):
            return
        self._leaving = True
        try:
            self._timer.stop()
        except (AttributeError, RuntimeError):
            pass
        for a in getattr(self, "_anims", []):
            try:
                if not sip.isdeleted(a):
                    a.valueChanged.disconnect()
                    a.stop()
            except (RuntimeError, TypeError):
                pass
        self._anims = []
        self.hide()
        if Toast._current is self:
            Toast._current = None
        self.deleteLater()

    def mousePressEvent(self, e):
        self._out()


# ================================================================================================ trạng thái trống
class EmptyState(QWidget):
    def __init__(self, icon_name: str, title: str, text: str, action: Optional[Button] = None, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 40, 24, 40)
        v.setSpacing(8)
        v.addStretch(1)
        v.addWidget(Illustration("bars" if icon_name == "stats" else "route"), 0, Qt.AlignHCenter)
        v.addSpacing(10)
        t = QLabel(title)
        t.setObjectName("h2")
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        self.text = QLabel(text)
        self.text.setObjectName("muted")
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setWordWrap(True)
        self.text.setFixedWidth(460)
        self.text.setMinimumHeight(self.text.heightForWidth(460) + 4)
        v.addWidget(self.text, 0, Qt.AlignHCenter)
        if action is not None:
            v.addSpacing(8)
            v.addWidget(action, 0, Qt.AlignHCenter)
        v.addStretch(2)


def pill(text: str, tone: str = "muted") -> QLabel:
    lab = QLabel(text)
    lab.setObjectName({"ok": "pillOk", "warn": "pillWarn", "err": "pillErr", "info": "pillInfo"}.get(tone, "pillMuted"))
    return lab


def hline() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background:{C['line']};border:none;")
    return f


# ================================================================================================ chiều sâu và minh họa
def soft_shadow(p: QPainter, r: QRectF, radius: float, strength: float = 1.0, dy: float = 6.0, layers: int = 7):
    """Bóng mềm nhiều lớp, vẽ tay (không dùng QGraphicsEffect để không ảnh hưởng bản đồ web)."""
    p.save()
    p.setPen(Qt.NoPen)
    for i in range(layers, 0, -1):
        a = int(strength * 9 * (1 - i / (layers + 1)) ** 1.6)
        if a <= 0:
            continue
        p.setBrush(QColor(20, 32, 29, a))
        g = i * 1.6
        p.drawRoundedRect(r.adjusted(-g, -g + dy * 0.5, g, g + dy * (i / layers)), radius + g, radius + g)
    p.restore()


class ShadowHost(QWidget):
    """Nền cửa sổ: tô màu nền và vẽ bóng mềm dưới tờ nội dung."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.target: Optional[QWidget] = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(C["canvas"]))
        t = self.target
        if t is not None and t.isVisible():
            tl = t.mapTo(self, t.rect().topLeft())
            r = QRectF(tl.x(), tl.y(), t.width(), t.height()).adjusted(1, 1, -1, -1)
            soft_shadow(p, r, 14, 0.9, 8)
        p.end()


class HoverCard(QFrame):
    """Thẻ vẽ tay: khi rê chuột, bóng đậm dần và viền ngả sang màu nhận diện (ví dụ màu của xe).
    Bấm vào thẻ gọi on_click."""

    def __init__(self, tint: str = None, on_click=None, parent=None):
        super().__init__(parent)
        self.tint = tint or C["accent"]
        self.on_click = on_click
        self._h = 0.0
        self._a = None
        self.setAttribute(Qt.WA_Hover, True)
        if on_click:
            self.setCursor(Qt.PointingHandCursor)

    def _go(self, target, ms):
        if self._a is not None:
            try:
                self._a.stop()
            except RuntimeError:
                pass
        self._a = anim(self, self._h, target, ms, lambda v: (setattr(self, "_h", v), self.update()))

    def enterEvent(self, e):
        self._go(1.0, 180)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._go(0.0, 260)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.on_click and e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.on_click()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(5, 3, -5, -8)
        soft_shadow(p, r, 12, 0.35 + 0.9 * self._h, 3 + 5 * self._h, 6)
        p.setBrush(QColor(C["raised"]))
        p.setPen(QPen(mix(C["line"], self.tint, 0.55 * self._h), 1 + 0.2 * self._h))
        p.drawRoundedRect(r, 12, 12)
        p.end()

    def content_margins(self):
        return (5 + 16, 3 + 14, 5 + 16, 8 + 12)


class ChoiceCard(QWidget):
    """Lựa chọn dạng thẻ: bấm vào bất kỳ đâu trên thẻ để bật/tắt; nền và viền chuyển màu mượt."""

    def __init__(self, title: str, desc: str, parent=None):
        super().__init__(parent)
        self.check = QCheckBox(title)
        from .theme import _css_font
        self.check.setStyleSheet(f"QCheckBox {{ background: transparent; font-size: 10pt; {_css_font(600)} }}")
        self.desc = QLabel(desc)
        self.desc.setObjectName("muted")
        self.desc.setWordWrap(True)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        v.addWidget(self.check)
        v.addWidget(self.desc)
        v.addStretch(1)
        self.desc.setContentsMargins(26, 0, 0, 0)
        self._t = 0.0
        self._h = 0.0
        self._a = None
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.check.toggled.connect(self._toggled)

    def _toggled(self, on):
        if self._a is not None:
            try:
                self._a.stop()
            except RuntimeError:
                pass
        self._a = anim(self, self._t, 1.0 if on else 0.0, 220, lambda v: (setattr(self, "_t", v), self.update()))

    def showEvent(self, e):
        self._t = 1.0 if self.check.isChecked() else 0.0
        super().showEvent(e)

    def enterEvent(self, e):
        self._h = 1.0
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._h = 0.0
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.check.isEnabled() and e.button() == Qt.LeftButton:
            self.check.toggle()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if not self.check.isEnabled():
            p.setOpacity(0.55)
        bg = mix(C["raised"], "#F2FAF7", self._t)
        p.setBrush(bg)
        border = mix(mix(C["line"], "#B4C0BB", self._h * (1 - self._t)).name(), C["accent"], self._t)
        p.setPen(QPen(border, 1 + 0.5 * self._t))
        p.drawRoundedRect(r, 12, 12)
        p.end()


class ProgressLine(QWidget):
    """Thanh tiến trình mảnh. setRange(0, 0) = đang chạy: một vệt màu chạy qua lại."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(6)
        self._lo, self._hi, self._val = 0, 1, 0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def setRange(self, lo, hi):
        self._lo, self._hi = lo, hi
        if lo == hi == 0:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def setValue(self, v):
        self._val = v
        self.update()

    def setTextVisible(self, _):
        pass

    def _tick(self):
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E4EAE7"))
        p.drawRoundedRect(QRectF(0, 0, w, h), 3, 3)
        p.setBrush(QColor(C["accent"]))
        if self._lo == self._hi == 0:
            x = (self._phase * 1.6 - 0.3) * w
            seg = w * 0.3 * (0.6 + 0.4 * math.sin(self._phase * math.pi))
            p.setClipRect(QRectF(0, 0, w, h))
            p.drawRoundedRect(QRectF(x, 0, seg, h), 3, 3)
        elif self._hi > self._lo and self._val > self._lo:
            f = (self._val - self._lo) / (self._hi - self._lo)
            p.drawRoundedRect(QRectF(0, 0, w * f, h), 3, 3)
        p.end()


class Illustration(QWidget):
    """Minh họa cho màn hình trống: một mảnh bản đồ có tuyến nét đứt nối kho với các điểm giao,
    hoặc một biểu đồ cột cách điệu."""

    def __init__(self, kind: str = "route", parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(240, 132)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(8, 4, 224, 118)
        soft_shadow(p, r, 16, 0.6, 5, 6)
        p.setBrush(QColor(C["raised"]))
        p.setPen(QPen(QColor(C["line"]), 1))
        p.drawRoundedRect(r, 16, 16)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(r.adjusted(1, 1, -1, -1), 15, 15)
        p.setClipPath(clip)
        if self.kind == "bars":
            p.setPen(QPen(QColor("#EDF1EF"), 1))
            for y in (40, 62, 84, 106):
                p.drawLine(QPointF(24, y), QPointF(216, y))
            vals = [(0.55, C["ink3"]), (0.8, C["accent"]), (0.3, C["ink3"]), (0.62, C["accent"]),
                    (0.45, C["ink3"]), (0.9, C["accent"])]
            for i, (v, col) in enumerate(vals):
                x = 34 + i * 30
                hgt = 70 * v
                c = QColor(col)
                c.setAlpha(200 if col == C["accent"] else 110)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawRoundedRect(QRectF(x, 106 - hgt, 18, hgt), 4, 4)
        else:
            # đường phố mờ
            p.setPen(QPen(QColor("#EEF2F0"), 9, Qt.SolidLine, Qt.RoundCap))
            road = QPainterPath(QPointF(0, 92))
            road.cubicTo(60, 70, 110, 120, 240, 60)
            p.drawPath(road)
            p.drawLine(QPointF(150, 0), QPointF(176, 140))
            p.setPen(QPen(QColor("#F2F5F3"), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, 34), QPointF(240, 46))
            # tuyến nét đứt
            pts = [QPointF(44, 88), QPointF(92, 42), QPointF(146, 76), QPointF(196, 40)]
            path = QPainterPath(pts[0])
            path.cubicTo(52, 60, 70, 44, pts[1].x(), pts[1].y())
            path.cubicTo(118, 40, 120, 80, pts[2].x(), pts[2].y())
            path.cubicTo(170, 72, 176, 44, pts[3].x(), pts[3].y())
            pen = QPen(QColor(C["accent"]), 2.4, Qt.CustomDashLine, Qt.RoundCap)
            pen.setDashPattern([2.5, 3])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            # kho
            c0 = pts[0]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["primary"]))
            p.drawRoundedRect(QRectF(c0.x() - 9, c0.y() - 9, 18, 18), 5, 5)
            p.setBrush(QColor("#7FE0BD"))
            p.drawRoundedRect(QRectF(c0.x() - 3, c0.y() - 3, 6, 6), 1.5, 1.5)
            # điểm giao dạng ghim
            for c, col in zip(pts[1:], ("#2563A8", "#D1495B", C["accent"])):
                pin = QPainterPath()
                pin.moveTo(c.x(), c.y() + 2)
                pin.cubicTo(c.x() - 9, c.y() - 8, c.x() - 9, c.y() - 20, c.x(), c.y() - 20)
                pin.cubicTo(c.x() + 9, c.y() - 20, c.x() + 9, c.y() - 8, c.x(), c.y() + 2)
                p.setBrush(QColor(col))
                p.drawPath(pin)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(c.x(), c.y() - 12), 3, 3)
        p.restore()
        p.end()


# ================================================================================================ nhãn trạng thái trong bảng
PILL_TONES = {"TRỄ": "err", "Đúng hạn": "ok", "ĐẠT": "ok", "Đạt": "ok", "KHÔNG ĐẠT": "err", "ERROR": "err", "WARNING": "warn",
              "INFO": "info"}
_PILL_COL = {"ok": (C["accent_soft"], C["accent_ink"]), "err": (C["err_soft"], "#8F1D14"),
             "warn": (C["warn_soft"], "#7A4700"), "info": ("#E3ECF7", "#1E4E86")}


class PillDelegate(QStyledItemDelegate):
    """Vẽ các ô trạng thái (TRỄ, Đúng hạn, ĐẠT, ERROR...) thành nhãn màu bo tròn."""

    def paint(self, painter, option, index):
        text = index.data(Qt.DisplayRole)
        tone = PILL_TONES.get(str(text)) if text is not None else None
        if tone is None:
            return super().paint(painter, option, index)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        w = opt.widget
        (w.style() if w else QApplication.style()).drawControl(QStyle.CE_ItemViewItem, opt, painter, w)
        bg, fg = _PILL_COL[tone]
        f = qfont(8.25, 600)
        fm = QFontMetrics(f)
        tw = fm.horizontalAdvance(str(text)) + 18
        r = option.rect
        box = QRectF(r.left() + 8, r.center().y() - 10, tw, 20)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(box, 10, 10)
        painter.setPen(QColor(fg))
        painter.setFont(f)
        painter.drawText(box, Qt.AlignCenter, str(text))
        painter.restore()

    def sizeHint(self, option, index):
        sz = super().sizeHint(option, index)
        text = index.data(Qt.DisplayRole)
        if text is not None and str(text) in PILL_TONES:
            sz.setWidth(QFontMetrics(qfont(8.25, 600)).horizontalAdvance(str(text)) + 36)
        return sz
