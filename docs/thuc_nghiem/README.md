# Kiểm chứng dữ liệu và hiệu suất lập tuyến

## Quy trình chạy lại

Từ thư mục có main.py, cài thư viện theo requirements.txt với Python 3.11 trở lên và dùng một thư mục đầu ra mới.

```bash
python tools/danh_gia.py ket_qua_moi --seconds 3 --repeats 3 --extra --sensitivity
```

Các lần chạy sử dụng ma trận OSRM có sẵn và hệ số thời gian 1,0 trên sáu bộ của nhóm. Công cụ dừng khi thiếu ma trận hợp lệ. ILS dùng PyVRP trực tiếp với seed 1, OR-Tools dùng PARALLEL_CHEAPEST_INSERTION và GUIDED_LOCAL_SEARCH mặc định của ứng dụng. Giới hạn tìm kiếm mỗi phương pháp là 3 giây. First-Fit chạy một lượt tham lam đến khi xếp xong, không xét giờ khi phân xe. Ba lượt đổi thứ tự phương pháp theo vòng. Thời gian thực đo bao gồm khởi tạo, có thể vượt giới hạn tìm kiếm.

Đây là phép thử trên dữ liệu kịch bản. Ba lần chạy cùng seed chỉ phản ánh độ ổn định theo thời gian chạy. Không ước lượng ý nghĩa thống kê, khả năng tổng quát hóa trên đơn thật hay độ trễ ngoài đường từ kết quả này.

## Cách đọc

- [Môi trường](moi_truong.csv) và [kiểm tra đầu vào](chat_luong.csv). Sáu bộ có 138 lượt đơn, không có khóa trùng trong từng tệp hoặc ô trống trong 1.786 ô dữ liệu kho, xe, đơn. Ma trận đủ 3.812 cặp có hướng ngoài đường chéo. S05 có ba cảnh báo về tải D26, tổng kg và tổng m³.
- [54 lượt chạy](tuyen.csv) và [trung vị từng bộ](tong_hop.csv). Dùng kiểm tra độc lập thay vì dựa riêng vào trạng thái FEASIBLE. Cột lan_dat đếm số lần không có vi phạm. Một kế hoạch hợp lệ có thể chưa giao hết đơn.
- [Độ nhạy S02](do_nhay_S02.csv). Kiểm tra bổ sung một lần mỗi mốc 15 và 30 giây sau khi thấy chênh lệch ở 3 giây. Cả hai đạt 180,719 km so với 180,876 km. Không coi đây là hai lần chạy lại toàn bộ sáu bộ.
- [45 kịch bản](mo_rong.csv) dùng dữ liệu có sẵn trong data/kiem_thu, ma trận ước lượng và giới hạn 3 giây. Đạt 232 điều kiện của 45 ca. Có 16 ca chặn dữ liệu và 29 ca gọi ILS. Các cột or_ giữ tên cũ để tương thích, cột bo_giai ghi phương pháp thực chạy.
- [12 bài Solomon](solomon.csv) có tệp đầu vào cục bộ. Hai phương pháp đều cho 12 phương án khả thi. ILS đạt số xe của BKS trên 8 bài, OR-Tools trên 6 bài. Chỉ tính phần trăm lệch quãng đường khi phương án khả thi và số xe bằng BKS. Không gộp các bài hiệu chỉnh này với 44 bài đánh giá lưu trước đây.

## Kết quả trên sáu bộ

| Phương pháp | Phân được | Trễ | Đúng hạn / tổng | Tổng km theo trung vị từng bộ |
|---|---:|---:|---:|---:|
| First-Fit | 129 | 31 | 98/138 | 1.110,536 |
| OR-Tools | 132 | 0 | 132/138 | 837,448 |
| ILS | 134 | 0 | 134/138 | 841,047 |

Với N đơn đầu vào, G đơn được phân và H đơn dỡ xong đúng hạn, ba tỷ lệ là G/N, H/G và H/N. Nếu G bằng 0, H/G không xác định, cột số giữ 0 theo quy ước cũ. Khi gộp, cộng số đơn trước khi chia. Đánh giá chi phí vận hành tách riêng khỏi hệ số phạt bỏ đơn của mô hình.

Trên S03 và S05, OR-Tools bỏ lại nhiều hơn ILS một đơn mỗi bộ. Chỉ bốn bộ gốc, S01, S02, S04 có cùng tập đơn phục vụ đủ và hợp lệ cho cả hai. Tổng quãng đường ILS là 543,716 km so với 567,885 km của OR-Tools, giảm 4,26%. Chi phí lần lượt 18.524.592 và 18.814.620 đồng theo giả định, giảm 1,54%. Đây là so sánh có điều kiện trên bốn bộ.

## Phạm vi đối chiếu kết quả cũ

Tính lại [88 dòng kết quả Solomon](../../data/benchmark/solomon/ket_qua_44_bai.csv) theo số xe trước, quãng đường sau cho 36 bài ILS tốt hơn và 8 bài hòa. Trên 24 bài cùng đạt số xe tham chiếu, chênh lệch km trung bình là 0,20% với ILS và 4,04% với OR-Tools. Đây là kiểm tra bảng đã lưu, chưa giải lại 44 bài. Không dùng số liệu trên để xác nhận huấn luyện mô hình thời gian hoặc phân loại giao thông.
