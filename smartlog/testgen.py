# -*- coding: utf-8 -*-
"""Sinh bộ dữ liệu kiểm thử mở rộng (data/kiem_thu): nhiều quy mô, tình huống biên, dữ liệu lỗi và vận hành nhiều ngày.

Mọi bộ dữ liệu được sinh lại y hệt từ một hạt giống cố định (seed), nên nhóm và người chấm chạy lại sẽ ra cùng dữ liệu.
Tọa độ khách hàng là điểm giả lập rải quanh trung tâm các quận, huyện của TP.HCM; tên khách hàng là tên giả lập.
Mỗi kịch bản khai báo luôn kết quả mong đợi để smartlog.stress tự đối chiếu.
"""
from __future__ import annotations

import csv
import math
import random
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .models import DEPOT_COLS, ORDER_COLS, VEHICLE_COLS

# ----------------------------------------------------------------------------- địa bàn
# (tên, vĩ độ, kinh độ, trọng số xuất hiện): trung tâm gần đúng của các quận, huyện
DISTRICTS = [
    ("Quận 1", 10.7769, 106.7009, 6), ("Quận 3", 10.7843, 106.6844, 5), ("Quận 4", 10.7578, 106.7013, 3),
    ("Quận 5", 10.7540, 106.6634, 4), ("Quận 6", 10.7480, 106.6352, 3), ("Quận 7", 10.7340, 106.7215, 5),
    ("Quận 8", 10.7240, 106.6286, 3), ("Quận 10", 10.7746, 106.6679, 4), ("Quận 11", 10.7629, 106.6503, 3),
    ("Quận 12", 10.8672, 106.6413, 4), ("Bình Thạnh", 10.8106, 106.7091, 6), ("Gò Vấp", 10.8387, 106.6653, 5),
    ("Phú Nhuận", 10.7992, 106.6803, 4), ("Tân Bình", 10.8015, 106.6527, 5), ("Tân Phú", 10.7900, 106.6281, 4),
    ("Bình Tân", 10.7653, 106.6037, 4), ("TP. Thủ Đức", 10.8494, 106.7537, 7), ("Nhà Bè", 10.6950, 106.7046, 1),
    ("Hóc Môn", 10.8890, 106.5953, 1), ("Bình Chánh", 10.6874, 106.5939, 1),
]
OUTER = [("Củ Chi", 10.9733, 106.4931), ("Cần Giờ", 10.4114, 106.9547)]

DEPOTS = {
    "K01": ("SPX Express - Bưu cục PN/Cầu Kiệu", "53 Cù Lao, Cầu Kiệu, Hồ Chí Minh", 10.80013297922369, 106.6893717551218),
    "K02": ("Kho J&T 028H87", "RQF5+C29, Thủ Đức, Hồ Chí Minh", 10.82450621022111, 106.7561346402375),
    "K03": ("Kho giả lập Bình Tân", "Bình Tân, Hồ Chí Minh (điểm giả lập)", 10.7530, 106.6050),
    "K04": ("Kho giả lập Quận 7", "Quận 7, Hồ Chí Minh (điểm giả lập)", 10.7290, 106.7180),
}
# loại xe: tải trọng kg, thể tích m3, chi phí VND/km, chi phí cố định VND/ca (giả định thử nghiệm)
VTYPES = {
    "1t25": (1250, 8, 9000, 600_000),
    "2t5": (2500, 15, 12000, 800_000),
    "5t": (5000, 25, 16000, 1_200_000),
    "xe_may": (150, 0.5, 3000, 250_000),
}
SHOPS = ["Cửa hàng tiện lợi", "Tạp hóa", "Nhà thuốc", "Quán cà phê", "Siêu thị mini", "Cửa hàng điện máy",
         "Văn phòng", "Nhà hàng", "Cửa hàng vật tư", "Shop thời trang"]


def _hav(a, b):
    r = 6371.0088
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


# ----------------------------------------------------------------------------- sinh dữ liệu
@dataclass
class Gen:
    seed: int
    rnd: random.Random = field(init=False)

    def __post_init__(self):
        self.rnd = random.Random(self.seed)

    def point(self, outer: bool = False):
        r = self.rnd
        if outer:
            name, la, lo = r.choice(OUTER)
            sd = 0.02
        else:
            name, la, lo, _w = r.choices(DISTRICTS, weights=[d[3] for d in DISTRICTS])[0]
            sd = 0.010
        return name, round(la + r.gauss(0, sd), 6), round(lo + r.gauss(0, sd), 6)

    def window(self, kind: Optional[str] = None):
        r = self.rnd
        kind = kind or r.choices(["ca_ngay", "sang", "chieu", "hep"], weights=[40, 25, 20, 15])[0]
        if kind == "ca_ngay":
            return 7 * 60, 18 * 60
        if kind == "sang":
            return 7 * 60, 11 * 60
        if kind == "chieu":
            return 13 * 60, 17 * 60
        a = r.choice(range(8 * 60, 15 * 60 + 1, 30))
        return a, a + 120

    def goods(self, heavy_share=0.12, bulky_share=0.10):
        r = self.rnd
        u = r.random()
        if u < heavy_share:
            kg = r.uniform(400, 900)
            dens = r.uniform(250, 450)
        elif u < heavy_share + bulky_share:
            kg = r.uniform(40, 160)
            dens = r.uniform(25, 60)          # hàng nhẹ nhưng cồng kềnh (nệm, thùng xốp)
        else:
            kg = min(380.0, r.lognormvariate(math.log(120), 0.55))
            dens = r.uniform(150, 350)
        kg = round(max(5.0, kg), 1)
        m3 = round(max(0.02, kg / dens), 2)
        svc = int(min(45, max(8, round(8 + kg / 40 + r.uniform(-2, 4)))))
        return kg, m3, svc

    def orders(self, n: int, depots: List[str], prefix="D", outer_share=0.0, start=1, restrict_share=0.3,
               window_kind: Optional[str] = None, heavy_share=0.12, bulky_share=0.10) -> List[dict]:
        out = []
        for i in range(start, start + n):
            outer = self.rnd.random() < outer_share
            dist, la, lo = self.point(outer)
            kg, m3, svc = self.goods(heavy_share, bulky_share)
            a, b = self.window(window_kind)
            if len(depots) > 1 and self.rnd.random() < restrict_share:
                near = min(depots, key=lambda k: _hav((la, lo), DEPOTS[k][2:]))
                allowed = [near]
            else:
                allowed = list(depots)
            out.append({"ma_don": f"{prefix}{i:03d}", "ten_khach_hang": f"{self.rnd.choice(SHOPS)} {dist} #{i:03d}",
                        "dia_chi": f"{dist}, TP. Hồ Chí Minh (điểm giả lập)", "vi_do": la, "kinh_do": lo,
                        "khoi_luong_kg": kg, "the_tich_m3": m3, "thoi_gian_phuc_vu_phut": svc,
                        "gio_bat_dau": _hhmm(a), "gio_ket_thuc": _hhmm(b), "kho_phuc_vu": ";".join(allowed)})
        return out


def fleet(spec: Dict[str, List[str]], shift=("06:00", "19:00")) -> List[dict]:
    """spec: {kho: [loại xe, ...]} -> danh sách xe V01, V02..."""
    out, k = [], 1
    for dep, types in spec.items():
        for t in types:
            kg, m3, ckm, fx = VTYPES[t]
            out.append({"ma_xe": f"V{k:02d}", "ma_kho_quan_ly": dep, "tai_trong_kg": kg, "the_tich_m3": m3,
                        "gio_bat_dau_ca": shift[0], "gio_ket_thuc_ca": shift[1], "chi_phi_vnd_km": ckm,
                        "chi_phi_co_dinh_vnd": fx})
            k += 1
    return out


def depots_rows(ids: List[str]) -> List[dict]:
    return [{"ma_kho": k, "ten_kho": DEPOTS[k][0], "dia_chi": DEPOTS[k][1], "vi_do": DEPOTS[k][2],
             "kinh_do": DEPOTS[k][3]} for k in ids]


def write_csv(path: Path, cols: List[str], rows: List[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def write_dataset(folder: Path, deps, vehs, ords):
    write_csv(folder / "depots.csv", DEPOT_COLS, deps)
    write_csv(folder / "vehicles.csv", VEHICLE_COLS, vehs)
    write_csv(folder / "orders.csv", ORDER_COLS, ords)


# ----------------------------------------------------------------------------- đặc tả kịch bản
@dataclass
class Spec:
    id: str
    group: str          # Quy mô | Nghiệp vụ biên | Dữ liệu lỗi | Vận hành nhiều ngày
    title: str
    purpose: str
    expect_text: str
    build: Callable[[Path], None]
    # kết quả mong đợi để đối chiếu tự động
    expect_error_codes: List[str] = field(default_factory=list)   # có ERROR với các mã này -> không được lập kế hoạch
    expect_warning_codes: List[str] = field(default_factory=list)
    expect_all_served: Optional[bool] = None
    expect_unserved: List[str] = field(default_factory=list)       # các đơn chắc chắn phải nằm ở danh sách chưa giao
    expect_reason_words: List[str] = field(default_factory=list)   # từ khóa phải có trong lý do của các đơn đó
    expect_max_vehicles: Optional[int] = None
    expect_min_served_rate: Optional[float] = None
    speed_kmh: float = 25.0
    time_limit_s: Optional[int] = None                             # None: tự chọn theo số đơn
    remove_vehicles: List[str] = field(default_factory=list)       # sự cố: xe không chạy được trong ngày
    day: Optional[int] = None


def _base_small(folder: Path, seed=101, n=12):
    g = Gen(seed)
    write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5"], "K02": ["2t5", "2t5"]}),
                  g.orders(n, ["K01", "K02"]))


_TONES = {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}


def to_cp1258(text: str) -> bytes:
    """Mã hóa như Windows-1258: chữ có dấu thanh được tách thành chữ gốc + dấu thanh tổ hợp."""
    import unicodedata
    out = []
    for ch in text:
        try:
            ch.encode("cp1258")
            out.append(ch)
        except UnicodeEncodeError:
            d = unicodedata.normalize("NFD", ch)
            out.append(unicodedata.normalize("NFC", "".join(c for c in d if c not in _TONES)) +
                       "".join(c for c in d if c in _TONES))
    return "".join(out).encode("cp1258", errors="replace")


def _mutate(folder: Path, fname: str, fn: Callable[[str], str], encoding="utf-8-sig"):
    p = folder / fname
    text = p.read_text(encoding="utf-8-sig")
    if encoding == "cp1258":
        p.write_bytes(to_cp1258(fn(text)))
        return
    with open(p, "w", encoding=encoding, newline="") as fh:
        fh.write(fn(text))


def _edit_cell(folder: Path, fname: str, row: int, col: str, value: str):
    """Sửa một ô (row tính từ 1 = dòng dữ liệu đầu tiên)."""
    p = folder / fname
    with open(p, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
        cols = list(rows[0].keys())
    rows[row - 1][col] = value
    write_csv(p, cols, rows)


def _drop_col(folder: Path, fname: str, col: str):
    p = folder / fname
    with open(p, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    cols = [c for c in rows[0].keys() if c != col]
    write_csv(p, cols, rows)


def _excel_vn(text: str) -> str:
    """Giả lập Excel cài vùng Việt Nam: dấu phân cách ';' và dấu thập phân ','."""
    out = []
    for line in text.splitlines():
        cells = next(csv.reader([line]))
        conv = []
        for c in cells:
            try:
                float(c)
                c = c.replace(".", ",")
            except ValueError:
                pass
            conv.append(c)
        out.append(";".join(f'"{c}"' if ";" in c else c for c in conv))
    return "\r\n".join(out) + "\r\n"


def specs() -> List[Spec]:
    S: List[Spec] = []

    # ------------------------------------------------------------------ A. quy mô (dữ liệu hợp lệ)
    def scale(n, deps, fleet_spec, seed, outer=0.0):
        def b(folder):
            g = Gen(seed)
            write_dataset(folder, depots_rows(deps), fleet(fleet_spec), g.orders(n, deps, outer_share=outer))
        return b

    S.append(Spec("Q01", "Quy mô", "1 đơn, 1 xe, 1 kho", "Trường hợp nhỏ nhất: chương trình không lỗi khi chỉ có một đơn.",
                  "Giao 1/1 đơn bằng 1 xe, kết quả hợp lệ.",
                  scale(1, ["K01"], {"K01": ["2t5"]}, 11), expect_all_served=True, expect_max_vehicles=1))
    S.append(Spec("Q02", "Quy mô", "5 đơn, 1 kho, 2 xe", "Cửa hàng nhỏ, một kho.",
                  "Giao đủ 5 đơn, 1 xe là đủ.",
                  scale(5, ["K01"], {"K01": ["2t5", "2t5"]}, 12), expect_all_served=True, expect_max_vehicles=1))
    S.append(Spec("Q03", "Quy mô", "50 đơn, 2 kho, 8 xe", "Quy mô một chi nhánh giao hàng trong ngày.",
                  "Giao từ 95% số đơn trở lên, kết quả hợp lệ.",
                  scale(50, ["K01", "K02"], {"K01": ["2t5"] * 3 + ["1t25"], "K02": ["2t5"] * 3 + ["1t25"]}, 13),
                  expect_min_served_rate=0.95))
    S.append(Spec("Q04", "Quy mô", "100 đơn, 3 kho, 15 xe", "Quy mô trung bình của một doanh nghiệp giao hàng nội thành.",
                  "Giao từ 95% số đơn trở lên, kết quả hợp lệ, thời gian tính chấp nhận được.",
                  scale(100, ["K01", "K02", "K03"], {"K01": ["2t5"] * 4 + ["1t25"], "K02": ["2t5"] * 4 + ["1t25"],
                                                     "K03": ["2t5"] * 4 + ["1t25"]}, 14),
                  expect_min_served_rate=0.95))
    S.append(Spec("Q05", "Quy mô", "200 đơn, 4 kho, 26 xe", "Quy mô lớn, kiểm tra khả năng mở rộng.",
                  "Giao từ 95% số đơn trở lên, kết quả hợp lệ.",
                  scale(200, ["K01", "K02", "K03", "K04"],
                        {k: ["2t5"] * 5 + ["1t25", "5t"] if k in ("K01", "K02") else ["2t5"] * 5 + ["1t25"]
                         for k in ["K01", "K02", "K03", "K04"]}, 15),
                  expect_min_served_rate=0.95))
    S.append(Spec("Q06", "Quy mô", "300 đơn, 4 kho, 36 xe", "Thử giới hạn: số đơn gấp 10 lần bộ thực nghiệm lớn nhất.",
                  "Có phương án hợp lệ; ghi nhận thời gian tính và tỷ lệ phục vụ.",
                  scale(300, ["K01", "K02", "K03", "K04"],
                        {k: ["2t5"] * 7 + ["1t25", "5t"] for k in ["K01", "K02", "K03", "K04"]}, 16),
                  expect_min_served_rate=0.90))

    # ------------------------------------------------------------------ B. nghiệp vụ biên (dữ liệu hợp lệ)
    def b01(folder):  # đơn nặng đúng bằng tải trọng
        g = Gen(21)
        o = g.orders(6, ["K01"])
        o[0].update(khoi_luong_kg=2500, the_tich_m3=6.0, thoi_gian_phuc_vu_phut=40, gio_bat_dau="07:00", gio_ket_thuc="18:00")
        write_dataset(folder, depots_rows(["K01"]), fleet({"K01": ["2t5", "2t5"]}), o)
    S.append(Spec("B01", "Nghiệp vụ biên", "Đơn nặng đúng bằng tải trọng xe",
                  "Biên của ràng buộc tải trọng: 2.500 kg trên xe 2.500 kg phải được nhận.",
                  "Đơn D001 (2.500 kg) được giao bằng một xe riêng; giao đủ 6 đơn.", b01, expect_all_served=True))

    def b02(folder):  # vượt tải 0,1 kg
        g = Gen(22)
        o = g.orders(6, ["K01"])
        o[0].update(khoi_luong_kg=2500.1, the_tich_m3=6.0, gio_bat_dau="07:00", gio_ket_thuc="18:00")
        write_dataset(folder, depots_rows(["K01"]), fleet({"K01": ["2t5", "2t5"]}), o)
    S.append(Spec("B02", "Nghiệp vụ biên", "Đơn vượt tải trọng 0,1 kg",
                  "Biên của ràng buộc tải trọng: chỉ vượt 0,1 kg cũng không được xếp.",
                  "D001 nằm trong danh sách chưa giao với lý do vượt tải; 5 đơn còn lại được giao.",
                  b02, expect_warning_codes=["W_FEAS_ORDER_TOO_HEAVY"], expect_unserved=["D001"],
                  expect_reason_words=["tải"]))

    def b03(folder):  # nhiều đơn cùng địa chỉ
        g = Gen(23)
        o = g.orders(10, ["K01", "K02"])
        for k in range(6):
            o[k].update(vi_do=10.7905, kinh_do=106.7180, dia_chi="Tòa nhà giả lập, Bình Thạnh",
                        ten_khach_hang=f"Căn hộ {k + 1:02d} - chung cư giả lập", gio_bat_dau="08:00", gio_ket_thuc="17:00")
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5"], "K02": ["2t5"]}), o)
    S.append(Spec("B03", "Nghiệp vụ biên", "6 đơn cùng một tòa nhà",
                  "Nhiều đơn cùng tọa độ (khoảng cách 0 km giữa các điểm).",
                  "Giao đủ 10 đơn; các đơn cùng tòa nhà được gom chung một xe.", b03,
                  expect_all_served=True))

    def b04(folder):  # khung giờ 15 phút
        g = Gen(24)
        o = g.orders(8, ["K01"])
        for k, a in enumerate([480, 540, 600, 660]):
            o[k].update(gio_bat_dau=_hhmm(a), gio_ket_thuc=_hhmm(a + 15), thoi_gian_phuc_vu_phut=10)
        write_dataset(folder, depots_rows(["K01"]), fleet({"K01": ["2t5", "2t5", "2t5"]}), o)
    S.append(Spec("B04", "Nghiệp vụ biên", "Khung giờ nhận hàng chỉ 15 phút",
                  "Khách hẹn giờ rất chặt (giao đúng 08:00-08:15...).",
                  "Giao đủ 8 đơn, không đơn nào trễ.", b04, expect_all_served=True))

    def b05(folder):  # khung giờ trước ca xe
        g = Gen(25)
        o = g.orders(6, ["K01"])
        o[0].update(gio_bat_dau="05:00", gio_ket_thuc="05:40")
        write_dataset(folder, depots_rows(["K01"]), fleet({"K01": ["2t5", "2t5"]}), o)
    S.append(Spec("B05", "Nghiệp vụ biên", "Khách chỉ nhận hàng trước giờ xe bắt đầu ca",
                  "Khung giờ 05:00-05:40 trong khi mọi xe bắt đầu ca lúc 06:00.",
                  "D001 chưa giao, lý do không kịp khung giờ; 5 đơn còn lại được giao.", b05,
                  expect_warning_codes=["W_FEAS_TIME"], expect_unserved=["D001"], expect_reason_words=["giờ"]))

    def b06(folder):  # ca xe ngắn
        g = Gen(26)
        write_dataset(folder, depots_rows(["K01"]), fleet({"K01": ["2t5", "2t5"]}, shift=("08:00", "11:00")),
                      g.orders(24, ["K01"], window_kind="ca_ngay"))
    S.append(Spec("B06", "Nghiệp vụ biên", "Ca xe chỉ 3 giờ (08:00-11:00), 24 đơn",
                  "Xe làm nửa buổi: không đủ thời gian giao hết, phải bỏ bớt đơn thay vì về kho muộn.",
                  "Một số đơn chưa giao với lý do hết ca/không kịp giờ; mọi xe về kho trước 11:00.", b06,
                  expect_all_served=False))

    def b07(folder):  # đội xe nhiều loại
        g = Gen(27)
        write_dataset(folder, depots_rows(["K01", "K02"]),
                      fleet({"K01": ["xe_may", "xe_may", "1t25", "2t5", "5t"], "K02": ["xe_may", "1t25", "2t5", "5t"]}),
                      g.orders(30, ["K01", "K02"], heavy_share=0.15))
    S.append(Spec("B07", "Nghiệp vụ biên", "Đội xe nhiều loại (xe máy đến xe 5 tấn)",
                  "Xe khác nhau về tải trọng, thể tích và chi phí; bộ giải phải chọn tổ hợp xe rẻ.",
                  "Giao đủ 30 đơn, không đơn nào trên xe máy vượt 150 kg.", b07, expect_all_served=True))

    def b08(folder):  # đơn chỉ thuộc kho không có xe
        g = Gen(28)
        o = g.orders(8, ["K01", "K02"], restrict_share=0.0)
        for k in range(3):
            o[k]["kho_phuc_vu"] = "K02"
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5"]}), o)
    S.append(Spec("B08", "Nghiệp vụ biên", "Đơn chỉ được giao từ kho không có xe",
                  "3 đơn chỉ được giao từ K02 nhưng K02 không có xe nào trong ngày.",
                  "D001-D003 chưa giao, lý do không có xe của kho được phép; 5 đơn còn lại được giao.", b08,
                  expect_warning_codes=["W_FEAS_NO_VEHICLE"], expect_unserved=["D001", "D002", "D003"],
                  expect_reason_words=["kho"]))

    def b09(folder):  # hàng cồng kềnh
        g = Gen(29)
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5"], "K02": ["2t5", "2t5"]}),
                      g.orders(25, ["K01", "K02"], heavy_share=0.0, bulky_share=0.8))
    S.append(Spec("B09", "Nghiệp vụ biên", "Hàng nhẹ nhưng cồng kềnh",
                  "Thể tích (không phải khối lượng) quyết định số xe.",
                  "Kết quả hợp lệ; thể tích, không phải tải trọng, là giới hạn chặt.", b09))

    def b10(folder):  # lắp đặt lâu
        g = Gen(30)
        o = g.orders(16, ["K01", "K02"])
        for r in o:
            r["thoi_gian_phuc_vu_phut"] = g.rnd.choice([60, 75, 90])
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5", "2t5"], "K02": ["2t5", "2t5", "2t5"]}), o)
    S.append(Spec("B10", "Nghiệp vụ biên", "Giao kèm lắp đặt (60-90 phút mỗi điểm)",
                  "Thời gian phục vụ dài: thời gian, không phải tải, quyết định số xe.",
                  "Kết quả hợp lệ; số xe nhiều hơn so với khi chỉ xét tải trọng.", b10))

    def b11(folder):  # ngoại thành
        g = Gen(31)
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5", "2t5"], "K02": ["2t5", "2t5"]}),
                      g.orders(20, ["K01", "K02"], outer_share=0.3))
    S.append(Spec("B11", "Nghiệp vụ biên", "30% đơn ở Củ Chi, Cần Giờ",
                  "Điểm giao xa (40-60 km): kiểm tra giờ về kho và chi phí theo km.",
                  "Kết quả hợp lệ; mọi xe về kho trước giờ hết ca.", b11))

    def b12(folder):  # cao điểm buổi sáng
        g = Gen(32)
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5"], "K02": ["2t5", "2t5"]}),
                      g.orders(40, ["K01", "K02"], window_kind="sang"))
    S.append(Spec("B12", "Nghiệp vụ biên", "40 đơn đều đòi giao buổi sáng (07:00-11:00)",
                  "Cao điểm buổi sáng với 4 xe. Thiết kế ban đầu dự đoán sẽ phải bỏ đơn; lần chạy đầu cho thấy 4 xe "
                  "vẫn giao kịp cả 40 đơn, nên kỳ vọng được sửa và thêm B13 cho trường hợp quá tải thật.",
                  "Giao đủ 40 đơn trong buổi sáng, không đơn nào trễ.", b12, expect_all_served=True))

    def b13(folder):  # quá tải buổi sáng
        g = Gen(33)
        write_dataset(folder, depots_rows(["K01", "K02"]), fleet({"K01": ["2t5", "2t5"], "K02": ["2t5", "2t5"]}),
                      g.orders(70, ["K01", "K02"], window_kind="sang"))
    S.append(Spec("B13", "Nghiệp vụ biên", "70 đơn buổi sáng, chỉ 4 xe (quá tải thật)",
                  "Cao điểm vượt năng lực: phải để lại đơn kèm lý do thay vì giao trễ.",
                  "Có đơn chưa giao kèm lý do; không đơn nào giao trễ; phần còn lại vẫn hợp lệ.", b13,
                  expect_all_served=False))

    # ------------------------------------------------------------------ C. dữ liệu lỗi thường gặp khi nhập tay
    def err(id_, title, purpose, expect_text, mutate, codes, warn=None, expect_all=None):
        def b(folder):
            _base_small(folder)
            mutate(folder)
        S.append(Spec(id_, "Dữ liệu lỗi", title, purpose, expect_text, b, expect_error_codes=codes,
                      expect_warning_codes=warn or [], expect_all_served=expect_all))

    err("E01", "Thiếu cột kho_phuc_vu", "Người nhập xóa nhầm một cột bắt buộc.",
        "Báo ERROR thiếu cột, không cho lập kế hoạch.", lambda f: _drop_col(f, "orders.csv", "kho_phuc_vu"),
        ["E_COLUMN_MISSING"])
    err("E02", "Khối lượng âm", "Gõ nhầm dấu trừ.", "ERROR ở đúng dòng, cột khoi_luong_kg.",
        lambda f: _edit_cell(f, "orders.csv", 3, "khoi_luong_kg", "-120"), ["E_NON_POSITIVE"])
    err("E03", "Giờ kết thúc trước giờ bắt đầu", "Đảo ngược khung giờ.", "ERROR khung giờ.",
        lambda f: (_edit_cell(f, "orders.csv", 2, "gio_bat_dau", "16:00"),
                   _edit_cell(f, "orders.csv", 2, "gio_ket_thuc", "09:00")), ["E_TIME_ORDER"])
    err("E04", "Mã kho không tồn tại", "Gõ K9 thay cho K01.", "ERROR tham chiếu kho.",
        lambda f: _edit_cell(f, "orders.csv", 4, "kho_phuc_vu", "K9"), ["E_REF_DEPOT"])
    err("E05", "Trùng mã đơn", "Sao chép dòng mà quên đổi mã.", "ERROR trùng mã.",
        lambda f: _edit_cell(f, "orders.csv", 5, "ma_don", "D001"), ["E_DUP_ID"])
    err("E06", "Đảo vĩ độ và kinh độ", "Dán tọa độ từ bản đồ theo thứ tự ngược.", "ERROR tọa độ ngoài phạm vi.",
        lambda f: (_edit_cell(f, "orders.csv", 2, "vi_do", "106.70123"),
                   _edit_cell(f, "orders.csv", 2, "kinh_do", "10.77654")), ["E_COORD_RANGE"])
    err("E07", "Tọa độ 0,0 (chưa lấy tọa độ)", "Địa chỉ chưa được định vị.", "ERROR tọa độ bằng 0.",
        lambda f: (_edit_cell(f, "orders.csv", 6, "vi_do", "0"), _edit_cell(f, "orders.csv", 6, "kinh_do", "0")),
        ["E_COORD_ZERO"])
    err("E08", "Giờ ghi kiểu '8h30'", "Nhập giờ theo thói quen.", "ERROR định dạng giờ.",
        lambda f: _edit_cell(f, "orders.csv", 2, "gio_bat_dau", "8h30"), ["E_TIME_FORMAT"])
    err("E09", "Khối lượng có chữ '500kg'", "Gõ cả đơn vị vào ô số.", "ERROR không phải số.",
        lambda f: _edit_cell(f, "orders.csv", 2, "khoi_luong_kg", "500kg"), ["E_NOT_NUMBER"])
    err("E10", "Xe có tải trọng 0", "Bỏ trống tải trọng xe rồi điền 0.", "ERROR giá trị phải dương.",
        lambda f: _edit_cell(f, "vehicles.csv", 2, "tai_trong_kg", "0"), ["E_NON_POSITIVE"])
    err("E11", "Tệp đơn hàng chỉ có dòng tiêu đề", "Quên dán dữ liệu.", "ERROR không có dữ liệu.",
        lambda f: _mutate(f, "orders.csv", lambda t: t.splitlines()[0] + "\r\n"), ["E_NO_DATA"])
    err("E12", "Thiếu tệp vehicles.csv", "Chép thiếu tệp khi gửi dữ liệu.", "ERROR thiếu tệp.",
        lambda f: (f / "vehicles.csv").unlink(), ["E_FILE_MISSING"])
    err("E13", "Ca xe kết thúc trước khi bắt đầu", "Gõ 06:00 thành giờ kết thúc.", "ERROR thứ tự giờ ca.",
        lambda f: (_edit_cell(f, "vehicles.csv", 1, "gio_bat_dau_ca", "19:00"),
                   _edit_cell(f, "vehicles.csv", 1, "gio_ket_thuc_ca", "06:00")), ["E_TIME_ORDER"])
    err("E14", "Đơn để trống kho phục vụ", "Quên điền kho.", "ERROR ô bắt buộc để trống.",
        lambda f: _edit_cell(f, "orders.csv", 7, "kho_phuc_vu", ""), ["E_EMPTY"])
    err("E15", "Lưu bằng Excel cài vùng Việt Nam (dấu ';' và dấu phẩy thập phân)",
        "Nhân viên mở tệp bằng Excel rồi Save As CSV trên máy cài tiếng Việt.",
        "Báo lỗi rõ ràng, chỉ cách xử lý (không được báo nhầm sang lỗi khác hoặc treo ứng dụng).",
        lambda f: [_mutate(f, n, _excel_vn) for n in ("depots.csv", "vehicles.csv", "orders.csv")],
        ["E_DELIMITER"])
    err("E16", "Lưu bằng bảng mã Windows-1258 (không phải UTF-8)",
        "Excel cũ lưu CSV theo bảng mã của Windows, chữ có dấu bị hỏng khi đọc như UTF-8.",
        "Báo lỗi mã hóa, chỉ cách xử lý.", lambda f: _mutate(f, "orders.csv", lambda t: t, encoding="cp1258"),
        ["E_ENCODING"])
    err("E17", "Dòng trống và khoảng trắng thừa", "Dán dữ liệu từ nơi khác, thừa dòng trống, dấu cách.",
        "Chỉ cảnh báo, vẫn lập kế hoạch được và giao đủ đơn.",
        lambda f: _mutate(f, "orders.csv", lambda t: t.replace("\n", "\n\n", 3).replace(",K01", ", K01 ", 2)),
        [], warn=["W_BLANK_LINE"], expect_all=True)
    err("E18", "Một khách hàng ở Hà Nội (D002)", "Gõ nhầm tọa độ sang tỉnh khác.",
        "Cảnh báo ngoài TP.HCM; đơn đó chưa giao vì không kịp quay về trong ca, các đơn khác vẫn giao.",
        lambda f: (_edit_cell(f, "orders.csv", 2, "vi_do", "21.02851"), _edit_cell(f, "orders.csv", 2, "kinh_do", "105.85420")),
        [], warn=["W_COORD_OUTSIDE_HCM"])
    S[-1].expect_unserved = ["D002"]

    # ------------------------------------------------------------------ D. vận hành 5 ngày và sự cố
    deps = ["K01", "K02"]
    fl = {"K01": ["2t5", "2t5", "2t5", "1t25", "1t25"], "K02": ["2t5", "2t5", "2t5", "1t25", "1t25"]}
    demand = [38, 52, 45, 66, 58]
    names = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu"]

    def day(d, extra=0):
        def b(folder):
            g = Gen(500 + d)
            o = g.orders(demand[d], deps)
            if extra:
                g2 = Gen(900 + d)
                o += g2.orders(extra, deps, start=demand[d] + 1, window_kind="chieu", restrict_share=0.0)
            write_dataset(folder, depots_rows(deps), fleet(fl), o)
        return b

    for d in range(5):
        S.append(Spec(f"N{d + 1}", "Vận hành nhiều ngày", f"{names[d]}: {demand[d]} đơn",
                      "Một tuần làm việc của doanh nghiệp 2 kho, 10 xe; số đơn thay đổi theo ngày.",
                      "Kết quả hợp lệ mỗi ngày; giao từ 95% số đơn trở lên.", day(d), expect_min_served_rate=0.95, day=d + 1))
    S.append(Spec("N3H", "Vận hành nhiều ngày", "Thứ Tư, xe V01 hỏng",
                  "Sự cố: một xe 2,5 tấn của K01 không chạy được, lập lại kế hoạch với 9 xe.",
                  "Vẫn có kế hoạch hợp lệ; ghi nhận số đơn phải dời và chi phí tăng thêm.", day(2),
                  remove_vehicles=["V01"], day=3))
    S.append(Spec("N4M", "Vận hành nhiều ngày", "Thứ Năm, mưa lớn (tốc độ 15 km/h)",
                  "Sự cố: kẹt xe do mưa, tốc độ trung bình giảm từ 25 xuống 15 km/h.",
                  "Vẫn có kế hoạch hợp lệ; ghi nhận số đơn không kịp giờ và giờ về kho.", day(3), speed_kmh=15.0, day=4))
    S.append(Spec("N5G", "Vận hành nhiều ngày", "Thứ Sáu, thêm 10 đơn gấp buổi chiều",
                  "Khách đặt thêm 10 đơn giao 13:00-17:00, lập lại kế hoạch cả ngày.",
                  "Vẫn có kế hoạch hợp lệ; ghi nhận số xe và chi phí tăng thêm.", day(4, extra=10), day=5))
    return S


def generate(root: Path, only: Optional[List[str]] = None) -> List[Spec]:
    """Sinh (lại) mọi bộ kiểm thử vào `root` và ghi bảng mô tả mo_ta_kiem_thu.csv."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    out = []
    for s in specs():
        if only and s.id not in only:
            continue
        folder = root / s.id
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        s.build(folder)
        out.append(s)
    if not only:
        write_csv(root / "mo_ta_kiem_thu.csv",
                  ["ma", "nhom", "ten", "muc_dich", "ket_qua_mong_doi", "toc_do_kmh", "xe_nghi"],
                  [{"ma": s.id, "nhom": s.group, "ten": s.title, "muc_dich": s.purpose, "ket_qua_mong_doi": s.expect_text,
                    "toc_do_kmh": s.speed_kmh, "xe_nghi": ";".join(s.remove_vehicles)} for s in out])
    return out
