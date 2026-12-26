# Đối soát kế hoạch trước khi giao việc

Trong ứng dụng, chọn bộ dữ liệu, lập kế hoạch rồi dùng **Xuất kết quả**. Mở `ket_qua_smart_logistics.xlsx`.
Các trạng thái là dự kiến của kế hoạch. Việc xác nhận giao hàng thực tế cần chứng từ riêng.

## Thứ tự đọc

1. **Thong_tin và Tu_dien**. Kiểm tra nguồn quãng đường, hệ số thời gian, đơn vị và nguồn của từng trường. Tu_dien là bản sao từ `data/giai_thich_cot.csv` của mô hình mẫu, chỉ xuất khi có tệp này. Xác minh lại đơn giá và nguồn dữ liệu nếu dùng bộ ngoài.
2. **Kiem_tra_du_lieu**. Khi ứng dụng gửi kèm kết quả kiểm tra, sửa lỗi định dạng hoặc tham chiếu trên bản sao đầu vào. Đơn vượt tải vẫn phải được đối soát.
3. **KiemTra của từng phương pháp**. Lọc KHÔNG ĐẠT và tra mã trong **Quy_tac**. First-Fit có thể giao trễ do không xét giờ khi phân xe. Danh mục BR01–BR11 mô tả cả quy trình. Bộ kiểm tra tuyến không tự chứng minh dữ liệu gốc chưa bị sửa hoặc ma trận phản ánh giao thông thực tế.
4. **Phan_tich**. Mỗi dòng ứng với một đơn chưa giao của một phương pháp. Đọc theo thứ tự các cột dưới đây. Không cộng số xe giữa các dòng vì cùng xe có thể là ứng viên cho nhiều đơn.
5. **KPI**. So sánh tỷ lệ phục vụ trên tổng đơn trước khi so chi phí. Tỷ lệ đúng hạn lấy mẫu số là số đơn đã phân. Khi chưa phân được đơn nào, giá trị 0% trong ứng dụng là quy ước hiển thị.

| Cột | Cách tính | Nếu còn 0 xe |
|---|---|---|
| xe_dung_kho_va_ca | Xe thuộc kho được giao, giờ bắt đầu ca không sau giờ kết thúc | Kiểm tra kho và ca |
| xe_du_kg_va_m3 | Cùng một xe trong nhóm trước đủ cả kg và m³ | Kiểm tra đơn vị và phương tiện |
| xe_kip_chuyen_rieng | Xuất đầu ca, đi thẳng, đợi mở cửa, dỡ đủ thời lượng rồi về kịp ca | Đối chiếu giờ nhận và thời gian chạy |

Ô trống cho biết bước kiểm tra chưa được thực hiện. Khi còn xe ở bước cuối, cần xem các đơn khác cùng dùng xe, mức tải còn lại và thứ tự ghé. Thử chuyến riêng chỉ kiểm tra một tuyến trực tiếp. Nếu thiếu dữ liệu ma trận, không suy diễn kết quả về thời gian.

## Đối chiếu S05

Dùng ma trận có sẵn, hệ số 1,0. Đơn D26 nặng 2.900 kg vượt tải tối đa 2.500 kg. Bốn xe chỉ có 60 m³ cho 90,72 m³ nhu cầu. Kể cả khi mọi đơn đã phân đều đúng hạn, vẫn phải lập danh sách xử lý các đơn còn lại. Tập đơn được chọn có thể thay đổi theo thời gian chạy của ILS.

## Khi thay bộ dữ liệu

Giữ nguyên nghĩa của hạn giao và đơn vị. Thay danh sách xe, kho, đơn và tạo lại ma trận nếu thay mã hoặc tọa độ. Xác minh ràng buộc một chuyến mỗi xe, không tách đơn và ca trong ngày. Nếu cách vận hành khác, phải sửa cả mô hình lẫn kiểm thử trước khi dùng kết quả.

Chạy `python -m pytest tests/test_business.py` để kiểm tra riêng các tình huống biên. Chạy `python -m pytest` để kiểm tra toàn bộ phần lõi và bản đồ.
