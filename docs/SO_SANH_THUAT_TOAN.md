# So sánh và lựa chọn thuật toán

Tài liệu ghi lại cách nhóm chọn bộ giải: nhiều thuật toán chạy trên cùng dữ liệu, cùng thời gian, cùng cách tính điểm.
Quy tắc đặt trước khi chạy: chọn cách rẻ nhất không trễ đơn nào trên phần hiệu chỉnh, rồi kiểm lại trên phần đánh giá. Điểm
của phần đánh giá không dùng để chọn.

## Dữ liệu

| Nguồn | Hiệu chỉnh | Đánh giá | Bản chất |
|---|---|---|---|
| Giao thuốc ở Hy Lạp (Vrani và cộng sự, 2025, Data in Brief 61, 111762) | Ngày 1–3 (208 đơn) | Ngày 4–9 (445 đơn) | Đơn thật của một công ty logistics; đội xe và chi phí là giả định của nhóm |
| Mô phỏng TP.HCM (`smartlog/testgen.py`) | seed 1001–1010 | seed 2001–2020 (1.020 đơn) | Dữ liệu tự sinh, nhiều kho, quãng đường ước lượng |
| Solomon (1987) | 12 bài | 44 bài | Bài chuẩn, có kết quả tốt nhất đã công bố (SINTEF) |
| ORTEC, cuộc thi EURO Meets NeurIPS 2022 | không dùng | 16 bài, 200–329 khách | Đơn giao hàng thật ở Mỹ đã ẩn danh; kiểm tra thêm sau khi đã chọn |

## Chọn thuật toán

208 đơn hiệu chỉnh ở Hy Lạp, 30 giây mỗi ngày:

| Thuật toán | Số xe | Quãng đường (km) | Chi phí so với ILS | Đơn trễ |
|---|---|---|---|---|
| First-Fit (xếp lần lượt) | 5 | 783 | loại vì trễ | 120 |
| OR-Tools, Simulated Annealing | 12 | 889 | +25,3% | 0 |
| OR-Tools, Tabu Search | 11 | 821 | +15,3% | 0 |
| OR-Tools, Guided Local Search | 10 | 786 | +7,8% | 0 |
| **ILS** | **9** | **748** | **0%** | **0** |

Trong ba ngày này không cách nào rẻ hơn ILS; riêng ngày 3 Tabu Search ra cùng chi phí. Phần lớn mức hơn so với Guided Local
Search nằm ở ngày 2, nhờ bớt một xe.

Trên 10 bộ TP.HCM hiệu chỉnh, 10 giây mỗi lần chạy:

| Thuật toán | Chi phí so với tốt nhất | Số xe | Đơn trễ |
|---|---|---|---|
| First-Fit | +36,9% | 56 | 132 |
| OR-Tools, Simulated Annealing | +8,8% | 53 | 0 |
| OR-Tools, Tabu Search | +4,1% | 49 | 0 |
| OR-Tools, Guided Local Search | +3,1% | 49 | 0 |
| **ILS** | **0%** | **47** | 0 |

## Kết quả của ILS trên phần đánh giá

| Dữ liệu | ILS | OR-Tools | First-Fit |
|---|---|---|---|
| Hy Lạp, 445 đơn, 30 giây | 19 xe; 1.587 km; 0 trễ | 23 xe; 1.712 km; 0 trễ | 10 xe; 1.442 km; 308 trễ |
| TP.HCM nhiều kho, 1.020 đơn, 30 giây | 89 xe; 3.588 km; 0 trễ | 95 xe; 3.788 km; 0 trễ | 112 xe; 5.522 km; 311 trễ |
| Solomon, 44 bài, 60 giây | 41 bài bằng số xe tốt nhất, quãng đường +0,5% | 24 bài, +4,0% | – |
| ORTEC, 16 bài, 60 giây | thời gian lái ít hơn ở cả 16 bài, trung bình 7,2% | mốc so sánh | – |

Mọi kế hoạch của ILS đều đạt khi kiểm tra lại độc lập. OR-Tools ở bảng này dùng SAVINGS + Guided Local Search, cấu hình tốt
nhất trong 9 cấu hình đã thử trên phần hiệu chỉnh; ILS để mặc định. Phần trăm quãng đường của Solomon chỉ tính trên các bài
bằng số xe tốt nhất. Chạy lại ILS với 5 số ngẫu nhiên khác nhau trên 445 đơn: lần nào cũng 19 xe, 1.575–1.603 km.

## Khi đường chậm hơn dự tính

Sáu bộ của đồ án (138 đơn), xếp xe theo thời gian OSRM nhân hệ số, rồi tính lại khi mọi đoạn đường chậm gấp đôi:

| Xếp xe theo | Đơn giao được | Đơn trễ, xe rời kho đúng giờ in trên lệnh | Đơn trễ, xe rời kho ngay đầu ca |
|---|---|---|---|
| Thời gian OSRM gốc | 134 | 43 | 19 |
| OSRM x 1,5 | 133 | 31 | 9 |
| OSRM x 2 | 131 | 0 | 0 |

Giờ xuất kho in trên lệnh là giờ muộn nhất còn kịp, nên khi đường chậm hơn mức đã chừa thì trễ nhiều.

## Dự đoán thời gian chạy xe (Delhivery)

Dữ liệu 26.369 chặng của công ty Delhivery (Ấn Độ), nhãn là thời gian chạy thật; phần huấn luyện 12–26/9/2018, phần đánh giá
27/9–3/10/2018, chia sẵn theo ngày tạo chuyến. Bỏ 52 chặng bất thường ở phần huấn luyện, giữ nguyên phần đánh giá. Cách dự đoán
được chọn bằng ba lượt kiểm định theo thời gian trong phần huấn luyện.

| Cách dự đoán | MAE kiểm định (phút) | MAE đánh giá (phút) | RMSE đánh giá (phút) | R² |
|---|---|---|---|---|
| Thời gian OSRM gốc | 112,5 | 107,4 | 247,4 | 0,61 |
| Hồi quy tuyến tính | 51,5 | 53,3 | 125,0 | 0,90 |
| OSRM x 2 (trung vị thời gian thật / OSRM) | 48,7 | 49,2 | 128,3 | 0,89 |
| Random Forest | 44,1 | 44,0 | 109,0 | 0,92 |
| Gradient Boosting | 43,7 | 43,0 | 124,1 | 0,90 |
| Gradient Boosting có lịch sử tuyến | 34,3 | 33,0 | 98,3 | 0,94 |
| **Hệ số riêng từng tuyến** | **33,9** | **32,1** | **91,9** | **0,95** |

Mức "Kẹt xe: chậm 2 lần" trong ứng dụng lấy theo hệ số 2 ở trên. Hệ số riêng từng tuyến đúng hơn nhưng cần lịch sử chạy của chính
doanh nghiệp nên chưa đưa vào ứng dụng.

Nhóm cũng thử phân loại đoạn đường kẹt ở TP.HCM (33.441 dòng, nhãn LOS): F1 0,60, trong khi luôn đoán kẹt đã được 0,56, nên không
đưa vào ứng dụng.

## Giới hạn

- ILS là phương pháp gần đúng, không chứng minh được tối ưu toàn cục.
- Chưa có đơn hàng thật của doanh nghiệp Việt Nam.
- Hệ số 2 đo ở Ấn Độ, chưa kiểm chứng cho TP.HCM, và là trung vị nên chỉ đủ cho khoảng một nửa số chặng.
- Phép thử đường chậm cho mọi đoạn đường chậm như nhau, nặng hơn thực tế.
