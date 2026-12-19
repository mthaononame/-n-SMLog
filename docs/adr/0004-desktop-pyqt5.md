# ADR 0004: Ứng dụng desktop PyQt5 thay vì ứng dụng web

- Trạng thái: Chấp nhận (11/2026)

## Bối cảnh
Nhóm viết lõi bằng Python; người dùng cần chạy trên máy văn phòng, kể cả khi mạng chập chờn.

## Quyết định
Dùng PyQt5 + QtWebEngine (khung bản đồ), đóng gói bằng PyInstaller (`build_exe.bat`).

## Hệ quả
- Chạy được không cần máy chủ; dữ liệu nằm trên máy người dùng.
- Cài đặt nặng (QtWebEngine), Qt5 lỗi khi đường dẫn có dấu: xử lý trong `main.py` và `tools/setup_env.bat`.
- Muốn nhiều người dùng chung phải tách lõi thành dịch vụ (API) ở giai đoạn sau.
