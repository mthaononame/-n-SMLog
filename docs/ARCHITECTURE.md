# Kiến trúc Smart Logistics App

Tài liệu cho người phát triển: hệ thống gồm những phần nào, dữ liệu đi qua chúng ra sao, và các quyết định thiết
kế chính (chi tiết lý do ở thư mục [adr/](adr/)).

## 1. Tổng quan

Ứng dụng desktop một người dùng, chạy trên Windows. Đầu vào là ba tệp CSV (đơn hàng, đội xe, kho); đầu ra là kế
hoạch xe nào chở đơn nào theo thứ tự nào, kèm bản đồ, chứng từ giao hàng và tệp Excel.

```
┌────────────────────────── Giao diện (smartlog/ui, PyQt5) ──────────────────────────┐
│ main_window: điều hướng, trang Dữ liệu / Kiểm tra / Quãng đường / Thuật toán       │
│ results_map: trang Kế hoạch (Tóm tắt, Chi tiết) và Bản đồ; components, theme       │
└──────────────┬──────────────────────────────────────────────────────▲──────────────┘
               │ gọi hàm, chạy nền bằng QThreadPool                   │ Solution, KPI
┌──────────────▼──────────────── Lõi xử lý (smartlog) ─────────────────┴──────────────┐
│ models ─► validation ─► matrix ─► solver ─► evaluate ─► mapview / delivery_sheet /  │
│ (đọc)     (kiểm tra)    (OSRM)    (ILS)      (tự kiểm)   export                     │
└──────┬───────────────────────┬──────────────────────────────────────────────────────┘
       │                       │ HTTP
  Tệp CSV trong thư mục   Máy chủ OSRM (Table, Route) · ô bản đồ OSM/Esri · Google (tùy chọn)
```

## 2. Module

| Module | Nhiệm vụ | Hàm chính |
|---|---|---|
| `models.py` | Đọc CSV thành `Dataset`; cận dưới số xe K_min | `load_dataset`, `lower_bound_vehicles` |
| `validation.py` (+ `vendor/validate_data.py`) | Kiểm tra dữ liệu, mức ERROR / WARNING / INFO | `validate_folder` |
| `datasets.py` | Bộ dữ liệu có sẵn, nhập Excel, tạo từ mẫu | `builtin_datasets`, `import_excel` |
| `matrix.py` (+ `vendor/build_travel_matrix.py`, `travel_lookup.py`) | Ma trận km/phút theo đường thực, lưu và nạp lại | `road_matrix`, `build_osrm`, `load_csv` |
| `ils.py` | Bộ giải chính: mô hình MDVRPTW giải bằng ILS của PyVRP; tự chuyển sang OR-Tools khi thiếu PyVRP | `solve_plan`, `solve_ils` |
| `solver.py` | Cùng mô hình trên OR-Tools: dự phòng và đối chứng | `solve_ortools`, `recommended_time_limit` |
| `baseline.py` | First-Fit: đối chứng trong thực nghiệm, chỉ dùng thay khi thiếu cả PyVRP và OR-Tools | `solve_first_fit` |
| `solution.py` | Tuyến, điểm dừng, giờ đến, lý do đơn chưa giao | `schedule_route`, `diagnose` |
| `evaluate.py` (+ `vendor/kiem_tra_ket_qua.py`) | Kiểm tra độc lập từng điều kiện; chỉ số | `verify`, `kpis` |
| `mapview.py`, `directions.py` | Bản đồ HTML xuất ra (Folium), hình tuyến OSRM, chỉ đường; bản đồ trong app ở `ui/osm_map.py` | `build_map`, `fetch_all` |
| `delivery_sheet.py` | Lệnh vận chuyển, phiếu giao hàng (HTML để in) | `build_sheets_html` |
| `export.py` | Xuất CSV, Excel | `export_all` |
| `solomon.py` | Kiểm chứng bộ giải trên bộ chuẩn quốc tế Solomon | `read_instance`, `solve_instance`, `run` |
| `benchmark.py`, `stress.py`, `testgen.py` | Thực nghiệm sáu bộ dữ liệu, kiểm thử mở rộng 45 kịch bản | `run_benchmark` |
| `config.py`, `applog.py` | Cấu hình qua biến môi trường; nhật ký `logs/smartlog.log` | `setup_logging` |

## 3. Luồng dữ liệu

1. `load_dataset(folder)` đọc `orders.csv`, `vehicles.csv`, `depots.csv`.
2. `validate_folder(folder)`: có ERROR thì dừng, không cho giải.
3. `road_matrix(ds)`: dùng `travel_matrix.csv` đã lưu nếu đủ địa điểm và tọa độ còn khớp với `locations.csv` cạnh nó; chưa có
   hoặc không khớp thì gọi OSRM Table (chia khối ≤ 100 tọa độ) rồi lưu.
4. Người dùng chọn tình trạng đường; hệ số 1,5 hoặc 2 thì dùng `mx.scaled(k)` (nhân thời gian, giữ quãng đường).
   `solve_plan(ds, mx, time_limit_s)` chạy ở luồng nền, trả `Solution`.
5. `verify(ds, sol)` kiểm tra lại tải, thể tích, kho, khung giờ, giờ về kho; `kpis(ds, sol)` tính chỉ số.
6. Giao diện hiển thị; `build_map`, `build_sheets_html`, `export_all` tạo đầu ra.

## 4. Giao diện tệp và API ngoài

- **CSV:** cột và đơn vị mô tả ở [DATA_GUIDE.md](DATA_GUIDE.md) và `data/giai_thich_cot.csv`.
- **OSRM:** `GET /table/v1/driving/{lon,lat;...}?annotations=distance,duration` và `GET /route/v1/driving/...`.
  Địa chỉ máy chủ đổi được trong app (Cài đặt bản đồ) hoặc bằng biến môi trường `SMARTLOG_OSRM_URL`.
- **Ô bản đồ:** OpenStreetMap (trong app, `ui/osm_map.py`), dự phòng OSM Đức và Esri (đều không cần key); **Google Maps** chỉ khi người dùng nhập API key.

## 5. Mô hình tối ưu (tóm tắt)

Z = Σ F·y_k + Σ c·d_ij·x_ijk + P·Σ u_i. Ràng buộc cứng: tải trọng, thể tích, kho được phép, khung giờ, ca xe.
Bộ giải chính là ILS (tìm kiếm cục bộ lặp): xáo trộn nhẹ kế hoạch, sửa lại bằng tìm kiếm cục bộ, nhận hoặc bỏ theo luật late
acceptance, lặp tới hết giờ (10 s dưới 25 đơn, 30 s từ 25 đơn, 120 s từ 100 đơn). Mức phạt P bằng ba lần chi phí cử một xe đi
riêng tới điểm xa nhất rồi về. OR-Tools dự phòng: lời giải đầu PARALLEL_CHEAPEST_INSERTION, cải thiện bằng Guided Local Search.
Lý do chọn: [SO_SANH_THUAT_TOAN.md](SO_SANH_THUAT_TOAN.md); kiểm chứng trên bộ Solomon: [KIEM_CHUNG_SOLOMON.md](KIEM_CHUNG_SOLOMON.md).

## 6. Rủi ro kỹ thuật

| Rủi ro | Cách giảm |
|---|---|
| Máy chủ OSRM công cộng chậm, lỗi, giới hạn | Lưu ma trận sau lần đầu; báo rõ khi mất mạng; đổi máy chủ bằng `SMARTLOG_OSRM_URL` |
| OSRM tính thời gian lúc đường thoáng | Người dùng chọn mức ×1, ×1,5 hoặc ×2; hướng phát triển: hệ số riêng từng tuyến, thời gian theo khung giờ |
| Heuristic không chứng minh tối ưu | So với cận dưới K_min và với kết quả tốt nhất đã công bố trên bộ Solomon |
| Bài lớn | Đã thử tới 2.000 đơn; từ 1.000 đơn nên giải lâu hơn 2 phút, về sau chia theo khu vực |
| Lỗi môi trường Windows (đường dẫn có dấu) | `tools/setup_env.bat` cài ở đường dẫn không dấu |
