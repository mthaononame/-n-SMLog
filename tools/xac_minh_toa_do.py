# -*- coding: utf-8 -*-
"""Xác minh tọa độ các điểm giao D01-D28 trên bản đồ OpenStreetMap (việc còn lại của TV1, Bảng 7.1).

Với mỗi điểm giao (lấy từ S01-S05, mỗi mã một lần):
1. Tìm tên địa điểm và khu vực trên Nominatim (bộ tìm địa chỉ của OpenStreetMap), so tọa độ tìm được với tọa độ
   trong dữ liệu, tính độ lệch bằng mét.
2. Hỏi OSRM điểm đường gần nhất, để biết tọa độ cách đường xe chạy bao xa (giống kiểm tra bám đường của TV4).

Kết luận mỗi điểm: Khớp (lệch tối đa 300 m), Cần xem lại (300-1.000 m), Lệch lớn (trên 1.000 m) hoặc
Không tìm thấy trên bản đồ (cần mở bản đồ kiểm tra bằng mắt). Chương trình KHÔNG tự sửa dữ liệu (quy tắc BR08).

Chạy:  python tools/xac_minh_toa_do.py        (khoảng 1 phút, cần Internet; tuân thủ giới hạn 1 yêu cầu/giây của Nominatim)
Kết quả: data/kiem_thu/xac_minh_toa_do/xac_minh_toa_do.csv
Nguồn dữ liệu bản đồ: © OpenStreetMap contributors.
"""
from __future__ import annotations

import csv
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartlog.models import load_dataset  # noqa: E402

DATA = ROOT / "data"
OUT = DATA / "kiem_thu" / "xac_minh_toa_do"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSRM_NEAREST = "https://router.project-osrm.org/nearest/v1/driving/{lon},{lat}"
HEADERS = {"User-Agent": "SmartLogisticsApp/1.0 (do an mon hoc Smart Logistics; xac minh toa do)"}
COLS = ["ma_don", "ten", "khu_vuc", "vi_do", "kinh_do", "vi_do_osm", "kinh_do_osm", "ten_osm", "lech_m",
        "cach_duong_m", "ket_luan"]


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def http_get_json(url, params=None):
    import requests
    r = requests.get(url, params=params, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return r.json()


def geocode(name, area, get=http_get_json):
    """Thử tên đầy đủ trước, rồi tên bỏ phần sau dấu gạch (ví dụ 'Chợ Bến Thành - Cổng Nam' -> 'Chợ Bến Thành')."""
    names = [name] + ([name.split(" - ")[0]] if " - " in name else [])
    for q in names:
        res = get(NOMINATIM, {"q": f"{q}, {area}, Thành phố Hồ Chí Minh, Việt Nam", "format": "json",
                              "limit": 1, "countrycodes": "vn"})
        time.sleep(1.1)
        if not res:
            res = get(NOMINATIM, {"q": f"{q}, Thành phố Hồ Chí Minh", "format": "json", "limit": 1, "countrycodes": "vn"})
            time.sleep(1.1)
        if res:
            return float(res[0]["lat"]), float(res[0]["lon"]), res[0].get("display_name", "")
    return None


def snap_distance(lat, lon, get=http_get_json):
    res = get(OSRM_NEAREST.format(lat=lat, lon=lon), {"number": 1})
    wps = res.get("waypoints") or []
    return round(float(wps[0]["distance"])) if wps else None


def verdict(lech):
    if lech is None:
        return "Không tìm thấy trên bản đồ"
    if lech <= 300:
        return "Khớp"
    if lech <= 1000:
        return "Cần xem lại"
    return "Lệch lớn"


def collect_orders():
    seen = {}
    for s in ("S01", "S02", "S03", "S04", "S05"):
        for o in load_dataset(DATA / "scenarios" / s, s).orders:
            seen.setdefault(o.id, o)
    return [seen[k] for k in sorted(seen)]


def main(get=http_get_json):
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for o in collect_orders():
        try:
            g = geocode(o.name, o.address, get)
        except Exception as e:  # noqa: BLE001
            print(f"{o.id}: lỗi khi tìm trên bản đồ ({e})")
            g = None
        try:
            snap = snap_distance(o.lat, o.lon, get)
        except Exception:  # noqa: BLE001
            snap = None
        lech = round(haversine_m(o.lat, o.lon, g[0], g[1])) if g else None
        rows.append([o.id, o.name, o.address, o.lat, o.lon, g[0] if g else "", g[1] if g else "", g[2] if g else "",
                     "" if lech is None else lech, "" if snap is None else snap, verdict(lech)])
        print(f"{o.id} {o.name}: lệch {lech} m, cách đường {snap} m -> {verdict(lech)}")
    with open(OUT / "xac_minh_toa_do.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        w.writerows(rows)
    print(f"\nĐã ghi {OUT / 'xac_minh_toa_do.csv'} - nguồn bản đồ: © OpenStreetMap contributors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
