# Nhật ký thay đổi

Ghi theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/), đánh số phiên bản theo
[Semantic Versioning](https://semver.org/lang/vi/).

## [Chưa phát hành]
### Sửa
- Trang Bản đồ hiện ngay trong app trên mọi máy: nền OpenStreetMap vẽ thẳng bằng Qt (`smartlog/ui/osm_map.py`), không
  còn phụ thuộc QtWebEngine nên không phải mở trình duyệt, không cần Google API key.
- Bỏ nền CARTO (đòi API key từ 25/9/2026); app thử lần lượt OpenStreetMap, OpenStreetMap Đức và Esri, không cần key,
  lý do một nguồn từ chối được ghi vào `logs/smartlog.log`.
- Khóa PyQt5 dưới 5.15.12: bản 5.15.12 làm Python sập ngay khi tạo cửa sổ, nên máy cài mới không mở được app.
- Cột Cách xử lý của đơn chưa giao được không còn bị đẩy ra ngoài khung khi cửa sổ hẹp; phần này nằm trên cùng trang Kế hoạch.
### Thêm
- Gợi ý cách xử lý cho từng lỗi ở trang Kiểm tra dữ liệu và khi bấm vào đơn chưa giao trên bản đồ (`smartlog/advice.py`).
- Lập kế hoạch xong là tự lấy đường đi thực tế từ OSRM và vẽ lên bản đồ; ô bản đồ đã xem được lưu trên máy 30 ngày.
- Kiểm thử khung bản đồ (`tests/test_osm_map.py`).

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
### Sửa (chi tiết: docs/BAO_CAO_DEBUG.md)
- BUG-01: bộ đọc CSV từ chối 'nan', 'inf' và báo đúng tệp, dòng, cột.
- BUG-02: giờ sau 24:00 (ví dụ 24:30) bị từ chối.
- BUG-03: bộ giải không còn dừng với "CP Solver fail" khi ca xe bị ngược; số không hữu hạn trả trạng thái dữ liệu không hợp lệ.
- BUG-04 (bảo mật): bản đồ escape tên khách, mã đơn, mã xe trong tooltip và tiêu đề tuyến.
- BUG-05 (bảo mật): tệp CSV/Excel xuất ra không còn chứa công thức từ dữ liệu người dùng.
- Kiểm thử năm nhóm (bình thường, dữ liệu sai, biên, sự cố, tích hợp) trong tests/test_debug_cases.py.
### Thay đổi
- Địa chỉ máy chủ OSRM mặc định khai báo một chỗ (`smartlog/config.py`) thay vì lặp ở bốn tệp.
- Giới hạn phiên bản lớn của thư viện trong `requirements.txt` để tránh thay đổi không tương thích.
- Thang thời gian của bộ giải nới ra khi ca xe dài hơn 24 giờ (chỉ ảnh hưởng bộ Solomon; dữ liệu của ứng dụng
  giữ nguyên 24 giờ nên kết quả báo cáo không đổi).
- Các lỗi trước đây bị bỏ qua im lặng (lưu ma trận, định dạng Excel) nay được ghi vào nhật ký.

## [1.0.2] - 2026-12-18
### Thay đổi
- Giao diện gọn: bỏ chữ phụ, bỏ trang so sánh và First-Fit khỏi giao diện.
- Chứng từ giao hàng mới: lệnh vận chuyển kiêm bảng kê theo xe, phiếu giao hàng theo đơn.
### Sửa
- Nền bản đồ xám: dùng CARTO mặc định và gửi kèm thông tin nguồn cho máy chủ ô bản đồ.

## [1.0.1] - 2026-12-10
### Thay đổi
- Quãng đường theo đường thực OSRM, bỏ ước lượng đường chim bay; chạy lại toàn bộ số liệu (báo cáo bản 10).

## [1.0.0] - 2026-11-30
### Thêm
- Phiên bản đầu: đọc và kiểm tra dữ liệu, bộ giải OR-Tools nhiều kho có khung giờ, First-Fit đối chứng,
  bản đồ, xuất kết quả, kiểm thử TC01–TC10 và kiểm thử mở rộng 45 kịch bản.
