# Báo cáo debug – phiên bản 1.1.0

## Môi trường

| | Máy người dùng | Máy tái hiện lỗi |
|---|---|---|
| Hệ điều hành | Windows x64 | Linux (máy ảo) |
| Python | môi trường ứng dụng (`tools/setup_env.bat`) | 3.13.18 |
| Thư viện | theo `requirements.txt` | ortools 9.15.6755, pandas 3.0.5, numpy 2.5.3, folium 1.0.0, openpyxl 3.1, PyQt5 5.15 |
| Dữ liệu | `data/du_lieu_goc`, `data/scenarios/S01–S05` | như bên trái, chép ra thư mục tạm rồi sửa từng ô |

Cả năm lỗi nằm trong phần lõi Python, không phụ thuộc hệ điều hành.

## Cách dò lỗi

Mỗi ca chép bộ dữ liệu gốc ra thư mục tạm, sửa đúng một ô hoặc một tệp, rồi chạy cả chuỗi:
đọc → kiểm tra dữ liệu → ma trận → giải → tự kiểm tra kết quả → xuất CSV/Excel → chứng từ → bản đồ.
Đã chạy 31 ca dữ liệu, 13 ca sự cố, 6 bộ dữ liệu tích hợp và 2 ca chèn mã. Các ca này nay là kiểm thử tự động trong
`tests/test_debug_cases.py`. Mỗi kiểm thử BUG-xx đã được chạy trên mã CŨ và đều báo lỗi, trên mã MỚI thì qua.

## Danh sách lỗi

### BUG-01 – Bộ đọc CSV nhận "nan", "inf" như số hợp lệ

- **Mức:** Trung bình
- **Expected:** ô số không hữu hạn bị từ chối, thông báo nêu tệp, dòng, cột (như mọi lỗi định dạng khác).
- **Actual:** `float("nan")`, `float("inf")` hợp lệ trong Python nên bộ đọc nhận. Ở cột thời gian phục vụ, lỗi văng ra
  dưới dạng lỗi kỹ thuật, không chỉ ra dòng nào. Ở cột khối lượng, dữ liệu lọt tới bộ giải và làm bộ giải dừng (khi
  gọi từ công cụ dòng lệnh; trong giao diện, bước kiểm tra dữ liệu chặn trước).
- **Error message:**
  ```
  OverflowError: cannot convert float infinity to integer          (orders.csv, thoi_gian_phuc_vu_phut = inf)
  ValueError: cannot convert float NaN to integer                  (solver.py dòng 99, khoi_luong_kg = nan)
  ```
- **Relevant code:** `smartlog/models.py`
  ```python
  def _num(row, col, fname, line):
      try:
          return float(row[col].replace(",", "."))        # nhận cả 'nan', 'inf'
  ...
  service = int(round(float(r["thoi_gian_phuc_vu_phut"])))  # chỉ bắt ValueError, không bắt OverflowError
  ```
- **Sửa:** `_num` kiểm tra `math.isfinite`; thời gian phục vụ đọc qua `_num`.
  Thông báo mới: `orders.csv dòng 2, cột thoi_gian_phuc_vu_phut: 'inf' không phải số hữu hạn`.
- **Test:** `TestInvalid.test_bug01_nan_inf_rejected_at_load`

### BUG-02 – Giờ "24:30" được chấp nhận

- **Mức:** Thấp
- **Expected:** giờ hợp lệ trong khoảng 00:00 đến 24:00.
- **Actual:** `parse_hhmm("24:30")` trả 1470 phút (quá một ngày). Bước kiểm tra dữ liệu của TV1 lại báo lỗi, nên hai
  bước không thống nhất với nhau.
- **Error message:** không có. Bộ đọc nhận im lặng, chỉ bước kiểm tra báo `E_TIME_FORMAT`.
- **Relevant code:** `smartlog/models.py`
  ```python
  if not (0 <= h <= 24 and 0 <= m < 60):                  # cho phép 24:01..24:59
  ```
- **Sửa:** chỉ chấp nhận giờ 24 khi phút = 0.
- **Test:** `TestInvalid.test_bug02_time_after_2400_rejected`

### BUG-03 – Bộ giải dừng với "CP Solver fail" khi ca xe bị ngược

- **Mức:** Trung bình
- **Expected:** xe có giờ bắt đầu ca sau giờ kết thúc ca bị bỏ qua, có ghi chú. Dữ liệu không hợp lệ thì trả trạng
  thái "dữ liệu không hợp lệ" thay vì dừng chương trình.
- **Actual:** OR-Tools ném ngoại lệ khi đặt miền thời gian rỗng cho xe. Với `Dataset` dựng trong mã (bộ Solomon, bộ
  sinh dữ liệu kiểm thử) có giá trị NaN, bộ giải cũng dừng.
- **Error message:**
  ```
  File ".../ortools/constraint_solver/pywrapcp.py", line 2638, in SetRange
  Exception: CP Solver fail
  ```
- **Relevant code:** `smartlog/solver.py`
  ```python
  for k, v in enumerate(vehicles):
      tdim.CumulVar(routing.Start(k)).SetRange(v.shift_start, v.shift_end)   # start > end -> lỗi
  ```
- **Sửa:** lọc xe có ca ngược trước khi dựng mô hình (ghi chú "Bỏ qua xe có giờ bắt đầu ca sau giờ kết thúc ca").
  Nếu có số không hữu hạn thì trả `INVALID_INPUT`, kèm danh sách mã đơn hoặc mã xe bị lỗi.
- **Test:** `TestInvalid.test_bug03_reversed_shift_does_not_crash_solver`,
  `TestInvalid.test_bug03_non_finite_in_memory_returns_invalid_input`

### BUG-04 – Bản đồ chạy mã HTML/JavaScript có trong tên khách hàng

- **Mức:** Cao (bảo mật)
- **Expected:** tên khách, mã đơn, mã xe hiển thị đúng nguyên văn như chữ.
- **Actual:** chú thích khi rê chuột (tooltip) và tiêu đề tuyến trên bản đồ Google ghép thẳng chuỗi vào HTML. Tên khách
  `<img src=x onerror=alert(1)>` sẽ chạy JavaScript trong khung bản đồ của app và trong tệp `ban_do_tuyen.html` đã xuất.
  Phần popup đã được escape từ trước, phần tooltip thì chưa.
- **Error message:** không có. Mã lạ chạy âm thầm.
- **Relevant code:** `smartlog/mapview.py`
  ```python
  folium.Marker(..., tooltip=f"{o.id} {o.name}", ...)
  data["orders"].append({..., "title": f"{o.id} {o.name}", ...})        # bản đồ Google: iw.setContent('<b>'+r.title+'</b>')
  fg = folium.FeatureGroup(name=f"{r.vehicle} ({r.depot}) - ...")
  ```
- **Sửa:** `html.escape` cho tooltip, tiêu đề, tên lớp và mã xe trong popup.
- **Test:** `TestOutputSafety.test_bug04_map_escapes_customer_names` (cả bản đồ OSM và Google)

### BUG-05 – Tệp Excel/CSV xuất ra có thể chứa công thức độc (CSV injection)

- **Mức:** Cao (bảo mật)
- **Expected:** ô chữ luôn là chữ.
- **Actual:** tên khách `=HYPERLINK("http://...","Bấm vào")` được openpyxl ghi thành **công thức** trong
  `ket_qua_smart_logistics.xlsx` (kiểu ô `f`). Excel cũng hiểu như vậy khi mở `tuyen_or_tools.csv`. Đây là lỗi
  "CSV/Formula Injection" trong danh mục của OWASP.
- **Error message:** không có.
- **Relevant code:** `smartlog/export.py`
  ```python
  routes_df(ds, s).to_csv(p, ...)
  routes_df(ds, s).to_excel(xw, ...)       # chuỗi bắt đầu bằng '=' thành công thức
  ```
- **Sửa:** hàm `_safe` thêm dấu nháy đơn trước ô chữ bắt đầu bằng `= + - @`, tab hoặc xuống dòng, áp dụng cho mọi
  bảng xuất ra. Ô số không bị ảnh hưởng. Công cụ kiểm tra của TV5 vẫn đọc đúng.
- **Test:** `TestOutputSafety.test_bug05_export_neutralises_formulas`

## Kết quả theo nhóm kiểm thử

| Nhóm | Ca đã thử | Kết quả |
|---|---|---|
| Normal | Bộ gốc; đọc giờ chuẩn | 10/10 đơn, 2 xe, 82,15 km, không vi phạm |
| Invalid | Chữ ở ô số, số âm, nan/inf, giờ sai, 24:30, giờ bắt đầu > kết thúc, kho không tồn tại, trùng mã đơn/xe, tọa độ ngoài dải, mã trống, thiếu cột, tải 0, ca ngược | Tìm ra BUG-01, 02, 03. Các ca còn lại đều bị bước kiểm tra chặn với đúng mã lỗi |
| Edge | 1 đơn; đơn bằng đúng tải xe; đơn nặng hơn mọi xe; khung giờ bằng thời gian dỡ; ca 00:00–24:00; 1 xe; kho không có xe; hai đơn trùng tọa độ hoặc trùng kho; khoảng trắng; dấu phẩy thập phân | Không lỗi. Đơn không chở được nằm trong "chưa giao" kèm lý do |
| Failure | OSRM mất mạng, trả mã lỗi, HTTP 429; ma trận hỏng; ma trận thiếu đơn mới; tệp rỗng, thiếu tệp; bảng mã Windows; dấu chấm phẩy; không lưu được ma trận; không có OR-Tools; giới hạn thời gian 0 | Không lỗi. Thông báo nêu nguyên nhân và cách xử lý |
| Integration | Bộ gốc và S01–S05: đọc → kiểm tra → giải → tự kiểm tra → xuất → công cụ TV5 → chứng từ → bản đồ | 6/6 qua, không vi phạm điều kiện nào |
| An toàn đầu ra | Mã HTML trong tên khách; công thức trong tên khách | Tìm ra BUG-04, 05 |

Toàn bộ: 52 kiểm thử tự động qua, độ phủ phần lõi 84%. Số liệu trong báo cáo không đổi: các chỗ sửa chỉ chặn dữ liệu
sai hoặc thay đổi cách hiển thị, kiểm thử bộ gốc vẫn khóa ở 82,15 km.

## Đã kiểm tra nhưng không phải lỗi

- Bước kiểm tra dữ liệu chặt hơn bộ đọc (từ chối `7:5`, `545,3`, `K01,K02`, `24:00`). Giao diện luôn kiểm tra
  trước khi giải, nên dữ liệu những dạng này không tới được bộ giải. Đây là chủ đích thiết kế.
- First-Fit có đơn giao trễ: đúng thiết kế. Phương án đối chứng này không xét khung giờ, và báo cáo dùng đúng điểm
  yếu đó để so sánh.
