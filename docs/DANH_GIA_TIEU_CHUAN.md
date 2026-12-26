# Tự đánh giá theo tiêu chuẩn

Đánh giá phiên bản 1.1.0 và phần đổi sang ILS (chưa phát hành) theo ba nhóm tiêu chí: chất lượng sản phẩm phần mềm (ISO/IEC 25010), kiểm chứng thuật
toán bằng bộ chuẩn quốc tế, và quy trình kỹ thuật thường gặp ở các công ty phần mềm lớn.
Mức: **Đạt**, **Một phần** (đạt ở phạm vi đồ án, cần thêm việc khi đưa vào doanh nghiệp), **Chưa**.

## 1. ISO/IEC 25010 – chất lượng sản phẩm

| Đặc tính | Mức | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Phù hợp chức năng | Đạt | TC01–TC10; kiểm tra độc lập 5 + 7 × số xe điều kiện; 45 kịch bản mở rộng | – |
| Hiệu năng | Một phần | 100 đơn trong ≤ 120 s; thử tới 2.000 đơn; Solomon 100 khách trong 60 s | Từ 1.000 đơn nên giải lâu hơn 2 phút |
| Tương thích | Một phần | CSV và Excel vào/ra; tệp kết quả đọc được bằng công cụ của TV5 | Chưa có API nối với ERP/TMS |
| Khả dụng | Một phần | Giao diện tiếng Việt theo luồng 4 bước; kịch bản thử nghiệm người dùng (docs/THU_NGHIEM_NGUOI_DUNG.md) | Chưa thử với người dùng thực tế hoặc đánh giá trợ năng |
| Tin cậy | Một phần | Chạy không cần mạng sau lần đầu; báo lỗi có hướng xử lý; nhật ký lỗi | Phụ thuộc máy chủ OSRM công cộng ở lần đầu |
| Bảo mật | Một phần | Ứng dụng gửi tọa độ cho OSRM để lấy quãng đường | Không đăng nhập, phân quyền; Google API key lưu dạng chữ thường trong cài đặt Windows |
| Bảo trì | Đạt | Tách module; 121 bài pytest đạt trên Windows với Python 3.14.7, độ phủ lõi 85% (loại trừ ui và vendor), có CI và Ruff | 48 mục kiểm tra giao diện chạy riêng ngoài pytest |
| Chuyển đổi | Một phần | Windows là chính; CI chạy cả Windows và Ubuntu; đóng gói PyInstaller | Chưa có bộ cài đặt ký số |

## 2. Kiểm chứng thuật toán bằng bộ chuẩn quốc tế

| Tiêu chí | Mức | Bằng chứng |
|---|---|---|
| So với bộ chuẩn được công nhận | Đạt | 44 bài Solomon ngoài phần hiệu chỉnh, đều khả thi; 41/44 đúng số xe kết quả tốt nhất, ở các bài này quãng đường dài hơn trung bình 0,51% ([KIEM_CHUNG_SOLOMON.md](KIEM_CHUNG_SOLOMON.md)) |
| Tái lập được kết quả | Đạt | Ma trận lưu kèm dữ liệu; lệnh chạy lại `tools/chay_lai_tc.py`, `tools/chay_solomon.py` |
| So với cận dưới lý thuyết | Đạt | K_min cho mọi bộ dữ liệu; 5/6 bộ của đồ án đạt đúng K_min |
| Chọn và chấm trên hai phần dữ liệu khác nhau | Đạt | Hiệu chỉnh 208 đơn, đánh giá 445 đơn thật ở Hy Lạp ([SO_SANH_THUAT_TOAN.md](SO_SANH_THUAT_TOAN.md)) |
| Dữ liệu thực tế quy mô doanh nghiệp | Một phần | Có đơn giao hàng thật ở Hy Lạp và Mỹ; chưa có dữ liệu vận hành của doanh nghiệp Việt Nam |

## 3. Quy trình kỹ thuật

| Thực hành | Mức | Ghi chú |
|---|---|---|
| Quản lý mã nguồn bằng Git | Đạt | GitHub |
| Quy trình nhánh, pull request, duyệt mã | Một phần | Đã quy định trong CONTRIBUTING.md; cần bật bảo vệ nhánh `main` trên GitHub |
| Kiểm tra tự động (CI) | Đạt | GitHub Actions: Windows + Ubuntu, Python 3.11 + 3.12 |
| Kiểm tra mã tĩnh | Đạt | ruff, pre-commit |
| Kiểm thử và độ phủ | Đạt | pytest + coverage, độ phủ lõi 85% |
| Đánh số phiên bản, nhật ký thay đổi | Đạt | SemVer, CHANGELOG.md |
| Tài liệu kiến trúc, quyết định thiết kế | Đạt | docs/ARCHITECTURE.md, docs/adr/ |
| Nhật ký vận hành | Đạt | logs/smartlog.log |
| Cấu hình tách khỏi mã | Đạt | Biến môi trường SMARTLOG_OSRM_URL, SMARTLOG_LOG_LEVEL |
| Khóa phiên bản thư viện | Một phần | Giới hạn phiên bản lớn; chưa có tệp khóa chính xác từng phiên bản |
| Quét bảo mật thư viện | Chưa | Có thể thêm pip-audit hoặc Dependabot |
| Giấy phép mã nguồn | Chưa | Nhóm cần tự chọn giấy phép (ví dụ MIT) |
