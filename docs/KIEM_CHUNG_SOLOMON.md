# Kiểm chứng bộ giải trên bộ chuẩn quốc tế Solomon

## Mục đích

Dữ liệu của đồ án (10–300 đơn ở TP.HCM) không có lời giải tối ưu đã biết để so sánh. Vì vậy nhóm chạy chính bộ giải
của ứng dụng (`ils.solve_plan`, cùng mô hình) trên bộ chuẩn Solomon (1987). Đây là bộ dữ liệu được dùng nhiều nhất để so
sánh các thuật toán định tuyến có khung giờ, và có bảng kết quả tốt nhất đã công bố (best known solution, BKS) do SINTEF
tổng hợp.

## Cách làm

- 56 bài, mỗi bài có 1 kho và 100 khách hàng. C: khách tập trung thành cụm; R: khách rải ngẫu nhiên; RC: trộn hai kiểu.
  Nhóm 1: khung giờ hẹp, xe nhỏ; nhóm 2: khung giờ rộng, xe lớn.
- 12 bài (hai bài đầu của mỗi nhóm) nằm ở phần hiệu chỉnh, dùng khi chọn thuật toán. 44 bài còn lại chỉ dùng để đánh giá.
- Mục tiêu giống bảng SINTEF: (1) ít xe nhất, (2) tổng quãng đường ngắn nhất. Trong mô hình của ứng dụng, điều
  này tương ứng với chi phí cố định mỗi xe F rất lớn so với chi phí quãng đường.
- Khoảng cách Euclid, thời gian di chuyển bằng khoảng cách. Thời gian được làm tròn LÊN khi đưa vào bộ giải, nên mọi
  phương án tìm được đều khả thi với thời gian thực.
- Sau khi giải, quãng đường và tính khả thi (tải trọng, khung giờ, giờ về kho, đủ khách) được tính lại bằng số
  thực, độc lập với bộ giải (`solomon.check`).
- 60 giây mỗi bài, máy 2 nhân.

## Kết quả trên 44 bài đánh giá

| Nhóm | Số bài | ILS: bài bằng số xe BKS | ILS: quãng đường dài hơn | OR-Tools: bài bằng số xe BKS | OR-Tools: quãng đường dài hơn |
|---|---|---|---|---|---|
| C1 | 7 | 7 | 0,00% | 7 | 2,66% |
| C2 | 6 | 6 | 0,00% | 6 | 0,86% |
| R1 | 10 | 9 | 0,99% | 0 | – |
| R2 | 9 | 9 | 1,03% | 5 | 6,67% |
| RC1 | 6 | 4 | 0,01% | 0 | – |
| RC2 | 6 | 6 | 0,43% | 6 | 6,65% |
| **Tổng** | **44** | **41** | **0,51%** | **24** | **4,04%** |

OR-Tools chạy SAVINGS + Guided Local Search. Phần trăm quãng đường chỉ tính trên các bài đạt đúng số xe BKS, vì thêm xe thì
quãng đường ngắn hơn và không so trực tiếp được. Số liệu từng bài: `data/benchmark/solomon/ket_qua_44_bai.csv`.

- Cả 44 bài đều khả thi khi kiểm tra lại bằng số thực.
- ILS đạt đúng số xe BKS ở 41 bài. Ba bài còn lại (R103, RC105, RC106) thừa một xe.
- Trên đúng 24 bài mà cả hai cùng đạt, quãng đường của ILS dài hơn BKS trung bình 0,2%, của OR-Tools là 4,0%.

## 12 bài đi kèm trong kho mã

Chạy lại bằng `python tools/chay_solomon.py --time 60` (khoảng 12 phút), kết quả ghi vào
`data/benchmark/solomon/ket_qua_solomon.csv`:

| Bài | Số xe | BKS số xe | Quãng đường | BKS quãng đường | Chênh quãng đường |
|---|---|---|---|---|---|
| C101 | 10 | 10 | 828,94 | 828,94 | 0,00% |
| C102 | 10 | 10 | 828,94 | 828,94 | 0,00% |
| C201 | 3 | 3 | 591,56 | 591,56 | 0,00% |
| C202 | 3 | 3 | 591,56 | 591,56 | 0,00% |
| R101 | 19 | 19 | 1650,80 | 1650,80 | 0,00% |
| R102 | 17 | 17 | 1486,12 | 1486,12 | 0,00% |
| R201 | 4 | 4 | 1252,37 | 1252,37 | 0,00% |
| R202 | 3 | 3 | 1191,70 | 1191,70 | 0,00% |
| RC101 | 14 | 14 | 1696,95 | 1696,95 | 0,00% |
| RC102 | 13 | 12 | 1477,54 | 1554,75 | (thêm 1 xe) |
| RC201 | 4 | 4 | 1413,52 | 1406,94 | +0,47% |
| RC202 | 3 | 3 | 1367,00 | 1365,65 | +0,10% |

12/12 bài khả thi, 11 bài đúng số xe BKS. Bộ giải dừng theo thời gian nên máy khác có thể cho kết quả lệch nhẹ.

## Nhận xét

- Điểm yếu còn lại là giảm nốt một xe ở vài bài khung giờ hẹp (nhóm R1, RC1).
- ILS là phương pháp gần đúng: bằng BKS ở nhiều bài không có nghĩa là chứng minh được tối ưu.
- Phiên bản 1.1.0 dùng OR-Tools chỉ đúng số xe ở 7/12 bài trên; đây là một lý do nhóm đổi bộ giải
  (xem [SO_SANH_THUAT_TOAN.md](SO_SANH_THUAT_TOAN.md)).

## Nguồn

- Bài toán và kết quả tốt nhất: SINTEF, "VRPTW – 100 customers", https://www.sintef.no/projectweb/top/vrptw/100-customers/
- Tệp bài toán chuyển từ bản JSON của bộ Solomon: https://github.com/CervEdin/solomon-vrptw-benchmarks
- Solomon, M. M. (1987). Algorithms for the vehicle routing and scheduling problems with time window constraints.
  Operations Research, 35(2), 254–265.
