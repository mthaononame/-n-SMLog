# Tự đánh giá theo tiêu chuẩn

Đánh giá phiên bản 1.1.0 theo ba nhóm tiêu chí: chất lượng sản phẩm phần mềm (ISO/IEC 25010), kiểm chứng thuật
toán bằng bộ chuẩn quốc tế, và quy trình kỹ thuật thường gặp ở các công ty phần mềm lớn.
Mức: **Đạt**, **Một phần** (đạt ở phạm vi đồ án, cần thêm việc khi đưa vào doanh nghiệp), **Chưa**.

## 1. ISO/IEC 25010 – chất lượng sản phẩm

| Đặc tính | Mức | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Phù hợp chức năng | Đạt | TC01–TC10; kiểm tra độc lập 5 + 7 × số xe điều kiện; 45 kịch bản mở rộng | – |
| Hiệu năng | Một phần | 100 đơn trong ≤ 120 s; thử tới 300 đơn; Solomon 100 khách trong 60 s | Chưa đo với hàng nghìn đơn |
| Tương thích | Một phần | CSV và Excel vào/ra; tệp kết quả đọc được bằng công cụ của TV5 | Chưa có API nối với ERP/TMS |
| Khả dụng | Một phần | Giao diện tiếng Việt theo luồng 4 bước; thử nghiệm người dùng (docs/THU_NGHIEM_NGUOI_DUNG.md) | Chưa đánh giá trợ năng |
| Tin cậy | Một phần | Chạy không cần mạng sau lần đầu; báo lỗi có hướng xử lý; nhật ký lỗi | Phụ thuộc máy chủ OSRM công cộng ở lần đầu |
| Bảo mật | Một phần | Không gửi dữ liệu đơn hàng ra ngoài ngoài tọa độ cho OSRM | Không đăng nhập, phân quyền; Google API key lưu dạng chữ thường trong cài đặt Windows |
| Bảo trì | Đạt | Tách module; 28 kiểm thử, độ phủ lõi 81%; CI; ruff; tài liệu kiến trúc và ADR | Giao diện chưa có kiểm thử tự động |
| Chuyển đổi | Một phần | Windows là chính; CI chạy cả Windows và Ubuntu; đóng gói PyInstaller | Chưa có bộ cài đặt ký số |

## 2. Kiểm chứng thuật toán bằng bộ chuẩn quốc tế

| Tiêu chí | Mức | Bằng chứng |
|---|---|---|
| So với bộ chuẩn được công nhận | Đạt | 12 bài Solomon, 12/12 khả thi; 7/12 đúng số xe kết quả tốt nhất, chênh quãng đường trung bình 0,42% ([KIEM_CHUNG_SOLOMON.md](KIEM_CHUNG_SOLOMON.md)) |
| Tái lập được kết quả | Đạt | Ma trận lưu kèm dữ liệu; lệnh chạy lại `tools/chay_lai_tc.py`, `tools/chay_solomon.py` |
| So với cận dưới lý thuyết | Đạt | K_min cho mọi bộ dữ liệu; bộ gốc đạt đúng K_min = 2 |
| Dữ liệu thực tế quy mô doanh nghiệp | Chưa | Dữ liệu tự xây dựng, chưa có dữ liệu vận hành thật |

## 3. Quy trình kỹ thuật

| Thực hành | Mức | Ghi chú |
|---|---|---|
| Quản lý mã nguồn bằng Git | Đạt | GitHub |
| Quy trình nhánh, pull request, duyệt mã | Một phần | Đã quy định trong CONTRIBUTING.md; cần bật bảo vệ nhánh `main` trên GitHub |
| Kiểm tra tự động (CI) | Đạt | GitHub Actions: Windows + Ubuntu, Python 3.11 + 3.12 |
| Kiểm tra mã tĩnh | Đạt | ruff, pre-commit |
| Kiểm thử và độ phủ | Đạt | pytest + coverage, độ phủ lõi 81% |
| Đánh số phiên bản, nhật ký thay đổi | Đạt | SemVer, CHANGELOG.md |
| Tài liệu kiến trúc, quyết định thiết kế | Đạt | docs/ARCHITECTURE.md, docs/adr/ |
| Nhật ký vận hành | Đạt | logs/smartlog.log |
| Cấu hình tách khỏi mã | Đạt | Biến môi trường SMARTLOG_OSRM_URL, SMARTLOG_LOG_LEVEL |
| Khóa phiên bản thư viện | Một phần | Giới hạn phiên bản lớn; chưa có tệp khóa chính xác từng phiên bản |
| Quét bảo mật thư viện | Chưa | Có thể thêm pip-audit hoặc Dependabot |
| Giấy phép mã nguồn | Chưa | Nhóm cần tự chọn giấy phép (ví dụ MIT) |
