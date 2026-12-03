# Kịch bản thử nghiệm với nhân viên điều phối

Mục đích: có bằng chứng ứng dụng đủ dễ dùng cho một nhân viên điều phối mới (yêu cầu “Khả năng sử dụng”, báo cáo Bảng 3.2), trước khi dùng trong vận hành thật. Đây là việc còn lại của TV3 (báo cáo Bảng 7.1).

## Chuẩn bị

- Người tham gia: 2–3 nhân viên điều phối hoặc người chưa từng dùng ứng dụng. Không giải thích thuật toán trước.
- Máy: Windows, ứng dụng đã mở bằng `run.bat`, chế độ cơ bản, đã chạy thử một lần để cài xong thư viện.
- Dữ liệu: bộ gốc, kịch bản S05, và một tệp có lỗi `data/kiem_thu/E02` (khối lượng âm).
- Người quan sát: một thành viên ghi phiếu `docs/phieu_thu_nghiem_nguoi_dung.csv`, không nhắc bài. Chỉ trợ giúp khi người thử bế tắc quá 2 phút, và ghi lại là “có trợ giúp”.

## Năm nhiệm vụ

| Mã | Nhiệm vụ đưa cho người thử | Hoàn thành khi |
| --- | --- | --- |
| NV1 | Lập kế hoạch giao hàng cho bộ dữ liệu gốc | Trang Kế hoạch giao hàng hiện phương án |
| NV2 | Cho biết đơn D07 do xe nào giao và xe đến lúc mấy giờ | Nói đúng mã xe và giờ đến trên lịch trình |
| NV3 | In phiếu giao hàng cho một xe | Phiếu của xe đó mở ra để in |
| NV4 | Mở kịch bản S05, cho biết đơn nào chưa giao được và nên xử lý thế nào | Nêu được D26 và gợi ý tách chuyến hoặc dùng xe lớn hơn |
| NV5 | Mở dữ liệu E02, tìm chỗ cần sửa | Chỉ ra đúng tệp, dòng và cột có khối lượng âm |

## Ghi nhận

Với mỗi nhiệm vụ: thời gian (giây), kết quả (tự làm, có trợ giúp, không xong), số lần hỏi, chỗ vướng ghi nguyên văn lời người thử, mức dễ dùng tự chấm từ 1 đến 5.

## Ngưỡng đạt đề xuất

- Ít nhất 4/5 nhiệm vụ tự làm được mà không cần trợ giúp.
- NV1 xong trong 2 phút.
- Mọi chỗ vướng được ghi lại thành một dòng trong `docs/NHAT_KY_LOI.csv` (mức “Thấp” nếu chỉ là cách diễn đạt) và sửa trước khi dùng thật.

Không điền số liệu thử nghiệm khi chưa thực hiện thật với người tham gia.
