# Hướng dẫn nhanh

Phần mềm giúp bạn chia đơn hàng trong ngày cho các xe, sắp thứ tự giao để kịp giờ khách nhận, không chở quá tải và tốn ít chi phí nhất. Chỉ cần làm 3 bước ở trang **Bắt đầu**.

## Bước 1. Chọn đơn hàng cần giao

- Chọn bộ dữ liệu ở ô trên cùng bên trái, hoặc bấm **Chọn dữ liệu khác** để mở thư mục của bạn.
- Thư mục dữ liệu gồm 3 tệp: danh sách **kho** (`depots.csv`), **xe** (`vehicles.csv`) và **đơn hàng** (`orders.csv`). Có thể nhập từ một tệp Excel có 3 sheet cùng tên: trang **Dữ liệu**, nút **Nhập từ Excel**.
- Phần mềm tự kiểm tra dữ liệu. Nếu có lỗi, bấm **Xem lỗi cần sửa**: mỗi lỗi ghi rõ tệp, dòng, cột. Sửa bằng Excel, lưu lại, rồi bấm **Tải lại** (phím F5).

## Bước 2. Lập kế hoạch giao hàng

- Chọn **tình trạng đường** hôm nay ở ô cạnh nút Lập kế hoạch: đường thông thoáng, đường đông (chậm 1,5 lần) hoặc kẹt xe (chậm 2 lần). Chọn mức chậm hơn thì kế hoạch chừa thêm thời gian, có thể phải để lại vài đơn sát giờ.
- Bấm **Lập kế hoạch** (hoặc Ctrl+R). Mất khoảng 10 giây; 30 giây nếu có từ 25 đơn, 2 phút nếu có từ 100 đơn trở lên.
- Phần mềm xét đủ: tải trọng và thể tích từng xe, kho nào được giao đơn nào, giờ khách nhận hàng, giờ hết ca của xe, chi phí mỗi ca và mỗi km.

## Bước 3. Giao việc cho tài xế

- **Xem kế hoạch**: mỗi xe một thẻ, gồm giờ rời kho và về kho, thứ tự ghé, mức chở đầy. Bấm vào thẻ để xem lịch trình từng điểm.
- **In phiếu giao hàng**: mở trang in trong trình duyệt, gồm lệnh vận chuyển cho tài xế (mỗi xe một trang A4, có giờ đến dự kiến, giờ khách nhận, địa chỉ, khối lượng) và phiếu giao hàng từng đơn để khách ký nhận.
- **Bản đồ**: tuyến của từng xe trên nền OpenStreetMap, đường đi tự hiện sau khi lập kế hoạch (cần Internet); kéo để di chuyển, lăn chuột để phóng, bấm vào điểm để xem chi tiết; nút **Google Maps** mở chỉ đường cho tài xế.
- **Xuất Excel**: lưu toàn bộ kế hoạch, kèm phiếu giao hàng.

## Đọc kế hoạch

| Thấy | Nghĩa là |
|---|---|
| Nhãn xanh **Đúng hạn** | Mọi điểm của xe được giao trong giờ khách nhận |
| Nhãn đỏ **TRỄ** | Điểm đó dự kiến giao sau giờ khách nhận |
| Thanh tải trọng **cam** hoặc **đỏ** | Xe gần đầy (từ 85%) hoặc quá tải |
| **Đơn chưa giao được** | Kèm lý do và gợi ý xử lý: thêm xe, tách đơn, nới giờ nhận... |
| **chờ tới 13:00** | Xe đến sớm, phải đợi tới giờ khách nhận |

## Chế độ nâng cao

Bật công tắc **Chế độ nâng cao** ở góc dưới thanh bên để thấy thêm:

- **Kiểm tra dữ liệu**: bảng lỗi và cảnh báo chi tiết.
- **Quãng đường**: xem quãng đường, thời gian theo đường thực (OSRM) giữa mọi cặp điểm; lấy lại từ OSRM khi cần. Nếu bạn sửa tọa độ trong tệp dữ liệu rồi bấm **Tải lại**, phần mềm tự lấy lại quãng đường (cần Internet).
- **Thuật toán**: chọn bộ giải, thời gian tính (mặc định tự chọn theo số đơn), thử thay đổi chi phí cho mọi xe. Mặc định dùng ILS; OR-Tools để đối chứng và tự thay khi máy chưa cài được PyVRP.

## Phím tắt

Ctrl+R lập kế hoạch · Ctrl+P in phiếu giao hàng · Ctrl+E xuất Excel · Ctrl+O mở dữ liệu · F5 tải lại · F1 hướng dẫn
