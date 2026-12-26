# Nhật ký thay đổi

Ghi theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/), đánh số phiên bản theo
[Semantic Versioning](https://semver.org/lang/vi/).

## [Chưa phát hành]
### Kiểm thử và đóng gói Windows
- Khôi phục 10 bài kiểm thử ILS và cơ chế dự phòng, nâng tổng số lên 121 bài.
- Thêm PyVRP vào bản đóng gói. Khi dùng môi trường ảo từ Conda, bổ sung các DLL còn thiếu trong thư mục chạy độc lập.
- Chuẩn hóa ký tự xuống dòng của tệp .bat để bản sao mới từ Git có trạng thái sạch.

### Đánh giá hiệu suất
- Bổ sung tỷ lệ đúng hạn trên toàn bộ nhu cầu, ưu tiên kế hoạch đạt kiểm tra và phân biệt chi phí với mức phục vụ.
- Thêm công cụ đánh giá ngoại tuyến, dữ liệu 54 lượt lập tuyến, 45 kịch bản và 12 bài Solomon.
- Ghi tên bộ giải thực tế, chỉ tính độ lệch quãng đường Solomon khi đạt đúng số xe tham chiếu và phương án khả thi.
### Đối soát nghiệp vụ
- Bổ sung các trang Phan_tich, Quy_tac và Tu_dien trong tệp kết quả Excel. Giữ định dạng CSV dùng cho TV5.
- Kiểm tra cùng một xe theo tải, thể tích và giờ. Tách nhu cầu bắt buộc theo kho khỏi đơn linh hoạt.
- Phát hiện đơn chưa giao lặp, xe lặp, phí cố định sai, thiếu thời gian dỡ, xuất phát sớm và tuyến thiếu điểm.
- Thêm 10 kiểm thử nghiệp vụ, hỗ trợ đường dẫn Unicode trong kiểm thử Qt và cấu hình CI kèm đóng gói mã nguồn.

### Thay đổi
- Bộ giải chính chuyển từ OR-Tools sang ILS (`smartlog/ils.py`, thư viện PyVRP); OR-Tools là bộ giải dự phòng và đối chứng.
  Căn cứ: `docs/SO_SANH_THUAT_TOAN.md`, `docs/adr/0005-ils-pyvrp.md`.
- Trang Bản đồ vẽ nền OpenStreetMap thẳng bằng Qt (`smartlog/ui/osm_map.py`): hiện ngay trong app trên mọi máy, không cần
  trình duyệt hay Google API key.
- Nền bản đồ lấy lần lượt từ OpenStreetMap, OpenStreetMap Đức và Esri; lý do một nguồn từ chối được ghi vào
  `logs/smartlog.log`.
- Sửa tọa độ trong tệp dữ liệu rồi bấm Tải lại: app nhận ra quãng đường đã lưu không còn đúng, lấy lại từ OSRM và báo điểm
  nào đã đổi.
- Đang lập kế hoạch hoặc lấy quãng đường thì app chờ xong mới cho mở bộ dữ liệu khác (báo "vui lòng chờ").
- Bộ dữ liệu không đọc được: trang Bắt đầu nêu tệp, dòng, cột bị lỗi; sửa tệp xong bấm Tải lại là nạp được.
- Đóng cửa sổ khi đang tính thì app thoát ngay.
- Cửa sổ hẹp (từ 1180 điểm ảnh): thanh các bước tự thu gọn, danh sách xe và các bảng hiện đủ chữ; bảng đơn chưa giao kèm
  cách xử lý nằm trên cùng trang Kế hoạch.
- Số trên bản đồ, bảng quãng đường, nhật ký và phần kiểm tra điều kiện hiện theo kiểu Việt Nam (1.234,5).
- Tệp Excel xuất ra ghi mức chừa thời gian (như OSRM, nhân 1,5 hoặc nhân 2) mà kế hoạch đã dùng.
- `run_tests.bat` và tác vụ kiểm thử của VS Code chạy bằng pytest, gồm đủ mọi bài kiểm thử.
- Dùng được với Python 3.14 (đã chạy đủ bộ kiểm thử); tệp `.bat` luôn giữ kiểu xuống dòng của Windows (`.gitattributes`).
- PyQt5 giới hạn dưới bản 5.15.12 để tương thích khi mở cửa sổ.
### Thêm
- Chọn tình trạng đường khi lập kế hoạch (thông thoáng, đông: chậm 1,5 lần, kẹt xe: chậm 2 lần); thời gian chạy xe được nhân
  trước khi xếp xe nên kế hoạch chừa thêm thời gian.
- Gợi ý cách xử lý cho từng lỗi nhập liệu ở trang Kiểm tra dữ liệu và khi bấm vào đơn chưa giao trên bản đồ
  (`smartlog/advice.py`).
- Lập kế hoạch xong là tự lấy đường đi thực tế từ OSRM và vẽ lên bản đồ; ô bản đồ đã xem được lưu trên máy 30 ngày.
- Kiểm thử khung bản đồ (`tests/test_osm_map.py`); kiểm thử giao diện bằng cách bấm ngẫu nhiên
  (`tests/ui_bam_ngau_nhien.py`).

## [1.1.0] - 2026-12-19
### Thêm
- Kiểm chứng bộ giải trên bộ chuẩn quốc tế Solomon (`smartlog/solomon.py`, `tools/chay_solomon.py`,
  `data/benchmark/solomon/`, `docs/KIEM_CHUNG_SOLOMON.md`).
- Kiểm tra tự động trên GitHub Actions (Windows và Ubuntu, Python 3.11 và 3.12): ruff và pytest có đo độ phủ.
- `pyproject.toml` (thông tin dự án, cấu hình ruff, pytest, coverage), `requirements-dev.txt`, `.pre-commit-config.yaml`,
  `.editorconfig`.
- Nhật ký ứng dụng `logs/smartlog.log` (xoay vòng 1 MB × 3 tệp) và cấu hình qua biến môi trường
  `SMARTLOG_OSRM_URL`, `SMARTLOG_LOG_LEVEL`.
- Tài liệu: `docs/ARCHITECTURE.md`, `docs/adr/`, `docs/DANH_GIA_TIEU_CHUAN.md`, `CONTRIBUTING.md`.
- Kiểm thử mới cho bản đồ, bộ chuẩn Solomon, cấu hình và nhật ký.
- Kiểm thử năm nhóm (bình thường, dữ liệu sai, biên, sự cố, tích hợp) trong `tests/test_debug_cases.py`.
### Thay đổi
- Bộ đọc CSV chỉ nhận số hữu hạn (từ chối `nan`, `inf`) và giờ không quá 24:00; báo đúng tệp, dòng, cột.
- Bộ giải trả trạng thái dữ liệu không hợp lệ khi ca xe bị ngược hoặc số không hữu hạn.
- Bản đồ escape tên khách, mã đơn, mã xe; tệp CSV/Excel xuất ra không chứa công thức từ dữ liệu người dùng.
- Địa chỉ máy chủ OSRM mặc định khai báo một chỗ (`smartlog/config.py`).
- Giới hạn phiên bản lớn của thư viện trong `requirements.txt` để tránh thay đổi không tương thích.
- Thang thời gian của bộ giải nới ra khi ca xe dài hơn 24 giờ (chỉ ảnh hưởng bộ Solomon; dữ liệu của ứng dụng
  giữ nguyên 24 giờ nên kết quả báo cáo không đổi).
- Sự cố khi lưu ma trận hoặc định dạng Excel được ghi vào nhật ký.

## [1.0.2] - 2026-12-18
### Thay đổi
- Giao diện gọn: bỏ chữ phụ, bỏ trang so sánh và First-Fit khỏi giao diện.
- Chứng từ giao hàng mới: lệnh vận chuyển kiêm bảng kê theo xe, phiếu giao hàng theo đơn.
- Nền bản đồ dùng CARTO và gửi kèm thông tin nguồn cho máy chủ ô bản đồ.

## [1.0.1] - 2026-12-10
### Thay đổi
- Quãng đường theo đường thực OSRM, bỏ ước lượng đường chim bay; chạy lại toàn bộ số liệu (báo cáo bản 10).

## [1.0.0] - 2026-11-30
### Thêm
- Phiên bản đầu: đọc và kiểm tra dữ liệu, bộ giải OR-Tools nhiều kho có khung giờ, First-Fit đối chứng,
  bản đồ, xuất kết quả, kiểm thử TC01–TC10 và kiểm thử mở rộng 45 kịch bản.
