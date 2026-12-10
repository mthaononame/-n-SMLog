# Smart Logistics App

Ứng dụng Windows hỗ trợ lập kế hoạch giao hàng trong ngày từ nhiều kho:

- phân đơn cho xe và chọn kho phục vụ hợp lệ;
- sắp thứ tự giao, tính giờ đến, giờ dỡ và giờ về kho;
- xét tải trọng, thể tích, khung giờ giao, giờ hết ca, chi phí cố định và chi phí theo km;
- ghi rõ đơn nào chưa phục vụ được và vì sao.

Đây là sản phẩm của đồ án học phần Smart Logistics, xây dựng theo đúng các phần trong báo cáo: mô hình MDVRPTW, quy tắc nghiệp vụ BR01–BR11, bộ KPI và các kịch bản S01–S05.

## 1. Cài đặt và chạy (Windows)

1. Cài **Python 3.10 – 3.13 (64-bit)** từ https://www.python.org. Khi cài, đánh dấu ô *Add python.exe to PATH*.
2. Giải nén thư mục `SmartLogisticsApp` vào một vị trí bất kỳ.
3. Nháy đúp **`run.bat`**.
   - Lần đầu, script tạo môi trường `.venv` và cài thư viện. Bước này cần Internet và mất khoảng 3–5 phút.
   - Các lần sau, ứng dụng mở ngay.

**Chạy bằng VS Code:** nháy đúp tệp `SmartLogisticsApp.code-workspace` (hoặc *File → Open Workspace from File...*), cài tiện ích Python khi VS Code gợi ý, rồi bấm **F5** (cấu hình *Chạy Smart Logistics App*). Lần đầu, tác vụ *Chuẩn bị môi trường (.venv)* tự tạo `.venv` và cài thư viện.

Các file .bat khác:

| Tệp | Dùng để |
|---|---|
| `run_debug.bat` | Chạy kèm cửa sổ dòng lệnh để xem thông báo lỗi (khi `run.bat` không mở được app) |
| `run_tests.bat` | Chạy 19 bài kiểm thử tự động của phần lõi |
| `run_kiem_thu_mo_rong.bat` | Sinh lại và chạy bộ kiểm thử mở rộng 45 kịch bản (khoảng 20 phút), kết quả ở `data/kiem_thu/ket_qua_kiem_thu_mo_rong.csv`. Chạy riêng vài kịch bản: `run_kiem_thu_mo_rong.bat E15 B08` |
| `build_exe.bat` | Đóng gói thành `dist\SmartLogisticsApp\SmartLogisticsApp.exe` để chạy trên máy không cài Python (gửi cả thư mục `dist\SmartLogisticsApp`) |

## 2. Quy trình sử dụng

**Chế độ cơ bản** (mặc định, dành cho nhân viên kho mới) chỉ có 4 trang: **Bắt đầu**, **Kế hoạch giao hàng**, **Bản đồ**, **Dữ liệu**. Trang Bắt đầu dẫn 3 bước: chọn đơn hàng, bấm **Lập kế hoạch** (Ctrl+R), rồi xem kế hoạch, **in phiếu giao hàng** cho tài xế (Ctrl+P, mỗi xe một trang A4) và xuất Excel. Xem thêm `docs/HUONG_DAN_NHANH.md` (cũng mở được bằng F1).

Nút Lập kế hoạch chạy đúng quy trình của bản đầy đủ: kiểm tra dữ liệu, dùng ma trận quãng đường đã có, chạy First-Fit và OR-Tools. Trang kế hoạch hiển thị phương án giao được nhiều đơn nhất, ít trễ nhất, rồi rẻ nhất. Đơn chưa giao được có lý do và gợi ý cách xử lý.

**Chế độ nâng cao** (công tắc ở góc dưới thanh bên) hiện thêm: Kiểm tra dữ liệu, Quãng đường, Thuật toán, So sánh phương án. Bảng dưới đây mô tả đủ 8 trang.

Thanh tiêu đề luôn hiện tiến trình 4 bước Dữ liệu, Kiểm tra, Quãng đường, Kế hoạch; bấm vào một bước để mở trang tương ứng. Phím tắt: Ctrl+R lập kế hoạch, Ctrl+P in phiếu giao hàng, Ctrl+E xuất kết quả, Ctrl+O mở thư mục dữ liệu, F5 tải lại, F1 hướng dẫn.

| Trang | Việc làm |
|---|---|
| Bắt đầu | Ba bước: chọn đơn hàng, lập kế hoạch, giao việc cho tài xế. Mỗi lúc chỉ có một nút chính cho bước tiếp theo |
| Kế hoạch giao hàng | Tóm tắt (số xe, đơn được giao, đúng giờ, quãng đường, chi phí) và thẻ từng xe; bấm thẻ để xem lịch trình từng điểm (đến, chờ, dỡ xong; dòng đỏ là giao trễ); đơn chưa giao được kèm lý do và gợi ý xử lý; in phiếu giao hàng |
| Bản đồ | Kho, điểm giao (số là thứ tự ghé), tuyến theo màu từng xe; nút Google Maps mở chỉ đường cho tài xế |
| Dữ liệu | Xem kho, xe, đơn hàng; nhập từ Excel. Sửa dữ liệu bằng Excel rồi bấm **Tải lại** (F5) |
| Kiểm tra dữ liệu (nâng cao) | Chạy `validate_data.py` của TV1: ERROR (phải sửa), WARNING (có thể không giao hết), INFO. Có ERROR thì không lập kế hoạch |
| Quãng đường (nâng cao) | Quãng đường, thời gian **theo đường thực OSRM**. Sáu bộ dữ liệu có sẵn đã kèm ma trận đường thực nên chạy không cần mạng; bộ dữ liệu mới được lấy từ OSRM ở lần mở đầu (cần Internet) rồi lưu vào thư mục dữ liệu. Có thể nạp `travel_matrix.csv` đường thực; tệp ước lượng đường chim bay không được dùng |
| Thuật toán (nâng cao) | Chọn First-Fit (phương án cơ sở) và/hoặc OR-Tools; giới hạn thời gian giải, chiến lược tìm kiếm; thử độ nhạy chi phí F, c mà không sửa dữ liệu gốc |
| So sánh phương án (nâng cao) | Bảng KPI và biểu đồ của kế hoạch đang mở; **Thực nghiệm mọi bộ dữ liệu**: chạy First-Fit và OR-Tools trên dữ liệu gốc và S01–S05 với *Quãng đường đã lưu* hoặc *Lấy lại từ OSRM* (cần Internet, ghi đè ma trận đã lưu của từng bộ), báo hệ số đường vòng và tốc độ trung bình của ma trận, lưu bảng CSV |

Nút **Xuất kết quả** (Ctrl+E) ghi ra một thư mục:

- `tuyen_*.csv` theo đúng định dạng mà công cụ kiểm tra của TV5 đọc;
- `don_chua_phuc_vu_*.csv`;
- `kpi_so_sanh.csv`;
- `ket_qua_smart_logistics.xlsx`, gồm các sheet thông tin, KPI, tuyến, xe, đơn chưa phục vụ, tự kiểm tra và kiểm tra dữ liệu;
- `ban_do_tuyen.html`, mở bằng trình duyệt nào cũng được.

## 3. Dữ liệu

Bộ dữ liệu có sẵn (chọn ở ô *Bộ dữ liệu* trên thanh công cụ):

- `data/du_lieu_goc`: 2 kho, 4 xe, 10 đơn, kèm ma trận đường thực OSRM (`travel_matrix.csv`); ma trận ước lượng cũ của TV4 để ở `ma_tran_uoc_luong_cu/` chỉ để đối chiếu;
- `data/scenarios/S01` … `S05`: năm kịch bản của TV1 (bình thường, nhu cầu cao, hạn giao gấp, giới hạn kho, thiếu năng lực), mỗi bộ kèm ma trận đường thực OSRM.
- `data/kiem_thu/`: 45 bộ kiểm thử mở rộng sinh tự động bằng `smartlog/testgen.py` (mô tả ở `mo_ta_kiem_thu.csv`), mở bằng *Mở thư mục dữ liệu...*:
  - `Q01`–`Q06`: 1, 5, 50, 100, 200, 300 đơn;
  - `B01`–`B13`: tình huống biên (đúng bằng tải trọng, khung giờ 15 phút, ca 3 giờ, đội xe nhiều loại, kho không có xe, ngoại thành, quá tải buổi sáng...);
  - `E01`–`E18`: dữ liệu lỗi thường gặp khi nhập bằng Excel (cố ý để lỗi);
  - `N1`–`N5`, `N3H`, `N4M`, `N5G`: một tuần vận hành và ba ngày có sự cố.
  Đây là dữ liệu mô phỏng (tọa độ giả lập quanh các quận), không phải đơn hàng thật.

Dùng dữ liệu của bạn theo một trong ba cách:

- **Tệp → Mở thư mục dữ liệu...**: chọn thư mục có `depots.csv`, `vehicles.csv`, `orders.csv`.
- **Tệp → Nhập từ Excel...**: tệp Excel có 3 sheet `depots`, `vehicles`, `orders`, như `data/mau_excel/Data_SmartLogistics.xlsx` của TV1. App chuyển sang CSV.
- **Tệp → Tạo bộ dữ liệu mới từ mẫu...**: sao chép bộ dữ liệu gốc ra thư mục mới để sửa.

Quy ước cột xem `docs/DATA_GUIDE.md`. Tóm tắt:

- CSV UTF-8, dấu thập phân là dấu chấm, giờ dạng HH:MM. Nếu tệp được lưu bằng Excel trên máy cài tiếng Việt (dấu `;`, dấu phẩy thập phân) hoặc theo bảng mã Windows, app báo rõ và có nút **Chuyển về định dạng chuẩn** (bản gốc được giữ trong thư mục `_ban_goc_...`);
- `gio_bat_dau` là giờ sớm nhất được bắt đầu dỡ; `gio_ket_thuc` là hạn chót phải **dỡ xong**;
- `kho_phuc_vu` liệt kê các kho được phép, ngăn bằng dấu `;`.

## 4. Phương pháp (tóm tắt)

**First-Fit (phương án cơ sở, đúng thuật toán ban đầu của TV2)**

- Với mỗi đơn, chỉ xét các kho được phép và xếp chúng theo khoảng cách Haversine. Chọn xe đầu tiên còn đủ cả tải trọng lẫn thể tích.
- Sau đó sắp tuyến bằng láng giềng gần nhất.
- Không xét khung giờ, nên có thể giao trễ. Đó là mốc để so sánh.
- Trên 10 đơn gốc, kết quả trùng với kết quả 3 xe trong báo cáo (V01: 7 đơn 2.323,4 kg; V02: D09; V03: 2 đơn).

**OR-Tools (tối ưu)**

Mô hình MDVRPTW:

- mỗi xe xuất phát và quay về kho quản lý;
- chi phí cố định khi dùng xe và chi phí theo km của từng xe;
- giới hạn tải trọng và thể tích;
- chỉ xe thuộc kho được phép mới được ghé đơn;
- khung giờ [giờ mở; hạn chót − thời gian dỡ] và giờ hết ca;
- đơn không phục vụ được bị phạt rất lớn, nên chỉ bị bỏ khi thật sự không còn cách giao.

Mỗi đơn bị bỏ đều có lý do cụ thể: kho không tồn tại, thiếu tải trọng, thiếu thể tích, không kịp khung giờ, hoặc thiếu năng lực đội xe.

**Lịch trình**

- Đến sớm thì chờ. Thời gian di chuyển lấy theo phút, làm tròn lên.
- Giờ rời kho được lùi muộn nhất có thể mà không làm trễ đơn nào, để giảm thời gian chờ vô ích.

**Tự kiểm tra**

Mỗi kết quả được kiểm tra độc lập với dữ liệu gốc:

- giao lặp, bỏ sót đơn, sai kho;
- vượt tải trọng hoặc thể tích;
- bắt đầu dỡ sớm hơn giờ mở, giao trễ, về kho sau giờ hết ca.

Ngoài ra có thể chạy nguyên bản công cụ của TV5.

## 5. Mã nguồn của các thành viên được dùng nguyên bản

Các tệp trong `smartlog/vendor/`:

- `validate_data.py` (TV1): kiểm tra dữ liệu ba mức;
- `travel_common.py`, `travel_lookup.py`, `build_travel_matrix.py` (TV4): Haversine, ma trận ước lượng, OSRM, đọc và ghi `travel_matrix.csv`;
- `kiem_tra_ket_qua.py` (TV5): kiểm tra kết quả tuyến.

## 6. Lưu ý khi dùng thực tế

- Quãng đường lấy theo **đường thực OSRM**; **thời gian** là thời gian chạy tự do của ô tô (trung bình khoảng 48–50 km/h), chưa tính ùn tắc. Trên bộ gốc, nhân thời gian đi với 1,5 hoặc 2 vẫn cho cùng kế hoạch 2 xe, không đơn trễ (báo cáo, Bảng 6.9).
- Hồ sơ OSRM công cộng là **ô tô**: chưa xét đường cấm tải, giờ cấm tải. Cần đối chiếu các trục chính với quy định của thành phố.
- Máy chủ OSRM công cộng `router.project-osrm.org` chỉ dành cho thử nghiệm, có giới hạn tần suất. Khi dùng lâu dài nên tự dựng máy chủ OSRM và nhập địa chỉ vào tab 4.
- **Chi phí** 800.000 VND/xe/ca và 12.000 VND/km là giả định thử nghiệm. Sửa theo thực tế trong `vehicles.csv`.
- **Bản đồ** cần Internet để tải nền OpenStreetMap. Khi không có mạng, điểm và tuyến vẫn hiển thị trên nền trống.
- **Giới hạn thời gian giải** mặc định *Tự chọn theo số đơn*: 10 giây cho bộ dưới 25 đơn, 30 giây từ 25 đơn, 120 giây từ 100 đơn (theo thực nghiệm trong báo cáo, Mục VI.6.3, VI.7 và Phụ lục C). Bỏ chọn để tự đặt.

Nguồn dữ liệu bản đồ: © OpenStreetMap contributors. Bộ giải: Google OR-Tools. Bản đồ: Folium/Leaflet. Phông chữ giao diện: Be Vietnam Pro (SIL Open Font License, kèm trong `assets/fonts`).

## 7. Các việc còn lại và công cụ đi kèm

Báo cáo (Bảng 7.1) liệt kê các việc còn lại của từng thành viên. Các công cụ dưới đây giúp làm nốt và lưu bằng chứng trong `data/kiem_thu/`:

- `chay_phan_con_lai.bat`: chạy một lần ba bước dưới đây (bước 1 và 2 cần Internet).
- `tools/xac_minh_toa_do.py` (TV1): đối chiếu tọa độ D01–D28 với OpenStreetMap và đo khoảng cách tới đường; không tự sửa dữ liệu.
- `tools/chay_duong_thuc.py` (TV4, TV5): lấy ma trận đường thực OSRM cho bộ gốc và S01–S05, chạy lại First-Fit và OR-Tools (30 giây), chạy công cụ của TV5, tính hệ số đường vòng và tốc độ thực tế.
- `tools/chay_lai_tc.py` (TV5): chạy lại TC01–TC10 trên bộ giải tích hợp, mỗi trường hợp một thư mục riêng.
- `docs/NHAT_KY_LOI.csv` (TV5): nhật ký lỗi của dự án.
- `docs/THU_NGHIEM_NGUOI_DUNG.md` và `docs/phieu_thu_nghiem_nguoi_dung.csv` (TV3): kịch bản và phiếu thử nghiệm với nhân viên điều phối.
- `build_exe.bat` (TV3): đóng gói thành thư mục chạy độc lập có `SmartLogisticsApp.exe`.

## 8. Bản đồ Google Maps và chỉ đường

Trang **Bản đồ** có hai nguồn, chọn ở ô *Nguồn bản đồ*:

- **OpenStreetMap + OSRM**: miễn phí, không cần key. Bấm **Lấy đường đi thực tế** để vẽ tuyến theo mạng đường thật và lấy chỉ dẫn từng bước (tiếng Việt).
- **Google Maps**: cần API key. Vào **Xử lý → Cài đặt (Google API key, OSRM)...** rồi dán key.
  - Key phải bật **Maps JavaScript API** và **Routes API** và gắn tài khoản thanh toán; không giới hạn HTTP referrer.
  - Nền bản đồ là Google Maps; đường đi và chỉ dẫn lấy từ Google Routes API.
  - Theo điều khoản của Google, kết quả chỉ hiển thị trong app, không ghi ra tệp xuất.

Nút **Mở Google Maps** (trang Bản đồ) và **Chỉ đường trên Google Maps** (trang Kết quả → Chi tiết) mở chỉ đường của xe đang chọn trên Google Maps trong trình duyệt. Hai nút này **không cần API key**. Tuyến có hơn 9 điểm dừng được mở thành nhiều đoạn nối tiếp.

Trang **Kết quả** có hai chế độ:

- **Tóm tắt**: các thẻ KPI, câu kết luận, thẻ từng xe (thanh tải trọng và thể tích, thứ tự ghé), danh sách đơn chưa phục vụ kèm lý do.
- **Chi tiết**: chọn xe để xem lịch trình từng điểm, chỉ đường từng bước và kết quả tự kiểm tra ràng buộc.
