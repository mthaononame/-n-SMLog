# ADR 0003: Lưu dữ liệu bằng tệp CSV theo thư mục, chưa dùng cơ sở dữ liệu

- Trạng thái: Chấp nhận (11/2026)

## Bối cảnh
Người dùng là điều phối viên của doanh nghiệp vừa và nhỏ, dữ liệu thường xuất từ Excel hoặc phần mềm bán hàng.
Đồ án cần dữ liệu dễ đọc, dễ chấm, dễ tái lập kết quả.

## Quyết định
Mỗi bộ dữ liệu là một thư mục gồm `orders.csv`, `vehicles.csv`, `depots.csv`, `travel_matrix.csv`. Có mẫu Excel để nhập.

## Hệ quả
- Một người dùng một máy; chưa có phân quyền, lịch sử thay đổi, nhiều người cùng sửa.
- Khi đưa vào doanh nghiệp: thay lớp đọc dữ liệu bằng cơ sở dữ liệu hoặc API của hệ thống quản lý đơn hàng;
  lõi tối ưu giữ nguyên vì chỉ làm việc với đối tượng `Dataset`.
