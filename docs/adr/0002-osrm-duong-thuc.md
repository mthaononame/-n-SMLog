# ADR 0002: Quãng đường theo đường thực từ OSRM, không dùng đường chim bay

- Trạng thái: Chấp nhận (12/2026), thay cho cách ước lượng Haversine × hệ số đường vòng

## Bối cảnh
Đường chim bay sai lệch lớn ở nội thành (sông, đường một chiều). Kế hoạch phải khớp với quãng đường xe thực chạy.

## Quyết định
Lấy ma trận khoảng cách và thời gian từ OSRM (dữ liệu OpenStreetMap), lưu `travel_matrix.csv` vào thư mục dữ liệu.
Lần sau chạy không cần mạng và cho cùng số liệu. Không tự đổi sang đường chim bay khi mất mạng.

## Hệ quả
- Lần đầu mở bộ dữ liệu mới cần Internet.
- Máy chủ công cộng là bản demo: doanh nghiệp nên tự dựng OSRM và trỏ `SMARTLOG_OSRM_URL` tới đó.
- Thời gian là thời gian thông thoáng, chưa có kẹt xe và chưa có hồ sơ xe tải.
