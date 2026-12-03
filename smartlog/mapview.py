# -*- coding: utf-8 -*-
"""Bản đồ tuyến bằng Folium (Leaflet + OpenStreetMap). Cần Internet để tải nền bản đồ."""
from __future__ import annotations

import html
from typing import Dict, List, Optional

from . import app_root
from .models import Dataset, fmt_hhmm
from .solution import STOP_LABEL, Solution

# cùng bảng màu với giao diện (smartlog/ui/theme.py: VEHICLE_PALETTE)
PALETTE = ["#2563A8", "#D1495B", "#1F9D63", "#7A5AB5", "#DD8A12", "#178F9B", "#A0553A", "#C24C93",
           "#6E7F1E", "#4B5A66", "#3F51B5", "#B8860B", "#8E3B46", "#2E7D32", "#5D4037"]


def vehicle_colors(ds: Dataset) -> Dict[str, str]:
    return {v.id: PALETTE[i % len(PALETTE)] for i, v in enumerate(ds.vehicles)}


def osrm_geometry(points: List[tuple], base_url: str, timeout: float = 15.0) -> Optional[List[tuple]]:
    """Hình dạng tuyến theo đường thực từ dịch vụ route của OSRM. Trả None nếu lỗi mạng."""
    try:
        import requests
        coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
        r = requests.get(f"{base_url.rstrip('/')}/route/v1/driving/{coords}",
                         params={"overview": "full", "geometries": "geojson"}, timeout=timeout,
                         headers={"User-Agent": "SmartLogisticsApp/1.0 (university course project)"})
        data = r.json()
        if r.status_code != 200 or data.get("code") != "Ok":
            return None
        return [(lat, lon) for lon, lat in data["routes"][0]["geometry"]["coordinates"]]
    except Exception:
        return None


def build_map(ds: Dataset, sol: Optional[Solution] = None, road_geometry: bool = False,
              osrm_url: str = "https://router.project-osrm.org", geos: Optional[dict] = None,
              provider: str = "osm", api_key: str = "", focus: Optional[str] = None,
              hidden: Optional[set] = None) -> str:
    """Bản đồ tuyến. provider="google" dùng Google Maps JavaScript API (cần key); "osm" dùng Leaflet + OpenStreetMap.
    geos: {mã xe: RouteGeo} - hình dạng đường thực (Google Routes hoặc OSRM); thiếu thì nối thẳng nét đứt.
    focus: làm nổi bật một xe; hidden: các xe bị ẩn."""
    if provider == "google" and api_key:
        return build_google_map(ds, sol, geos or {}, api_key, focus, hidden or set())
    import folium
    lats = [d.lat for d in ds.depots.values()] + [o.lat for o in ds.orders]
    lons = [d.lon for d in ds.depots.values()] + [o.lon for o in ds.orders]
    m = folium.Map(location=[sum(lats) / len(lats), sum(lons) / len(lons)], zoom_start=12, control_scale=True,
                   tiles="OpenStreetMap")
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(20, 20))
    colors = vehicle_colors(ds)
    seqno = {}
    if sol:
        for r in sol.routes:
            for s in r.stops:
                if s.kind == STOP_LABEL:
                    seqno[s.loc] = (r.vehicle, s)

    # tuyến
    notes = []
    if sol:
        for r in sol.routes:
            if hidden and r.vehicle in hidden:
                continue
            pts = [ds.coords(s.loc) for s in r.stops]
            col = colors.get(r.vehicle, "#333")
            g = (geos or {}).get(r.vehicle)
            line = g.coords if (g is not None and g.coords) else None
            if line is None and road_geometry:
                line = osrm_geometry(pts, osrm_url)
                if line is None:
                    notes.append(r.vehicle)
            fg = folium.FeatureGroup(name=f"{r.vehicle} ({r.depot}) - {len(r.orders)} đơn, {r.km:.1f} km")
            dim = focus is not None and r.vehicle != focus
            folium.PolyLine(line or pts, color=col, weight=6 if (line and not dim) else 4,
                            opacity=0.25 if dim else 0.9,
                            dash_array=None if line else "8,6",
                            tooltip=f"{r.vehicle}: {' → '.join([r.depot] + r.orders + [r.depot])}").add_to(fg)
            fg.add_to(m)

    # kho
    for d in ds.depots.values():
        icon = folium.DivIcon(html=('<div style="background:#111;color:#fff;border:2px solid #fff;border-radius:4px;'
                                    'padding:2px 5px;font:bold 12px Arial;box-shadow:0 0 4px #000;white-space:nowrap">'
                                    f'&#9632; {html.escape(d.id)}</div>'), icon_size=(48, 22), icon_anchor=(24, 11))
        folium.Marker([d.lat, d.lon], tooltip=f"Kho {d.id}", icon=icon, z_index_offset=1000,
                      popup=folium.Popup(f"<b>Kho {html.escape(d.id)}</b><br>{html.escape(d.name)}<br>"
                                         f"{html.escape(d.address)}", max_width=280)).add_to(m)

    # điểm giao
    for o in ds.orders:
        if o.id in seqno:
            veh, s = seqno[o.id]
            col = colors.get(veh, "#333")
            late = s.late_min > 0
            label = str(s.seq)
            pop = (f"<b>{html.escape(o.id)}</b> - {html.escape(o.name)}<br>{html.escape(o.address)}<br>"
                   f"Xe <b>{veh}</b>, điểm thứ {s.seq}<br>Khung giờ {o.window_text}<br>"
                   f"Đến {fmt_hhmm(s.arrive)}, dỡ {fmt_hhmm(s.start)} - {fmt_hhmm(s.finish)}"
                   f"{' <b style=color:red>(TRỄ)</b>' if late else ''}<br>"
                   f"{o.kg:g} kg; {o.m3:g} m³; kho cho phép {';'.join(o.allowed)}")
            border = "#d00" if late else "#fff"
        else:
            col, label, border = "#9e9e9e", "×" if sol else "", "#555"
            why = dict(sol.unassigned).get(o.id, "") if sol else ""
            pop = (f"<b>{html.escape(o.id)}</b> - {html.escape(o.name)}<br>{html.escape(o.address)}<br>"
                   f"Khung giờ {o.window_text}; {o.kg:g} kg; {o.m3:g} m³"
                   + (f"<br><b>Chưa phục vụ:</b> {html.escape(why)}" if why else ""))
        icon = folium.DivIcon(html=(f'<div style="background:{col};color:#fff;border:2px solid {border};'
                                    'border-radius:50%;width:24px;height:24px;line-height:20px;text-align:center;'
                                    f'font:bold 11px Arial;box-shadow:0 0 3px #000">{label}</div>'),
                              icon_size=(24, 24), icon_anchor=(12, 12))
        folium.Marker([o.lat, o.lon], icon=icon, tooltip=f"{o.id} {o.name}",
                      popup=folium.Popup(pop, max_width=300)).add_to(m)

    if sol:
        folium.LayerControl(collapsed=False).add_to(m)
        real = road_geometry or any(g.coords for g in (geos or {}).values())
        legend = ("Nét đứt: nối thẳng theo thứ tự ghé (chưa lấy đường thực)" if not real
                  else "Nét liền: đường thực theo mạng đường")
        if notes:
            legend += f"; không lấy được đường thực cho {', '.join(notes)}"
        m.get_root().html.add_child(folium.Element(
            '<div style="position:fixed;bottom:30px;left:12px;z-index:9999;background:#fff;padding:10px 14px;'
            'border:1px solid #DAE1DE;border-radius:12px;box-shadow:0 6px 20px rgba(20,32,29,.12);'
            "font:12px 'Be Vietnam Pro','Segoe UI',Arial;color:#14201D;max-width:440px;line-height:1.5\">"
            f'<b>{html.escape(sol.method)}</b><br><span style="color:#55635E">{legend}.<br>'
            'Số trên điểm là thứ tự ghé, viền đỏ là giao trễ, xám có dấu × là chưa phục vụ. '
            'Dữ liệu bản đồ © OpenStreetMap contributors.</span></div>'))
    if focus and sol:
        r = next((x for x in sol.routes if x.vehicle == focus), None)
        if r is not None:
            g = (geos or {}).get(focus)
            pts = (g.coords if g is not None and g.coords else [ds.coords(s.loc) for s in r.stops])
            m.fit_bounds([[min(p[0] for p in pts), min(p[1] for p in pts)],
                          [max(p[0] for p in pts), max(p[1] for p in pts)]], padding=(30, 30))
    return _inline_assets(m.get_root().render())


def build_google_map(ds: Dataset, sol: Optional[Solution], geos: dict, api_key: str,
                     focus: Optional[str], hidden: set) -> str:
    """Bản đồ Google Maps (Maps JavaScript API). Dữ liệu tuyến chỉ nhúng vào trang để hiển thị, không lưu ra tệp."""
    import json
    colors = vehicle_colors(ds)
    data = {"depots": [], "orders": [], "routes": [], "focus": focus or ""}
    for d in ds.depots.values():
        data["depots"].append({"id": d.id, "lat": d.lat, "lng": d.lon,
                               "html": f"<b>Kho {html.escape(d.id)}</b><br>{html.escape(d.name)}<br>{html.escape(d.address)}"})
    seqno = {}
    if sol:
        for r in sol.routes:
            for s in r.stops:
                if s.kind == STOP_LABEL:
                    seqno[s.loc] = (r.vehicle, s)
    unassigned = dict(sol.unassigned) if sol else {}
    for o in ds.orders:
        if o.id in seqno:
            veh, s = seqno[o.id]
            if veh in hidden:
                continue
            info = (f"<b>{html.escape(o.id)}</b> - {html.escape(o.name)}<br>{html.escape(o.address)}<br>"
                    f"Xe <b>{veh}</b>, điểm thứ {s.seq}, khung giờ {o.window_text}<br>"
                    f"Đến {fmt_hhmm(s.arrive)}, dỡ {fmt_hhmm(s.start)}–{fmt_hhmm(s.finish)}"
                    + (", <b style='color:#B42318'>TRỄ</b>" if s.late_min > 0 else "")
                    + f"<br>{o.kg:g} kg, {o.m3:g} m³")
            data["orders"].append({"lat": o.lat, "lng": o.lon, "label": str(s.seq), "color": colors.get(veh, "#333"),
                                   "late": s.late_min > 0, "veh": veh, "title": f"{o.id} {o.name}", "html": info})
        else:
            info = (f"<b>{html.escape(o.id)}</b> - {html.escape(o.name)}<br>{html.escape(o.address)}<br>"
                    f"Khung giờ {o.window_text}, {o.kg:g} kg, {o.m3:g} m³"
                    + (f"<br><b>Chưa phục vụ:</b> {html.escape(unassigned[o.id])}" if o.id in unassigned else ""))
            data["orders"].append({"lat": o.lat, "lng": o.lon, "label": "×" if sol else "", "color": "#9e9e9e",
                                   "late": False, "veh": "", "title": f"{o.id} {o.name}", "html": info})
    if sol:
        for r in sol.routes:
            if r.vehicle in hidden:
                continue
            g = geos.get(r.vehicle)
            real = g is not None and bool(g.coords)
            path = g.coords if real else [ds.coords(s.loc) for s in r.stops]
            data["routes"].append({"veh": r.vehicle, "color": colors.get(r.vehicle, "#333"), "real": real,
                                   "path": [[round(a, 6), round(b, 6)] for a, b in path],
                                   "title": f"{r.vehicle}: {' → '.join([r.depot] + r.orders + [r.depot])}"})
    method = html.escape(sol.method) if sol else "Chưa có phương án"
    return GOOGLE_TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False)) \
        .replace("__KEY__", html.escape(api_key.strip(), quote=True)).replace("__METHOD__", method)


GOOGLE_TEMPLATE = """<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>html,body,#map{height:100%;margin:0;padding:0;font-family:'Be Vietnam Pro','Segoe UI',Arial,sans-serif;color:#14201D}
#legend{position:absolute;left:12px;bottom:26px;background:#fff;padding:10px 14px;border-radius:12px;
border:1px solid #DAE1DE;box-shadow:0 6px 20px rgba(20,32,29,.12);font-size:12px;max-width:440px;line-height:1.5}
#legend span{color:#55635E}
#err{display:none;position:absolute;inset:0;background:#fff;padding:40px;font-size:15px;color:#991b1b}</style></head>
<body><div id="map"></div><div id="legend"><b>__METHOD__</b><br><span>Nét liền có mũi tên là đường thực (Google Routes), nét đứt là nối thẳng khi chưa lấy
đường thực.<br>Số trên điểm là thứ tự ghé, viền đỏ là giao trễ, xám có dấu × là chưa phục vụ.</span></div>
<div id="err"></div>
<script>
const DATA = __DATA__;
function showErr(msg){const e=document.getElementById('err');e.style.display='block';e.innerHTML=msg;}
window.gm_authFailure=function(){showErr('<h3>Google Maps từ chối API key</h3>Kiểm tra: key đúng, đã bật '+
 '<b>Maps JavaScript API</b> và <b>Routes API</b>, đã gắn tài khoản thanh toán, không giới hạn HTTP referrer.'+
 '<br><br>Có thể chuyển sang nguồn bản đồ OpenStreetMap trong ứng dụng.');};
function initMap(){
  const map=new google.maps.Map(document.getElementById('map'),{zoom:12,center:{lat:10.78,lng:106.68},
    mapTypeControl:true,streetViewControl:false,fullscreenControl:true,clickableIcons:false});
  const iw=new google.maps.InfoWindow(); const all=new google.maps.LatLngBounds(); const fb=new google.maps.LatLngBounds();
  DATA.routes.forEach(r=>{
    const dim = DATA.focus && r.veh!==DATA.focus;
    const path=r.path.map(p=>({lat:p[0],lng:p[1]}));
    path.forEach(p=>{all.extend(p); if(r.veh===DATA.focus) fb.extend(p);});
    const op = dim?0.25:0.9;
    const icons = r.real ? [{icon:{path:google.maps.SymbolPath.FORWARD_OPEN_ARROW,scale:2.2,strokeColor:r.color,strokeOpacity:op},offset:'40px',repeat:'110px'}]
                         : [{icon:{path:'M 0,-1 0,1',strokeOpacity:op,strokeColor:r.color,scale:3},offset:'0',repeat:'14px'}];
    const pl=new google.maps.Polyline({path,map,strokeColor:r.color,strokeOpacity:r.real?op:0,strokeWeight:dim?4:6,icons,zIndex:dim?1:5});
    pl.addListener('click',e=>{iw.setContent('<b>'+r.title+'</b>');iw.setPosition(e.latLng);iw.open(map);});
  });
  DATA.orders.forEach(o=>{
    const dim = DATA.focus && o.veh && o.veh!==DATA.focus;
    const m=new google.maps.Marker({position:{lat:o.lat,lng:o.lng},map,title:o.title,opacity:dim?0.4:1,zIndex:dim?2:10,
      label:o.label?{text:o.label,color:'#fff',fontSize:'11px',fontWeight:'700'}:null,
      icon:{path:google.maps.SymbolPath.CIRCLE,scale:11,fillColor:o.color,fillOpacity:1,strokeColor:o.late?'#d00':'#fff',strokeWeight:o.late?3:2}});
    all.extend(m.getPosition());
    m.addListener('click',()=>{iw.setContent(o.html);iw.open(map,m);});
  });
  DATA.depots.forEach(d=>{
    const m=new google.maps.Marker({position:{lat:d.lat,lng:d.lng},map,title:'Kho '+d.id,zIndex:20,
      label:{text:d.id,color:'#fff',fontSize:'10px',fontWeight:'700'},
      icon:{path:'M -14,-9 L 14,-9 L 14,9 L -14,9 Z',scale:1,fillColor:'#111827',fillOpacity:1,strokeColor:'#fff',strokeWeight:2}});
    all.extend(m.getPosition());
    m.addListener('click',()=>{iw.setContent(d.html);iw.open(map,m);});
  });
  map.fitBounds(DATA.focus && !fb.isEmpty() ? fb : all, 40);
}
</script>
<script async src="https://maps.googleapis.com/maps/api/js?key=__KEY__&callback=initMap&language=vi&region=VN&loading=async"></script>
</body></html>"""


# Folium dùng $(`<div>...</div>`) của jQuery để tạo nội dung popup; thay bằng hàm tối giản trả về phần tử DOM.
_JQ_SHIM = ("<script>window.$=window.$||function(h){var t=document.createElement('template');"
            "t.innerHTML=String(h).trim();return t.content.firstElementChild;};</script>")


def _inline_assets(page: str) -> str:
    """Nhúng Leaflet vào HTML (không phụ thuộc CDN): bản đồ vẫn hiện điểm và tuyến khi không có Internet,
    chỉ thiếu nền bản đồ. Bỏ các thư viện CDN không dùng (jQuery, Bootstrap, Font Awesome, awesome-markers)."""
    import re
    base = app_root() / "assets" / "leaflet"
    js, css = base / "leaflet.js", base / "leaflet.css"
    if not (js.is_file() and css.is_file()):
        return page
    page = re.sub(r'<script src="https://cdn\.jsdelivr\.net/npm/leaflet@[^"]+/dist/leaflet\.js"></script>',
                  lambda _: "<script>" + js.read_text(encoding="utf-8") + "</script>" + _JQ_SHIM, page)
    page = re.sub(r'<link rel="stylesheet" href="https://cdn\.jsdelivr\.net/npm/leaflet@[^"]+/dist/leaflet\.css"\s*/?>',
                  lambda _: "<style>" + css.read_text(encoding="utf-8") + "</style>", page)
    for pat in (r'<script src="https://code\.jquery\.com/[^"]+"></script>',
                r'<script src="https://cdn\.jsdelivr\.net/npm/bootstrap@[^"]+"></script>',
                r'<script src="https://cdnjs\.cloudflare\.com/ajax/libs/Leaflet\.awesome-markers/[^"]+"></script>',
                r'<link rel="stylesheet" href="https://cdn\.jsdelivr\.net/npm/bootstrap@[^"]+"\s*/?>',
                r'<link rel="stylesheet" href="https://cdn\.jsdelivr\.net/npm/@fortawesome/[^"]+"\s*/?>',
                r'<link rel="stylesheet" href="https://cdnjs\.cloudflare\.com/ajax/libs/Leaflet\.awesome-markers/[^"]+"\s*/?>',
                r'<link rel="stylesheet" href="https://cdn\.jsdelivr\.net/gh/python-visualization/[^"]+"\s*/?>'):
        page = re.sub(pat, "", page)
    return page
