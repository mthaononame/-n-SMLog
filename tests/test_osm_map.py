# -*- coding: utf-8 -*-
"""Khung bản đồ OpenStreetMap trong app: phép chiếu, lấy và lưu ô bản đồ, vẽ tuyến khi không có QtWebEngine."""
import os
from pathlib import Path
import struct
import time
import zlib
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5.QtWidgets")

import PyQt5  # noqa: E402
from PyQt5.QtCore import QCoreApplication, Qt  # noqa: E402
from PyQt5.QtGui import QColor  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from smartlog import app_root  # noqa: E402
from smartlog.baseline import solve_first_fit  # noqa: E402
from smartlog.directions import RouteGeo  # noqa: E402
from smartlog.matrix import load_csv  # noqa: E402
from smartlog.models import load_dataset  # noqa: E402
from smartlog.ui import osm_map  # noqa: E402

BASE = app_root() / "data" / "du_lieu_goc"


def png(rgb=(0x88, 0xCC, 0x88), size=256):
    """Ảnh PNG một màu, tạo bằng thư viện chuẩn để không cần QApplication."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = (b"\x00" + bytes(rgb) * size) * size
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


@pytest.fixture(scope="module")
def app():
    # Truyền đường dẫn Unicode trực tiếp cho Qt khi thư mục dự án có dấu tiếng Việt.
    plugins = Path(PyQt5.__file__).parent / "Qt5" / "plugins"
    if plugins.is_dir():
        QCoreApplication.addLibraryPath(str(plugins))
    return QApplication.instance() or QApplication([])


def test_project():
    assert osm_map.project(0, 0) == pytest.approx((0.5, 0.5))
    x, y = osm_map.project(10.7769, 106.7009)       # ô z=12 chứa trung tâm TP.HCM
    assert (int(x * 4096), int(y * 4096)) == (3262, 1924)


@pytest.fixture(autouse=True)
def fresh_sources(app):
    osm_map._paused.clear()
    osm_map._errors.clear()


def test_tile_cache_and_fallback(tmp_path, monkeypatch):
    """Nguồn đầu từ chối: dùng nguồn sau, không hỏi lại nguồn đầu ngay, lần sau lấy từ máy."""
    import requests
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        assert "SmartLogisticsApp" in headers["User-Agent"]
        ok = "openstreetmap.de" in url
        return SimpleNamespace(status_code=200 if ok else 403, content=png())
    monkeypatch.setattr(requests, "get", get)
    data, name = osm_map.load_tile((12, 3262, 1924), tmp_path)
    assert data.startswith(b"\x89PNG") and name == "osm_de" and "openstreetmap.org" in calls[0] and len(calls) == 2
    assert osm_map.load_tile((12, 3262, 1924), tmp_path) == (data, name) and len(calls) == 2
    osm_map.load_tile((12, 3263, 1924), tmp_path)
    assert len(calls) == 3 and "openstreetmap.de" in calls[2]


def test_no_source_needs_key():
    from smartlog.mapview import build_map
    assert not any("carto" in url for _, url, _ in osm_map.SOURCES)
    assert "cartocdn" not in build_map(load_dataset(BASE))


def test_tile_offline(tmp_path, monkeypatch):
    import requests

    def get(*a, **k):
        raise requests.ConnectionError("mất mạng")
    monkeypatch.setattr(requests, "get", get)
    assert osm_map.load_tile((12, 1, 1), tmp_path) == (None, "")


def test_routes_drawn_without_webengine(app, monkeypatch):
    data = png()
    monkeypatch.setattr(osm_map, "load_tile", lambda key: (data, "osm"))
    ds = load_dataset(BASE)
    sol = solve_first_fit(ds, load_csv(BASE / "travel_matrix.csv", ds))
    geos = {r.vehicle: RouteGeo(r.vehicle, "osrm", [ds.coords(s.loc) for s in r.stops], []) for r in sol.routes}
    m = osm_map.OsmMap()
    m.resize(800, 600)
    m.show()
    m.set_data(ds, sol, geos)
    end = time.time() + 5
    while time.time() < end and (not m._tiles or m._loading):
        app.processEvents()
        m.grab()
    img = m.grab().toImage()
    assert m._tiles and img.pixelColor(5, 300) == QColor("#88CC88")
    for o in m.points:                               # mọi điểm giao nằm trong khung
        c = m._xy(o["p"])
        assert 0 < c.x() < 800 and 0 < c.y() < 600
    colors = {img.pixelColor(x, y).name() for x in range(0, 800, 2) for y in range(0, 600, 2)}
    assert all(QColor(r["color"]).name() in colors for r in m.routes)
    first = sol.routes[0].vehicle
    m.set_data(ds, sol, geos, focus=first, hidden={sol.routes[1].vehicle})
    assert sol.routes[1].vehicle not in [r["veh"] for r in m.routes]
    assert [r["dim"] for r in m.routes if r["veh"] == first] == [False]
    z = m.z
    m.zoom_by(1)
    assert m.z == pytest.approx(z + 1)
    m.setAttribute(Qt.WA_DeleteOnClose)
    m.shutdown()
    m.close()
