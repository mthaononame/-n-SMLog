# -*- coding: utf-8 -*-
"""Khung bản đồ OpenStreetMap vẽ trực tiếp bằng Qt (không cần QtWebEngine, trình duyệt hay API key).

Ô bản đồ tải bằng requests ở luồng nền và lưu lại trên máy 30 ngày. Mất mạng thì tuyến và điểm giao vẫn hiện,
chỉ thiếu nền. Kéo chuột để di chuyển, lăn chuột hoặc nút + và − để phóng, bấm vào điểm để xem chi tiết.
"""
from __future__ import annotations

import logging
import math
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QObject, QPointF, QRectF, QRunnable, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import QApplication, QToolButton, QWidget

from .. import __version__
from ..advice import reason_advice
from ..mapview import vehicle_colors
from ..models import Dataset, fmt_hhmm, fmt_num
from ..solution import STOP_LABEL, Solution
from .theme import C, qfont

LOG = logging.getLogger("smartlog.map")
TILE = 256
MIN_Z, MAX_Z = 5.0, 18.0
CACHE_DAYS = 30
RETRY_S = 20.0
MEM_TILES = 400
# Máy chủ OSM yêu cầu ứng dụng tự nêu tên và địa chỉ dự án trong User-Agent (Referer chỉ dành cho trang web)
UA = {"User-Agent": f"SmartLogisticsApp/{__version__} (+https://github.com/mthaononame/-n-SMLog)"}
OSM = "© OpenStreetMap contributors"
# (tên, địa chỉ, ghi nguồn), thử lần lượt; không nguồn nào cần API key
SOURCES = [("osm", "https://tile.openstreetmap.org/{z}/{x}/{y}.png", OSM),
           ("osm_de", "https://tile.openstreetmap.de/{z}/{x}/{y}.png", OSM + ", FOSSGIS"),
           ("esri", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
            "Esri, HERE, Garmin, " + OSM)]
IMAGE_MAGIC = (b"\x89PNG", b"\xff\xd8\xff")
_paused: Dict[str, float] = {}      # nguồn đang tạm nghỉ và thời điểm được thử lại
_errors: Dict[str, int] = {}        # số lần lỗi mạng liên tiếp của từng nguồn

Key = Tuple[int, int, int]


def project(lat: float, lon: float) -> Tuple[float, float]:
    """Web Mercator, trả về toạ độ trong ô vuông [0, 1]."""
    s = math.sin(math.radians(max(-85.05, min(85.05, lat))))
    return (lon + 180.0) / 360.0, 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) / "SmartLogisticsApp" if base else Path.home() / ".cache" / "smartlogistics") / "tiles"


def _pause(name: str, seconds: float, why: str):
    """Cho một nguồn nghỉ để không gửi dồn dập tới máy chủ đang từ chối, và ghi lý do vào nhật ký."""
    if time.monotonic() >= _paused.get(name, 0.0):
        LOG.warning("Nền bản đồ %s: %s, chuyển sang nguồn khác", name, why)
    _paused[name] = time.monotonic() + seconds


def _fetch(name: str, url: str) -> Optional[bytes]:
    import requests
    try:
        r = requests.get(url, headers=UA, timeout=(4, 8))
    except requests.RequestException as exc:
        _errors[name] = _errors.get(name, 0) + 1
        if _errors[name] >= 3:
            _pause(name, 60, f"lỗi mạng {type(exc).__name__}")
        return None
    _errors[name] = 0
    if r.status_code == 200 and r.content.startswith(IMAGE_MAGIC):
        return None if QImage.fromData(r.content).isNull() else r.content      # bỏ ảnh tải dở
    if r.status_code != 404:
        _pause(name, 600, f"máy chủ trả HTTP {r.status_code}")
    return None


def load_tile(key: Key, folder: Optional[Path] = None) -> Tuple[Optional[bytes], str]:
    """Ảnh của một ô và tên nguồn: lấy từ máy nếu còn hạn, không thì tải. Trả (None, "") nếu không lấy được."""
    z, x, y = key
    folder = folder or cache_dir()
    old: Tuple[Optional[bytes], str] = (None, "")
    for name, url, _ in SOURCES:
        f = folder / name / str(z) / str(x) / f"{y}.img"
        try:
            if f.is_file():
                data = f.read_bytes()
                if time.time() - f.stat().st_mtime < CACHE_DAYS * 86400:
                    return data, name
                old = old if old[0] else (data, name)
        except OSError:
            pass
        if time.monotonic() < _paused.get(name, 0.0):
            continue
        got = _fetch(name, url.format(z=z, x=x, y=y))
        if got is None:
            continue
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(f".{threading.get_ident()}.tmp")
            tmp.write_bytes(got)
            os.replace(tmp, f)
        except OSError:
            pass
        return got, name
    return old


class _Signals(QObject):
    done = pyqtSignal(object, object, str)     # key, QImage | None, tên nguồn


class _TileJob(QRunnable):
    def __init__(self, key: Key, sig: _Signals, stop: threading.Event):
        super().__init__()
        self.key, self.sig, self.stop = key, sig, stop

    def run(self):
        img, name = None, ""
        if not self.stop.is_set():
            try:
                data, name = load_tile(self.key)
                img = QImage.fromData(data) if data else None
                if img is not None and img.isNull():
                    img = None
            except Exception as exc:  # noqa: BLE001
                LOG.debug("ô bản đồ %s: %s", self.key, exc)
        try:
            self.sig.done.emit(self.key, img, name)
        except RuntimeError:              # cửa sổ đã đóng
            pass


class OsmMap(QWidget):
    """Bản đồ tuyến: nền OpenStreetMap, tuyến từng xe, kho, thứ tự ghé."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        self.cx, self.cy = project(10.78, 106.68)
        self.z = 12.0
        self.routes: List[dict] = []
        self.points: List[dict] = []
        self.depots: List[dict] = []
        self.note = ""
        self._credit = OSM
        self._scene_key = None
        self._fit_pending = False
        self._tiles: "OrderedDict[Key, QImage]" = OrderedDict()
        self._loading: set = set()
        self._failed: Dict[Key, float] = {}
        self._drag = None
        self._moved = False
        self._hover: Optional[dict] = None
        self._picked: Optional[dict] = None
        self._stop = threading.Event()
        self._sig = _Signals()
        self._sig.done.connect(self._tile_done)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self.update)
        self.destroyed.connect(self._stop.set)
        if QApplication.instance():
            QApplication.instance().aboutToQuit.connect(self.shutdown)
        self._btns = []
        for text, tip, fn in (("+", "Phóng to", lambda: self.zoom_by(1)), ("−", "Thu nhỏ", lambda: self.zoom_by(-1)),
                              ("⤢", "Xem toàn bộ tuyến", self.fit)):
            b = QToolButton(self)
            b.setText(text)
            b.setToolTip(tip)
            b.setFixedSize(34, 34)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QToolButton{{background:#fff;border:1px solid {C['line_strong']};border-radius:7px;"
                            f"font-size:17px;color:{C['ink']}}}QToolButton:hover{{background:{C['sunk']}}}")
            b.clicked.connect(lambda _=False, f=fn: f())
            self._btns.append(b)

    # ------------------------------------------------------------------ dữ liệu
    def clear(self):
        """Bỏ tuyến và điểm của bộ dữ liệu trước (khi bộ mới mở không đọc được)."""
        self.routes, self.points, self.depots, self.note = [], [], [], ""
        self._hover = self._picked = self._scene_key = None
        self.update()

    def set_data(self, ds: Dataset, sol: Optional[Solution], geos: Optional[dict] = None,
                 focus: Optional[str] = None, hidden: Optional[set] = None, note: str = ""):
        hidden, geos = hidden or set(), geos or {}
        colors = vehicle_colors(ds)
        self.routes, self.points, self.depots, self.note = [], [], [], note
        seq = {}
        for r in (sol.routes if sol else []):
            for s in r.stops:
                if s.kind == STOP_LABEL:
                    seq[s.loc] = (r.vehicle, s)
            if r.vehicle in hidden:
                continue
            g = geos.get(r.vehicle)
            real = g is not None and bool(g.coords)
            path = g.coords if real else [ds.coords(s.loc) for s in r.stops]
            self.routes.append(dict(veh=r.vehicle, color=colors.get(r.vehicle, "#333"), real=real,
                                    dim=focus is not None and focus != r.vehicle,
                                    path=[project(a, b) for a, b in path]))
        self.routes.sort(key=lambda r: not r["dim"])      # tuyến đang chọn vẽ sau cùng
        why = dict(sol.unassigned) if sol else {}
        for o in ds.orders:
            lines = [f"{o.id}  {o.name}", o.address, f"Khung giờ {o.window_text}", f"{fmt_num(o.kg)} kg, {fmt_num(o.m3)} m³"]
            veh, late, color, label = "", False, "#7C8783", "×" if sol else ""
            if o.id in seq:
                veh, s = seq[o.id]
                if veh in hidden:
                    continue
                late, color, label = s.late_min > 0, colors.get(veh, "#333"), str(s.seq)
                lines += [f"Xe {veh}, điểm thứ {s.seq}",
                          f"Đến {fmt_hhmm(s.arrive)}, dỡ {fmt_hhmm(s.start)}–{fmt_hhmm(s.finish)}"
                          + (" (TRỄ)" if late else "")]
            elif o.id in why:
                lines += [f"Chưa giao được: {why[o.id]}", f"Cách xử lý: {reason_advice(why[o.id])}"]
            self.points.append(dict(p=project(o.lat, o.lon), color=color, label=label, late=late, lines=lines,
                                    dim=focus is not None and veh != focus))
        self.points.sort(key=lambda p: not p["dim"])
        for d in ds.depots.values():
            self.depots.append(dict(p=project(d.lat, d.lon), label=d.id, lines=[f"Kho {d.id}  {d.name}", d.address]))
        self._hover = self._picked = None
        key = (id(ds), id(sol), focus)
        if key != self._scene_key:        # chỉ canh lại khung khi đổi dữ liệu, phương án hoặc xe đang chọn
            self._scene_key = key
            self.fit()
        self.update()

    def fit(self):
        """Đưa toàn bộ tuyến (hoặc tuyến của xe đang chọn) vào khung nhìn."""
        if self.width() < 60 or self.height() < 60 or not self.isVisible():
            self._fit_pending = True
            return
        self._fit_pending = False
        sel = [r for r in self.routes if not r["dim"]]
        pts = [p for r in sel for p in r["path"]] or [p["p"] for p in self.points + self.depots]
        if not any(r["dim"] for r in self.routes):
            pts = pts + [p["p"] for p in self.points + self.depots]
        if not pts:
            return
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.cx, self.cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        w, h = max(max(xs) - min(xs), 1e-7), max(max(ys) - min(ys), 1e-7)
        k = min((self.width() - 180) / w, (self.height() - 100) / h) / TILE
        self.z = max(MIN_Z, min(16.0, math.floor(math.log2(max(k, 1)) * 4) / 4))
        self.update()

    # ------------------------------------------------------------------ toạ độ
    def _scale(self) -> float:
        return TILE * 2.0 ** self.z

    def _xy(self, p) -> QPointF:
        s = self._scale()
        return QPointF((p[0] - self.cx) * s + self.width() / 2, (p[1] - self.cy) * s + self.height() / 2)

    def zoom_by(self, dz: float, at: Optional[QPointF] = None):
        at = at or QPointF(self.width() / 2, self.height() / 2)
        z = max(MIN_Z, min(MAX_Z, self.z + dz))
        dx, dy = at.x() - self.width() / 2, at.y() - self.height() / 2
        a, b = self._scale(), TILE * 2.0 ** z
        self.cx += dx / a - dx / b
        self.cy += dy / a - dy / b
        self.z = z
        self.update()

    # ------------------------------------------------------------------ ô bản đồ
    def _tile_done(self, key, img, name=""):
        self._loading.discard(key)
        if img is not None:
            self._credit = next((c for n, _, c in SOURCES if n == name), OSM)
        if img is None:
            if not self._stop.is_set():
                self._failed[key] = time.monotonic()
                self._retry.start(int(RETRY_S * 1000) + 200)
        else:
            self._failed.pop(key, None)
            self._tiles[key] = img
            while len(self._tiles) > MEM_TILES:
                self._tiles.popitem(last=False)
        self.update()

    def _request(self, key: Key):
        if key in self._loading or time.monotonic() - self._failed.get(key, -1e9) < RETRY_S:
            return
        self._loading.add(key)
        self._pool.start(_TileJob(key, self._sig, self._stop))

    def _draw_tiles(self, p: QPainter) -> bool:
        """Vẽ nền; trả về True nếu có ít nhất một ô."""
        lv = int(max(0, min(19, round(self.z))))
        n = 2 ** lv
        size = self._scale() / n
        x0 = self.cx * n - self.width() / 2 / size
        y0 = self.cy * n - self.height() / 2 / size
        shown = False
        for ty in range(max(0, math.floor(y0)), min(n - 1, math.floor(y0 + self.height() / size)) + 1):
            for tx in range(max(0, math.floor(x0)), min(n - 1, math.floor(x0 + self.width() / size)) + 1):
                key = (lv, tx, ty)
                left, top = round((tx - x0) * size), round((ty - y0) * size)
                box = QRectF(left, top, round((tx + 1 - x0) * size) - left, round((ty + 1 - y0) * size) - top)
                img = self._tiles.get(key)
                if img is not None:
                    self._tiles.move_to_end(key)
                    p.drawImage(box, img)
                    shown = True
                    continue
                self._request(key)
                for up in range(1, 5):    # tạm phóng ô ở mức thu nhỏ hơn trong lúc chờ
                    q = self._tiles.get((lv - up, tx >> up, ty >> up))
                    if q is not None:
                        f = 2 ** up
                        s = q.width() / f
                        p.drawImage(box, q, QRectF((tx % f) * s, (ty % f) * s, s, s))
                        shown = True
                        break
        return shown

    # ------------------------------------------------------------------ vẽ
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor("#E9EDEB"))
        shown = self._draw_tiles(p)
        for r in self.routes:
            self._draw_route(p, r)
        for d in self.depots:
            self._draw_depot(p, d)
        for o in self.points:
            self._draw_point(p, o)
        self._draw_corner(p, self._credit)
        msg = self.note or ("" if shown else "Chưa tải được nền bản đồ, kiểm tra kết nối mạng" if self._failed
                            else "Đang tải nền bản đồ…")
        if msg:
            self._draw_note(p, msg)
        tip = self._picked or self._hover
        if tip:
            self._draw_card(p, tip)
        p.end()

    def _draw_route(self, p: QPainter, r: dict):
        poly = QPolygonF([self._xy(q) for q in r["path"]])
        if poly.size() < 2:
            return
        path = QPainterPath()
        path.addPolygon(poly)
        p.save()
        p.setOpacity(0.28 if r["dim"] else 1.0)
        p.setBrush(Qt.NoBrush)
        w = 4.0 if r["dim"] or not r["real"] else 5.0
        p.setPen(QPen(QColor(255, 255, 255, 230), w + 3.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        pen = QPen(QColor(r["color"]), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        if not r["real"]:
            pen.setDashPattern([2.2, 2.2])
        p.setPen(pen)
        p.drawPath(path)
        if r["real"] and not r["dim"]:
            self._draw_arrows(p, poly)
        p.restore()

    def _draw_arrows(self, p: QPainter, poly: QPolygonF):
        """Mũi tên trắng chỉ chiều chạy, cách nhau khoảng 90 điểm ảnh; bỏ qua phần ngoài khung."""
        view = QRectF(self.rect()).adjusted(-10, -10, 10, 10)
        p.setPen(QPen(QColor("white"), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        left = 45.0
        for i in range(poly.size() - 1):
            a, b = poly.at(i), poly.at(i + 1)
            dx, dy = b.x() - a.x(), b.y() - a.y()
            d = math.hypot(dx, dy)
            if d < 1e-6:
                continue
            if left > d or not view.intersects(QRectF(a, b).normalized().adjusted(-1, -1, 1, 1)):
                left = left - d if left > d else 90.0 - (d - left) % 90.0
                continue
            ux, uy, t = dx / d, dy / d, left
            while t <= d:
                x, y = a.x() + ux * t, a.y() + uy * t
                p.drawPolyline(QPolygonF([QPointF(x - ux * 2.4 - uy * 2.6, y - uy * 2.4 + ux * 2.6),
                                          QPointF(x + ux * 1.6, y + uy * 1.6),
                                          QPointF(x - ux * 2.4 + uy * 2.6, y - uy * 2.4 - ux * 2.6)]))
                t += 90.0
            left = t - d

    def _draw_point(self, p: QPainter, o: dict):
        c = self._xy(o["p"])
        p.save()
        p.setOpacity(0.4 if o["dim"] else 1.0)
        p.setPen(QPen(QColor("#D00000" if o["late"] else "white"), 2.4))
        p.setBrush(QColor(o["color"]))
        p.drawEllipse(c, 12, 12)
        p.setPen(QColor("white"))
        p.setFont(qfont(9, 700))
        p.drawText(QRectF(c.x() - 14, c.y() - 12, 28, 24), Qt.AlignCenter, o["label"])
        p.restore()

    def _draw_depot(self, p: QPainter, d: dict):
        c = self._xy(d["p"])
        p.setFont(qfont(9, 700))
        w = QFontMetricsF(p.font()).width(d["label"]) + 14
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(QColor(C["ink"]))
        box = QRectF(c.x() - w / 2, c.y() - 11, w, 22)
        p.drawRoundedRect(box, 4, 4)
        p.drawText(box, Qt.AlignCenter, d["label"])

    def _draw_corner(self, p: QPainter, text: str):
        p.setFont(qfont(8))
        w = QFontMetricsF(p.font()).width(text) + 12
        box = QRectF(self.width() - w, self.height() - 19, w, 19)
        p.fillRect(box, QColor(255, 255, 255, 205))
        p.setPen(QColor(C["ink2"]))
        p.drawText(box, Qt.AlignCenter, text)

    def _draw_note(self, p: QPainter, text: str):
        p.setFont(qfont(9))
        room = max(120.0, self.width() - 130.0)      # chừa chỗ cho cột nút bên phải
        r = QFontMetricsF(p.font()).boundingRect(QRectF(0, 0, room - 28, 200), int(Qt.TextWordWrap), text)
        w = r.width() + 30
        box = QRectF(12 + (room - w) / 2 + 10, 12, w, r.height() + 14)
        p.setPen(QPen(QColor(C["line_strong"]), 1))
        p.setBrush(QColor(255, 255, 255, 240))
        p.drawRoundedRect(box, 8, 8)
        p.setPen(QColor(C["ink"]))
        p.drawText(box, int(Qt.AlignCenter | Qt.TextWordWrap), text)

    def _draw_card(self, p: QPainter, o: dict):
        head, body = qfont(9, 700), qfont(9)
        flags = int(Qt.TextWordWrap)
        rows, w, h = [], 0.0, 0.0
        for i, t in enumerate(x for x in o["lines"] if x):
            fm = QFontMetricsF(head if i == 0 else body)
            b = fm.boundingRect(QRectF(0, 0, 270, 400), flags, t)
            rows.append((t, i == 0, b.height()))
            w, h = max(w, b.width()), h + b.height() + 3
        w, h = w + 26, h + 18
        c = self._xy(o["p"])
        x = min(max(6.0, c.x() - w / 2), max(6.0, self.width() - w - 6))
        y = c.y() - h - 18 if c.y() - h - 18 > 6 else c.y() + 18
        p.setPen(QPen(QColor(C["line_strong"]), 1))
        p.setBrush(QColor("white"))
        p.drawRoundedRect(QRectF(x, y, w, h), 9, 9)
        y += 10
        for t, bold, rh in rows:
            p.setFont(head if bold else body)
            p.setPen(QColor(C["ink"] if bold else C["ink2"]))
            p.drawText(QRectF(x + 12, y, w - 20, rh + 2), flags, t)
            y += rh + 3

    # ------------------------------------------------------------------ chuột
    def _hit(self, pos) -> Optional[dict]:
        for o in list(reversed(self.points)) + self.depots:
            c = self._xy(o["p"])
            if math.hypot(c.x() - pos.x(), c.y() - pos.y()) <= 15:
                return o
        return None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag, self._moved = (e.pos(), self.cx, self.cy), False

    def mouseMoveEvent(self, e):
        if self._drag:
            d = e.pos() - self._drag[0]
            if d.manhattanLength() > 4:
                self._moved = True
                self.setCursor(Qt.ClosedHandCursor)
            if self._moved:
                s = self._scale()
                self.cx, self.cy = self._drag[1] - d.x() / s, self._drag[2] - d.y() / s
                self.update()
            return
        h = self._hit(e.pos())
        if h is not self._hover:
            self._hover = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.OpenHandCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._drag:
            if not self._moved:
                h = self._hit(e.pos())
                self._picked = None if h is self._picked else h
            self._drag = None
            self.setCursor(Qt.OpenHandCursor)
            self.update()

    def mouseDoubleClickEvent(self, e):
        self.zoom_by(1, QPointF(e.pos()))

    def leaveEvent(self, _):
        self._hover = None
        self.update()

    def wheelEvent(self, e):
        self.zoom_by(max(-1.0, min(1.0, e.angleDelta().y() / 240.0)), QPointF(e.pos()))
        e.accept()

    # ------------------------------------------------------------------ khung
    def resizeEvent(self, _):
        for i, b in enumerate(self._btns):
            b.move(self.width() - 46, 12 + i * 40)
        if self._fit_pending:
            self.fit()

    def showEvent(self, _):
        if self._fit_pending:
            QTimer.singleShot(0, self.fit)

    def shutdown(self):
        """Gọi khi đóng ứng dụng: bỏ các ô đang chờ tải."""
        self._stop.set()
        self._pool.clear()
