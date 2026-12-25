# ADR 0001: Dùng Google OR-Tools làm bộ giải định tuyến

- Trạng thái: Được thay bằng [ADR 0005](0005-ils-pyvrp.md) (24/12/2026); OR-Tools còn là bộ giải dự phòng

## Bối cảnh
Bài toán nhiều kho, khung giờ cứng, hai chiều tải (kg, m³), đơn chỉ được phục vụ từ một số kho. Cần lời giải tốt
trong vài chục giây trên máy văn phòng, mã nguồn mở, dùng được từ Python.

## Phương án đã xét
- Tự viết heuristic (First-Fit, chèn rẻ nhất): dễ hiểu nhưng chất lượng kém, phải tự viết tìm kiếm cục bộ.
- Mô hình MILP (PuLP/CBC): chứng minh được tối ưu nhưng chỉ chạy nổi vài chục đơn.
- OR-Tools Routing: có sẵn chiều tải, khung giờ, chi phí cố định, phạt bỏ đơn và Guided Local Search.

## Quyết định
Dùng OR-Tools Routing; giữ First-Fit làm phương án đối chứng và dự phòng.

## Hệ quả
- Không chứng minh được nghiệm tối ưu: bù bằng cận dưới K_min, kiểm thử độ ổn định và bộ chuẩn Solomon.
- Phụ thuộc phiên bản OR-Tools: giới hạn `ortools>=9.10,<10` trong requirements.
