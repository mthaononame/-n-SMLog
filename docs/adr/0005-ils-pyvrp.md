# ADR 0005: Dùng ILS làm bộ giải chính, OR-Tools dự phòng

- Trạng thái: Chấp nhận (24/12/2026). Thay phần quyết định của ADR 0001.

## Bối cảnh
ADR 0001 chọn OR-Tools khi mới chỉ so với First-Fit. Giảng viên góp ý thuật toán phải được chọn và đánh giá bằng dữ liệu,
nên nhóm so nhiều thuật toán trên cùng dữ liệu, tách tập hiệu chỉnh và tập đánh giá.

## Quyết định
Dùng tìm kiếm cục bộ lặp (Iterated Local Search, ILS) của thư viện PyVRP (`smartlog/ils.py`). ILS rẻ nhất trên các bộ hiệu
chỉnh và giữ được ưu thế trên tập đánh giá: [SO_SANH_THUAT_TOAN.md](../SO_SANH_THUAT_TOAN.md).

## Hệ quả
- Máy chưa cài được PyVRP, hoặc ILS không cho phương án: ứng dụng tự chuyển sang OR-Tools và ghi chú trong kết quả.
- OR-Tools vẫn chọn được ở phần thiết lập thuật toán để đối chứng.
- PyVRP cần Python 3.11 trở lên và đang ở giai đoạn 0.x, nên khóa `pyvrp>=0.14,<0.15`.
- Kế hoạch sát giờ hơn nên nhạy hơn khi đường chậm; cần chừa thêm thời gian ở khung giờ cao điểm.
