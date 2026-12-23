# Smart Logistics App

[![CI](https://github.com/mthaononame/-n-SMLog/actions/workflows/ci.yml/badge.svg)](https://github.com/mthaononame/-n-SMLog/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10–3.13-blue)
![Phiên bản](https://img.shields.io/badge/phi%C3%AAn%20b%E1%BA%A3n-1.1.0-green)

Ứng dụng Windows giúp điều phối viên lập kế hoạch giao hàng trong ngày từ nhiều kho: chọn xe cho từng đơn, sắp thứ
tự giao, tính giờ đến, kiểm tra mọi điều kiện, in chứng từ cho tài xế. Đồ án học phần Smart Logistics, nhóm 6 người.

![Trang kế hoạch giao hàng](docs/images/ke_hoach_tom_tat.png)

## Mục lục

1. [Tổng quan dự án](#1-tổng-quan-dự-án-project-overview)
2. [Bài toán](#2-bài-toán-problem-statement)
3. [Tính năng chính](#3-tính-năng-chính-main-features)
4. [Kiến trúc hệ thống](#4-kiến-trúc-hệ-thống-system-architecture)
5. [Cấu trúc thư mục](#5-cấu-trúc-thư-mục-folder-structure)
6. [Cài đặt, chạy, kiểm thử](#6-cài-đặt-chạy-kiểm-thử-installation-run-test)
7. [Ví dụ đầu vào và đầu ra](#7-ví-dụ-đầu-vào-và-đầu-ra-example-input--output)
8. [Kết quả](#8-kết-quả-results)
9. [Hạn chế](#9-hạn-chế-limitations)
10. [Hướng phát triển](#10-hướng-phát-triển-future-improvements)
11. [Tài liệu, đóng góp, giấy phép](#11-tài-liệu-đóng-góp-giấy-phép)

---

## 1. Tổng quan dự án (Project overview)

| | |
|---|---|
| **Người dùng** | Điều phối viên vận tải, nhân viên kho của doanh nghiệp giao hàng vừa và nhỏ |
| **Đầu vào** | Ba tệp CSV hoặc một tệp Excel: kho, đội xe, đơn hàng trong ngày |
| **Đầu ra** | Kế hoạch xe nào chở đơn nào, theo thứ tự nào, giờ đến từng điểm; bản đồ tuyến; lệnh vận chuyển và phiếu giao hàng để in; tệp Excel, CSV |
| **Công nghệ** | Python, PyQt5 (giao diện), Google OR-Tools (tối ưu), OSRM (quãng đường theo đường thực), Folium/Leaflet (bản đồ) |
| **Phạm vi** | Một ngày, một người dùng, chạy trên máy Windows; dữ liệu thử nghiệm ở TP.HCM |

Nhóm thực hiện:

| Mã | Vai trò | Phần chính |
|---|---|---|
| TV1 | Dữ liệu | Bộ dữ liệu gốc, kịch bản S01–S05, chương trình kiểm tra dữ liệu |
| TV2 | Thuật toán | First-Fit ban đầu, bộ giải tối ưu nhiều kho |
| TV3 | Giao diện | Ứng dụng PyQt5, đóng gói, thử nghiệm người dùng |
| TV4 | Bản đồ, đường đi | Ma trận khoảng cách và thời gian, OSRM |
| TV5 | Kiểm thử | Công cụ kiểm tra kết quả, trường hợp kiểm thử TC01–TC10 |
| TV6 | Trưởng nhóm | Tích hợp, quy tắc chung, tài liệu, nghiệm thu |

## 2. Bài toán (Problem statement)

Mỗi sáng điều phối viên phải phân hàng chục đơn cho vài xe thuộc nhiều kho. Mỗi đơn có khối lượng, thể tích, khung
giờ nhận hàng và chỉ được lấy hàng từ một số kho. Mỗi xe có tải trọng, thể tích và giờ hết ca. Làm bằng tay thường
dẫn tới ba vấn đề: dùng thừa xe, đi vòng, và giao trễ khung giờ của khách.

Về mặt mô hình, đây là bài toán **định tuyến nhiều kho có khung giờ (MDVRPTW)**. Mục tiêu là tìm phương án có tổng
chi phí nhỏ nhất:

```
Z = Σ F·y_k  +  Σ c·d_ij·x_ijk  +  P·Σ u_i
    chi phí xe   chi phí theo km    phạt đơn không giao (P rất lớn)
```

Kế hoạch phải thỏa các ràng buộc cứng:
- không vượt tải trọng và thể tích của xe;
- chỉ lấy hàng từ kho mà đơn cho phép;
- dỡ hàng xong trong khung giờ của khách;
- xe về kho trước giờ hết ca.

Đơn chỉ bị bỏ khi thật sự không còn cách giao, và luôn kèm lý do.

## 3. Tính năng chính (Main features)

- **Nhập và kiểm tra dữ liệu:** đọc CSV hoặc Excel; kiểm tra ba mức ERROR / WARNING / INFO, chỉ rõ tệp, dòng, cột
  cần sửa; tự chuyển tệp lưu sai định dạng (dấu `;`, bảng mã Windows) về chuẩn và giữ bản gốc.
- **Quãng đường theo đường thực:** ma trận km và phút lấy từ OSRM (dữ liệu OpenStreetMap), lưu lại để các lần sau
  chạy không cần mạng; không dùng đường chim bay.
- **Lập kế hoạch tối ưu:** OR-Tools với chi phí cố định và chi phí theo km của từng xe; giới hạn thời gian giải
  tự chọn theo số đơn (10 / 30 / 120 giây).
- **Tự kiểm tra kết quả:** kiểm tra lại từng điều kiện (giao lặp, bỏ sót, sai kho, quá tải, trễ giờ, về kho quá ca),
  độc lập với bộ giải; chạy được công cụ kiểm tra của TV5.
- **Giải thích đơn chưa giao:** lý do cụ thể, ví dụ "nặng hơn mọi xe", "không kịp khung giờ", "thiếu năng lực
  đội xe".
- **Xem kết quả:** chế độ Tóm tắt (chỉ số, thẻ từng xe) và Chi tiết (lịch trình từng điểm, chỉ đường); bản đồ
  tuyến theo màu xe, mở chỉ đường Google Maps cho tài xế.
- **Chứng từ giao hàng:** lệnh vận chuyển kiêm bảng kê theo xe, phiếu giao hàng theo đơn, in A4.
- **Xuất kết quả:** CSV theo định dạng của TV5, Excel nhiều sheet, bản đồ HTML.
- **Chế độ nâng cao:** đổi máy chủ OSRM, chiến lược tìm kiếm, giới hạn thời gian; ghi đè chi phí F, c cho mọi xe
  để thử độ nhạy.

## 4. Kiến trúc hệ thống (System architecture)

```
┌────────────────────────── Giao diện (smartlog/ui, PyQt5) ──────────────────────────┐
│ main_window: điều hướng, Dữ liệu / Kiểm tra / Quãng đường / Thuật toán             │
│ results_map: Kế hoạch (Tóm tắt, Chi tiết), Bản đồ                                  │
└──────────────┬──────────────────────────────────────────────────────▲──────────────┘
               │ gọi hàm, chạy nền (QThreadPool)                      │ Solution, KPI
┌──────────────▼──────────────── Lõi xử lý (smartlog) ─────────────────┴──────────────┐
│ models ─► validation ─► matrix ─► solver ─► evaluate ─► mapview / delivery_sheet /  │
│ (đọc)     (kiểm tra)    (OSRM)    (OR-Tools) (tự kiểm)   export                     │
└──────┬───────────────────────┬──────────────────────────────────────────────────────┘
       │                       │ HTTP
  Tệp CSV trong thư mục   Máy chủ OSRM (Table, Route) · ô bản đồ OSM/Esri · Google (tùy chọn)
```

Luồng dữ liệu: `load_dataset` → `validate_folder` (có ERROR thì dừng) → `road_matrix` (đã lưu hoặc lấy từ OSRM)
→ `solve_ortools` → `verify`, `kpis` → giao diện, `build_map`, `build_sheets_html`, `export_all`.

Chi tiết module, giao diện tệp và API, rủi ro kỹ thuật: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
Lý do của các lựa chọn chính (OR-Tools, OSRM, CSV, PyQt5): [docs/adr/](docs/adr/).

## 5. Cấu trúc thư mục (Folder structure)

```
SmartLogisticsApp/
├── main.py                    Điểm khởi động ứng dụng
├── run.bat                    Chạy ứng dụng (lần đầu tự cài môi trường)
├── run_tests.bat              Chạy kiểm thử tự động
├── build_exe.bat              Đóng gói thành SmartLogisticsApp.exe
├── requirements.txt           Thư viện cần cài; requirements-dev.txt cho người phát triển
├── pyproject.toml             Thông tin dự án, cấu hình ruff, pytest, coverage
├── smartlog/                  Mã nguồn
│   ├── models.py              Đọc CSV, cận dưới số xe K_min
│   ├── validation.py          Kiểm tra dữ liệu (gọi validate_data.py của TV1)
│   ├── matrix.py              Ma trận quãng đường OSRM
│   ├── solver.py              Mô hình OR-Tools
│   ├── baseline.py            First-Fit (đối chứng, dự phòng)
│   ├── solution.py            Lịch trình, lý do đơn chưa giao
│   ├── evaluate.py            Tự kiểm tra, chỉ số KPI
│   ├── mapview.py, directions.py, delivery_sheet.py, export.py
│   ├── solomon.py             Kiểm chứng trên bộ chuẩn quốc tế Solomon
│   ├── config.py, applog.py   Cấu hình, nhật ký
│   ├── ui/                    Giao diện PyQt5
│   └── vendor/                Mã gốc của TV1, TV4, TV5 (dùng nguyên bản)
├── data/
│   ├── du_lieu_goc/           Bộ gốc: 2 kho, 4 xe, 10 đơn
│   ├── scenarios/S01…S05/     Năm kịch bản
│   ├── kiem_thu/              45 bộ kiểm thử mở rộng (quy mô, biên, lỗi nhập, một tuần vận hành)
│   ├── benchmark/solomon/     12 bài Solomon và kết quả
│   └── mau_excel/             Mẫu Excel để nhập dữ liệu
├── tests/                     Kiểm thử tự động (pytest / unittest)
├── tools/                     Công cụ dòng lệnh: lấy đường thực, chạy lại TC, Solomon, kiểm thử mở rộng
├── docs/                      Kiến trúc, ADR, hướng dẫn, báo cáo debug, kiểm chứng, đánh giá tiêu chuẩn
└── assets/                    Biểu tượng, phông chữ, Leaflet
```

## 6. Cài đặt, chạy, kiểm thử (Installation, run, test)

### Yêu cầu

- Windows 10/11 64-bit, **Python 3.10–3.13 (64-bit)** (khi cài, đánh dấu *Add python.exe to PATH*).
- Internet ở lần chạy đầu (cài thư viện) và khi mở bộ dữ liệu mới (lấy quãng đường OSRM).

### Cài đặt và chạy

```bat
:: 1. Lấy mã nguồn
git clone https://github.com/mthaononame/-n-SMLog.git SmartLogisticsApp
cd SmartLogisticsApp

:: 2. Chạy. Lần đầu tự tạo môi trường và cài thư viện (3–5 phút)
run.bat
```

Đặt thư mục ở đường dẫn không dấu nếu được. Qt5 lỗi với đường dẫn có dấu tiếng Việt; `tools/setup_env.bat` đã tự
xử lý trường hợp này. Nếu ứng dụng không mở, chạy `run_debug.bat` để xem thông báo lỗi.

Chạy bằng VS Code: mở `SmartLogisticsApp.code-workspace`, bấm **F5**.
Đóng gói cho máy không cài Python: `build_exe.bat` → `dist\SmartLogisticsApp\SmartLogisticsApp.exe`.

### Sử dụng nhanh

1. Chọn bộ dữ liệu ở ô trên cùng, hoặc **Tệp → Mở thư mục dữ liệu / Nhập từ Excel**.
2. Bấm **Lập kế hoạch** (Ctrl+R).
3. Xem kế hoạch, **In phiếu giao hàng** (Ctrl+P), **Xuất kết quả** (Ctrl+E).

Hướng dẫn chi tiết: [docs/HUONG_DAN_NHANH.md](docs/HUONG_DAN_NHANH.md) (mở được trong app bằng F1).
Quy ước cột dữ liệu: [docs/DATA_GUIDE.md](docs/DATA_GUIDE.md).

### Kiểm thử

```bat
run_tests.bat                                   :: chạy toàn bộ kiểm thử
```

Người phát triển:

```bash
pip install -r requirements-dev.txt
ruff check smartlog tests tools main.py         # kiểm tra mã
python -m pytest --cov                          # 101 kiểm thử + độ phủ
python tools/chay_solomon.py --time 60          # kiểm chứng trên bộ Solomon (khoảng 12 phút)
run_kiem_thu_mo_rong.bat                        # 45 kịch bản mở rộng (khoảng 20 phút)
```

Kiểm thử chia năm nhóm: bình thường, dữ liệu sai, biên, sự cố, tích hợp (`tests/test_debug_cases.py`).
GitHub Actions chạy ruff và pytest trên Windows và Ubuntu mỗi lần push.

### Cấu hình

| Biến môi trường | Ý nghĩa | Mặc định |
|---|---|---|
| `SMARTLOG_OSRM_URL` | Máy chủ OSRM | `https://router.project-osrm.org` (máy chủ demo công cộng) |
| `SMARTLOG_LOG_LEVEL` | Mức nhật ký (`DEBUG`, `INFO`, `WARNING`, `ERROR`) | `INFO` |

Nhật ký ghi tại `logs/smartlog.log`. Google Maps (tùy chọn) cần API key có bật Maps JavaScript API và Routes API,
nhập ở **Xử lý → Cài đặt**.

## 7. Ví dụ đầu vào và đầu ra (Example input / output)

**Đầu vào** – `data/du_lieu_goc/` (trích):

```csv
# orders.csv
ma_don,ten_khach_hang,dia_chi,vi_do,kinh_do,khoi_luong_kg,the_tich_m3,thoi_gian_phuc_vu_phut,gio_bat_dau,gio_ket_thuc,kho_phuc_vu
D01,Metro An Phú,TP. Thủ Đức,10.8022968922523,106.7430916204482,545.3,2.11,28,10:00,16:00,K01;K02
D02,Chợ Bến Thành,Quận 1,10.7726538062566,106.6980422534495,309.4,0.62,19,07:00,10:00,K01;K02

# vehicles.csv
ma_xe,ma_kho_quan_ly,tai_trong_kg,the_tich_m3,gio_bat_dau_ca,gio_ket_thuc_ca,chi_phi_vnd_km,chi_phi_co_dinh_vnd
V01,K01,2500,15,06:00,19:00,12000,800000
```

**Đầu ra** – kế hoạch trên bộ gốc (10 đơn, 4 xe, 2 kho):

| Xe | Tuyến | Quãng đường | Hàng chở |
|---|---|---|---|
| V01 | K01 → D10 → D04 → D09 → D08 → D05 → K01 | 51,2 km | 1.964,7 kg |
| V02 | K01 → D02 → D03 → D01 → D06 → D07 → K01 | 30,9 km | 1.772,0 kg |

2 xe (bằng cận dưới K_min = 2), giao 10/10 đơn, 100% đúng giờ, 82,1 km, chi phí 2.585.788 VND.

`tuyen_or_tools.csv` (trích):

```csv
ma_xe,kho_xuat_phat,thu_tu_diem,ma_diem,loai_diem,ten_diem,gio_den,bat_dau_do,do_xong,cho_phut,han_giao,khoi_luong_kg,the_tich_m3,km_tu_diem_truoc
V01,K01,0,K01,Kho xuất phát,SPX Express - Bưu cục PN/Cầu Kiệu,,10:10,10:10,0,,0.0,0.0,0.0
V01,K01,1,D10,Điểm giao,Sân bay Tân Sơn Nhất,10:18,10:18,10:29,0,09:00-12:00,305.2,0.88,4.952
V01,K01,2,D04,Điểm giao,Aeon Tân Phú,10:41,10:41,11:00,0,07:00-12:00,411.6,1.72,7.084
```

Thư mục xuất gồm: `tuyen_*.csv`, `don_chua_phuc_vu_*.csv`, `kpi_so_sanh.csv`, `ket_qua_smart_logistics.xlsx`
(thông tin, KPI, tuyến, xe, đơn chưa giao, tự kiểm tra), `ban_do_tuyen.html`.

| Lịch trình chi tiết | Lệnh vận chuyển in cho tài xế |
|---|---|
| ![Chi tiết](docs/images/ke_hoach_chi_tiet.png) | ![Chứng từ](docs/images/chung_tu_giao_hang.png) |

## 8. Kết quả (Results)

**So với cách phân xe thủ công (First-Fit)** trên sáu bộ dữ liệu, quãng đường thực OSRM (báo cáo, Bảng 6.8):

| Bộ | Số xe FF → OR (K_min) | Km FF → OR | Chi phí FF → OR (VND) | Đúng hạn FF → OR |
|---|---|---|---|---|
| Gốc | 3 → **2** (2) | 117,2 → **82,1** | 3.806.388 → **2.585.788** | 90% → **100%** |
| S01 | 4 → 4 (4) | 176,8 → **130,0** | 5.321.072 → **4.760.312** | 80% → **100%** |
| S02 | 6 → 6 (6) | 274,6 → **181,1** | 8.095.236 → **6.972.696** | 89,3% → **100%** |
| S03 | 4 → 4 (4) | 176,8 → **167,5** | 5.321.072 → **5.209.844** | 44% → **100%** |
| S04 | 3 → 3 (3) | 181,5 → **153,7** | 4.578.060 → **4.244.376** | 82,6% → **100%** |
| S05 | 4 → 4 (7) | 183,7 → **134,7** | 5.404.604 → **4.816.544** | 77,8% → **100%** |

- Tổng quãng đường sáu bộ giảm từ 1.110,5 km xuống 849,1 km. Chi phí giảm 2,1–32,1%.
- Mọi đơn được giao đều đúng hạn. Ở 5/6 bộ, số xe bằng đúng cận dưới lý thuyết K_min, tức tối ưu về số xe.
- S04, S05: bộ giải giao được nhiều đơn hơn First-Fit và vẫn rẻ hơn.

**So với chuẩn quốc tế (bộ Solomon, 12 bài × 100 khách, 60 giây mỗi bài):**
- 12/12 bài khả thi.
- 7/12 bài dùng đúng số xe của kết quả tốt nhất đã công bố; ở 7 bài này quãng đường chênh trung bình 0,42%.
- 4 bài nhóm C trùng đúng kết quả tốt nhất.

Chi tiết: [docs/KIEM_CHUNG_SOLOMON.md](docs/KIEM_CHUNG_SOLOMON.md).

**Chất lượng phần mềm:**

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử tự động | 101 kiểm thử qua; độ phủ lõi 84% |
| Trường hợp kiểm thử TC01–TC10 | Đều đạt |
| Kiểm thử mở rộng | 45 kịch bản: quy mô 1–300 đơn, 13 tình huống biên, 18 lỗi nhập liệu, một tuần vận hành |
| Lỗi tìm và sửa trong debug | 5 lỗi, gồm 2 lỗi bảo mật ([docs/BAO_CAO_DEBUG.md](docs/BAO_CAO_DEBUG.md)) |

## 9. Hạn chế (Limitations)

| Hạn chế | Ảnh hưởng |
|---|---|
| Thời gian đi là thời gian chạy tự do của OSRM, chưa tính ùn tắc | Giờ đến có thể sớm hơn thực tế. S03 khi nhân thời gian 1,5 lần phải bỏ 1 đơn |
| Hồ sơ OSRM là ô tô, chưa xét đường cấm tải, giờ cấm tải | Tuyến có thể không đi được với xe tải thật |
| OR-Tools là phương pháp gần đúng, có giới hạn thời gian | Không chứng minh được tối ưu (trừ số xe khi bằng K_min); chạy lại có thể lệch tới 1,5% chi phí. Trên bộ Solomon, khung giờ hẹp có thể dùng thêm 1–3 xe |
| Chi phí 800.000 VND/xe/ca và 12.000 VND/km là giả định | Cần thay bằng số liệu của doanh nghiệp (sửa trong `vehicles.csv` hoặc chế độ nâng cao) |
| Dữ liệu mô phỏng, tọa độ D11–D28 xấp xỉ | Chưa kiểm chứng trên dữ liệu vận hành thật |
| Chưa thử với người dùng thật | Chưa có số đo về mức dễ dùng |
| Một người dùng, lưu CSV, không đăng nhập | Chưa dùng chung nhiều người; Google API key lưu dạng chữ trong cài đặt Windows |
| Máy chủ OSRM công cộng là bản demo | Có thể chậm hoặc từ chối khi gọi nhiều; doanh nghiệp nên tự dựng máy chủ |
| Chưa thử quy mô hàng nghìn đơn | Thời gian giải tăng nhanh theo số đơn |

## 10. Hướng phát triển (Future improvements)

**Ngắn hạn**
- Thử nghiệm với 2–3 điều phối viên theo kịch bản trong `docs/THU_NGHIEM_NGUOI_DUNG.md`.
- Xác minh tọa độ D11–D28 bằng `tools/xac_minh_toa_do.py`.
- Chọn giấy phép mã nguồn, bật bảo vệ nhánh `main`, thêm quét bảo mật thư viện (pip-audit, Dependabot).

**Mô hình**
- Thời gian đi theo khung giờ hoặc hệ số ùn tắc đo được.
- Hồ sơ xe tải, giờ cấm tải.
- Nhiều chuyến mỗi xe; thời gian dỡ theo khối lượng; khung giờ mềm (cho trễ có phạt) cho giao hàng B2C.
- Bước chuyên giảm số xe khi khung giờ hẹp (điểm yếu thấy trên bộ Solomon).

**Vận hành**
- Lập lại kế hoạch giữa ngày từ vị trí hiện tại của xe (đơn gấp, xe hỏng).
- Lưu lịch sử kế hoạch theo ngày; nhập đơn trực tiếp từ hệ thống bán hàng hoặc ERP.
- Tách lõi thành dịch vụ (API) để nhiều người dùng chung; chia bài toán theo khu vực cho quy mô lớn; tự dựng máy
  chủ OSRM.

## 11. Tài liệu, đóng góp, giấy phép

| Tài liệu | Nội dung |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/adr/](docs/adr/) | Kiến trúc, quyết định thiết kế |
| [docs/DATA_GUIDE.md](docs/DATA_GUIDE.md) | Cột dữ liệu và đơn vị |
| [docs/HUONG_DAN_NHANH.md](docs/HUONG_DAN_NHANH.md) | Hướng dẫn sử dụng |
| [docs/KIEM_CHUNG_SOLOMON.md](docs/KIEM_CHUNG_SOLOMON.md) | Kiểm chứng trên bộ chuẩn quốc tế |
| [docs/BAO_CAO_DEBUG.md](docs/BAO_CAO_DEBUG.md) | Báo cáo debug |
| [docs/DANH_GIA_TIEU_CHUAN.md](docs/DANH_GIA_TIEU_CHUAN.md) | Tự đánh giá theo ISO/IEC 25010 |
| [CHANGELOG.md](CHANGELOG.md) | Thay đổi theo phiên bản |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Quy trình nhánh, commit, pull request |

**Giấy phép.** Đây là đồ án học phần. Nhóm chưa chọn giấy phép mã nguồn, nên mặc định mọi quyền thuộc nhóm tác giả.
Thư viện và dữ liệu bên thứ ba giữ giấy phép riêng:

| Thành phần | Giấy phép |
|---|---|
| Google OR-Tools | Apache 2.0 |
| PyQt5 | GPL v3 (phát hành tệp .exe ra ngoài phải tuân theo GPL, hoặc mua giấy phép thương mại của Riverbank) |
| Leaflet | BSD-2-Clause |
| Folium, pandas, requests | MIT, BSD-3-Clause, Apache 2.0 |
| Dữ liệu bản đồ, quãng đường | © OpenStreetMap contributors, ODbL |
| Phông Be Vietnam Pro | SIL Open Font License |
| Bộ dữ liệu Solomon | Solomon (1987); kết quả tốt nhất theo SINTEF |
