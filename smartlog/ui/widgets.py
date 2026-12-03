# -*- coding: utf-8 -*-
"""Thành phần giao diện dùng chung: bảng từ DataFrame, chạy tác vụ nền."""
from __future__ import annotations

import traceback
from typing import Callable, Optional

import pandas as pd
from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QObject, QRunnable, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor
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
                self.kwargs["log"] = self.signals.log.emit
            res = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # noqa: BLE001 - báo mọi lỗi lên giao diện
            detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            self.signals.failed.emit(detail)
            return
        self.signals.done.emit(res)
