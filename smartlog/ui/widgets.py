# -*- coding: utf-8 -*-
"""Thành phần giao diện dùng chung: bảng từ DataFrame, chạy tác vụ nền."""
from __future__ import annotations

import traceback
from typing import Callable, Optional

import pandas as pd
from PyQt5.QtCore import QAbstractTableModel, QEvent, QModelIndex, QObject, QRunnable, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFontMetrics
from PyQt5.QtWidgets import QHeaderView, QTableView


class DataFrameModel(QAbstractTableModel):
    def __init__(self, df: Optional[pd.DataFrame] = None, row_color: Optional[Callable[[pd.Series], Optional[str]]] = None,
                 headers: Optional[dict] = None):
        super().__init__()
        self._df = df if df is not None else pd.DataFrame()
        self._row_color = row_color
        self._headers = headers or {}

    def set_df(self, df: pd.DataFrame):
        self.beginResetModel()
        self._df = df
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._df)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._df.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        v = self._df.iat[index.row(), index.column()]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            if v is None or (isinstance(v, float) and v != v):
                return ""
            if isinstance(v, float):        # 1234.5 hiện thành 1.234,5
                return f"{v:,}".translate(str.maketrans(",.", ".,"))
            return str(v)
        if role == Qt.BackgroundRole and self._row_color is not None:
            c = self._row_color(self._df.iloc[index.row()])
            if c:
                return QBrush(QColor(c))
        if role == Qt.TextAlignmentRole:
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            c = str(self._df.columns[section])
            return self._headers.get(c, c)
        return str(section + 1)


def make_table(stretch_last=True) -> QTableView:
    from .components import PillDelegate
    t = QTableView()
    t.setItemDelegate(PillDelegate(t))
    t.setAlternatingRowColors(False)
    t.setSelectionBehavior(QTableView.SelectRows)
    t.setEditTriggers(QTableView.NoEditTriggers)
    t.setSortingEnabled(False)
    t.setShowGrid(False)
    t.setMouseTracking(True)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(34)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setHighlightSections(False)
    t.horizontalHeader().setStretchLastSection(stretch_last)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.setWordWrap(False)
    return t


def fit_columns(t: QTableView, max_width=360):
    t.resizeColumnsToContents()
    for c in range(t.model().columnCount() if t.model() else 0):
        w = t.columnWidth(c) + 16
        t.setColumnWidth(c, min(w, max_width))


class FitColumns(QObject):
    """Giữ mọi cột nằm trọn trong bề ngang bảng: cột trong flex (tên cột: tỉ lệ) chia phần còn lại và tự xuống dòng,
    các cột khác vừa nội dung. Bảng hẹp mà cột flex chưa được một nửa bề ngang thì thu bớt các cột trong shrink
    (tên cột: độ rộng nhỏ nhất) theo thứ tự đã ghi. Tính lại mỗi khi bảng đổi kích thước nên cột cuối không bị đẩy ra ngoài khung."""

    def __init__(self, table: QTableView, flex: dict, max_height: Optional[int] = None, shrink: Optional[dict] = None):
        super().__init__(table)
        self.table, self.flex, self.max_height, self._width = table, flex, max_height, -1
        self.shrink = shrink or {}
        table.setWordWrap(True)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.horizontalHeader().setStretchLastSection(False)
        table.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Resize and event.size().width() != self._width:
            self.apply()
        return False

    def apply(self):
        t, m = self.table, self.table.model()
        self._width = t.viewport().width()
        if m is None or not m.columnCount() or self._width < 50:
            return
        names = [str(m.headerData(c, Qt.Horizontal) or "") for c in range(m.columnCount())]
        flex = [c for c, n in enumerate(names) if n in self.flex]
        t.resizeColumnsToContents()
        used = 0
        for c in range(len(names)):
            if c not in flex:
                w = min(t.columnWidth(c) + 14, 200)
                t.setColumnWidth(c, w)
                used += w
        lack = self._width // 2 - (self._width - used)
        for n, least in self.shrink.items():
            if lack > 0 and n in names:
                c = names.index(n)
                cut = min(lack, max(0, t.columnWidth(c) - least))
                t.setColumnWidth(c, t.columnWidth(c) - cut)
                used, lack = used - cut, lack - cut
        room, total = max(self._width - used, 120 * len(flex)), sum(self.flex[names[c]] for c in flex)
        for c in flex:
            t.setColumnWidth(c, int(room * self.flex[names[c]] / total))
        # tự tính chiều cao hàng: resizeRowsToContents bỏ qua phần đệm của ô nên dòng cuối dễ bị cắt
        fm = QFontMetrics(t.font())
        for r in range(m.rowCount()):
            h = max((fm.boundingRect(0, 0, max(40, t.columnWidth(c) - 34), 2000, int(Qt.TextWordWrap),
                                     str(m.index(r, c).data() or "")).height() for c in range(len(names))), default=0)
            t.setRowHeight(r, max(34, h + 18))
        if self.max_height:
            need = t.horizontalHeader().height() + sum(t.rowHeight(r) for r in range(m.rowCount())) + 6
            t.setFixedHeight(min(self.max_height, max(78, need)))


class WorkerSignals(QObject):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)
    log = pyqtSignal(str)


class Worker(QRunnable):
    """Chạy một hàm ở luồng nền để giao diện không bị treo. Hàm nhận thêm tham số log=callable."""

    def __init__(self, fn, *args, with_log=False, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs, self.with_log = fn, args, kwargs, with_log
        self.signals = WorkerSignals()

    def run(self):
        try:
            if self.with_log:
                self.kwargs["log"] = lambda m: self._emit("log", m)
            res = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # noqa: BLE001 - báo mọi lỗi lên giao diện
            detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            self._emit("failed", detail)
            return
        self._emit("done", res)

    def _emit(self, name: str, value):
        try:
            getattr(self.signals, name).emit(value)
        except RuntimeError:              # ứng dụng đã đóng trong lúc tác vụ còn chạy
            pass
