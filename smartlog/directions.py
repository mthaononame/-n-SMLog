# -*- coding: utf-8 -*-
"""Đường đi thực tế và chỉ đường từng bước cho các tuyến đã tối ưu.

Ba nguồn:
  - Google Routes API (computeRoutes, cần API key có bật Routes API): đường theo mạng đường Google, chỉ dẫn tiếng Việt.
  - OSRM (miễn phí, dữ liệu OpenStreetMap): đường thực và chỉ dẫn do ứng dụng diễn giải sang tiếng Việt.
  - Google Maps URL (không cần key): mở chỉ đường trên Google Maps trong trình duyệt.
Theo điều khoản Google Maps Platform, kết quả của Google chỉ giữ trong bộ nhớ để hiển thị, không ghi ra tệp.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple
from urllib.parse import quote

from .config import OSRM_URL
from .models import fmt_num

LatLng = Tuple[float, float]

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
FIELD_MASK = ("routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline,"
              "routes.legs.distanceMeters,routes.legs.duration,"
              "routes.legs.steps.distanceMeters,routes.legs.steps.staticDuration,"
              "routes.legs.steps.navigationInstruction")
UA = {"User-Agent": "SmartLogisticsApp/1.1 (university course project)"}


@dataclass
class Step:
    text: str
    km: float
    minutes: float


@dataclass
class Leg:
    start: str
    end: str
    km: float
    minutes: float
    steps: List[Step] = field(default_factory=list)


@dataclass
class RouteGeo:
    vehicle: str
    provider: str                       # "google" | "osrm"
    coords: List[LatLng]
    legs: List[Leg]
    error: str = ""

    @property
    def km(self) -> float:
        return sum(l.km for l in self.legs)

    @property
    def minutes(self) -> float:
        return sum(l.minutes for l in self.legs)


# ----------------------------------------------------------------------------- tiện ích
def decode_polyline(s: str) -> List[LatLng]:
    """Giải mã chuỗi Encoded Polyline (thuật toán của Google, độ chính xác 1e-5)."""
    coords, idx, lat, lng = [], 0, 0, 0
    while idx < len(s):
        for which in (0, 1):
            shift = result = 0
            while True:
                b = ord(s[idx]) - 63
                idx += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            d = ~(result >> 1) if result & 1 else (result >> 1)
            if which == 0:
                lat += d
            else:
                lng += d
        coords.append((lat / 1e5, lng / 1e5))
    return coords


def _dur_s(text) -> float:
    m = re.match(r"^([\d.]+)s$", str(text or ""))
    return float(m.group(1)) if m else 0.0


def _chunks(points: Sequence, max_inner: int) -> List[Tuple[int, int]]:
    """Chia dãy điểm thành các đoạn nối tiếp (dùng chung điểm đầu/cuối) có tối đa max_inner điểm trung gian."""
    n = len(points)
    out, a = [], 0
    while a < n - 1:
        b = min(n - 1, a + max_inner + 1)
        out.append((a, b))
        a = b
    return out


# ----------------------------------------------------------------------------- Google
def google_route(vehicle: str, points: List[LatLng], ids: List[str], api_key: str,
                 timeout: float = 20.0) -> RouteGeo:
    """Gọi Google Routes API (tối đa 25 điểm trung gian mỗi lần; tuyến dài được chia đoạn)."""
    import requests
    coords: List[LatLng] = []
    legs: List[Leg] = []
    for a, b in _chunks(points, 25):
        wp = lambda p: {"location": {"latLng": {"latitude": p[0], "longitude": p[1]}}}  # noqa: E731
        body = {"origin": wp(points[a]), "destination": wp(points[b]),
                "intermediates": [wp(p) for p in points[a + 1:b]],
                "travelMode": "DRIVE", "routingPreference": "TRAFFIC_UNAWARE",
                "languageCode": "vi", "units": "METRIC"}
        r = requests.post(ROUTES_URL, json=body, timeout=timeout,
                          headers={"X-Goog-Api-Key": api_key, "X-Goog-FieldMask": FIELD_MASK, **UA})
        data = r.json() if r.content else {}
        if r.status_code != 200 or not data.get("routes"):
            msg = (data.get("error") or {}).get("message") or f"HTTP {r.status_code}"
            return RouteGeo(vehicle, "google", [], [], f"Google Routes API: {msg}")
        route = data["routes"][0]
        coords += decode_polyline(route["polyline"]["encodedPolyline"])
        for k, lg in enumerate(route.get("legs", [])):
            steps = [Step((st.get("navigationInstruction") or {}).get("instructions", "Đi tiếp"),
                          st.get("distanceMeters", 0) / 1000.0, _dur_s(st.get("staticDuration")) / 60.0)
                     for st in lg.get("steps", [])]
            legs.append(Leg(ids[a + k], ids[a + k + 1], lg.get("distanceMeters", 0) / 1000.0,
                            _dur_s(lg.get("duration")) / 60.0, steps))
    return RouteGeo(vehicle, "google", coords, legs)


def test_google_key(api_key: str) -> str:
    """Thử khóa bằng một tuyến ngắn. Trả về '' nếu dùng được, ngược lại là thông báo lỗi."""
    try:
        g = google_route("test", [(10.7769, 106.7009), (10.7626, 106.6602)], ["A", "B"], api_key)
        return g.error
    except Exception as exc:  # noqa: BLE001
        return str(exc)


# ----------------------------------------------------------------------------- OSRM
_MOD = {"left": "trái", "right": "phải", "slight left": "chếch trái", "slight right": "chếch phải",
        "sharp left": "gắt sang trái", "sharp right": "gắt sang phải", "straight": "thẳng", "uturn": "quay đầu"}


def _osrm_text(st: dict) -> str:
    m = st.get("maneuver", {})
    t, mod = m.get("type", ""), m.get("modifier", "")
    road = st.get("name") or ""
    on = f" vào {road}" if road else ""
    d = _MOD.get(mod, mod)
    if t == "depart":
        return f"Xuất phát{(' trên ' + road) if road else ''}"
    if t == "arrive":
        return "Đến điểm giao" if not road else f"Đến nơi ({road})"
    if t in ("turn", "end of road", "fork", "on ramp", "off ramp", "ramp"):
        if mod == "uturn":
            return f"Quay đầu{on}"
        if mod == "straight":
            return f"Đi thẳng{on}"
        return f"Rẽ {d}{on}"
    if t in ("roundabout", "rotary", "roundabout turn"):
        ex = m.get("exit")
        return f"Vào vòng xuyến, ra ở lối {ex}{on}" if ex else f"Đi qua vòng xuyến{on}"
    if t == "merge":
        return f"Nhập làn{on}"
    if t in ("new name", "continue", "notification"):
        return f"Đi tiếp{on}"
    return f"Đi tiếp{on}"


def osrm_route(vehicle: str, points: List[LatLng], ids: List[str], base_url: str,
               timeout: float = 20.0) -> RouteGeo:
    import requests
    coords: List[LatLng] = []
    legs: List[Leg] = []
    for a, b in _chunks(points, 90):
        pts = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points[a:b + 1])
        r = requests.get(f"{base_url.rstrip('/')}/route/v1/driving/{pts}",
                         params={"overview": "full", "geometries": "geojson", "steps": "true"},
                         timeout=timeout, headers=UA)
        data = r.json() if r.content else {}
        if r.status_code != 200 or data.get("code") != "Ok":
            return RouteGeo(vehicle, "osrm", [], [], f"OSRM: {data.get('message') or data.get('code') or r.status_code}")
        route = data["routes"][0]
        coords += [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
        for k, lg in enumerate(route["legs"]):
            steps = [Step(_osrm_text(st), st.get("distance", 0) / 1000.0, st.get("duration", 0) / 60.0)
                     for st in lg.get("steps", []) if st.get("distance", 0) > 0 or st["maneuver"]["type"] == "arrive"]
            legs.append(Leg(ids[a + k], ids[a + k + 1], lg.get("distance", 0) / 1000.0,
                            lg.get("duration", 0) / 60.0, steps))
    return RouteGeo(vehicle, "osrm", coords, legs)


# ----------------------------------------------------------------------------- Google Maps URL (không cần key)
def gmaps_urls(points: List[LatLng]) -> List[str]:
    """Liên kết chỉ đường Google Maps (tối đa 9 điểm dừng trung gian mỗi liên kết trên máy tính)."""
    urls = []
    for a, b in _chunks(points, 9):
        f = lambda p: f"{p[0]:.6f},{p[1]:.6f}"  # noqa: E731
        u = (f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={quote(f(points[a]))}"
             f"&destination={quote(f(points[b]))}")
        inner = points[a + 1:b]
        if inner:
            u += "&waypoints=" + quote("|".join(f(p) for p in inner), safe="")
        urls.append(u)
    return urls


def fetch_all(ds, sol, provider: str, api_key: str = "", osrm_url: str = OSRM_URL,
              log=None) -> dict:
    """Lấy đường thực cho mọi xe của một phương án. Trả về {mã xe: RouteGeo}."""
    out = {}
    for r in sol.routes:
        ids = [s.loc for s in r.stops]
        pts = [ds.coords(x) for x in ids]
        try:
            if provider == "google":
                g = google_route(r.vehicle, pts, ids, api_key)
            else:
                g = osrm_route(r.vehicle, pts, ids, osrm_url)
        except Exception as exc:  # noqa: BLE001
            g = RouteGeo(r.vehicle, provider, [], [], f"Lỗi kết nối: {exc}")
        out[r.vehicle] = g
        if log:
            log(f"{r.vehicle}: " + (g.error or f"{fmt_num(g.km, 1)} km, {len(g.coords)} điểm hình dạng"))
    return out


def key_ok(api_key: Optional[str]) -> bool:
    return bool(api_key and len(api_key.strip()) >= 20)
