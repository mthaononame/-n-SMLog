# Kiểm chứng bộ giải trên bộ chuẩn quốc tế Solomon

## Mục đích

Dữ liệu của đồ án (10–300 đơn ở TP.HCM) không có lời giải tối ưu đã biết để so sánh. Vì vậy nhóm chạy chính bộ giải
của ứng dụng (`solver.solve_ortools`, cùng mô hình, cùng cấu hình) trên bộ chuẩn Solomon (1987). Đây là bộ dữ liệu
được dùng nhiều nhất để so sánh các thuật toán định tuyến có khung giờ, và có bảng kết quả tốt nhất đã công bố
(best known solution, BKS) do SINTEF tổng hợp.

## Cách làm

- 12 bài, hai bài đầu của mỗi nhóm C1, C2, R1, R2, RC1, RC2. Mỗi bài có 1 kho và 100 khách hàng.
  C: khách tập trung thành cụm; R: khách rải ngẫu nhiên; RC: trộn hai kiểu. Nhóm 1: khung giờ hẹp, xe nhỏ;
  nhóm 2: khung giờ rộng, xe lớn.
- Mục tiêu giống bảng SINTEF: (1) ít xe nhất, (2) tổng quãng đường ngắn nhất. Trong mô hình của ứng dụng, điều
  này tương ứng với chi phí cố định mỗi xe F rất lớn so với chi phí quãng đường.
- Khoảng cách Euclid, thời gian di chuyển bằng khoảng cách. Thời gian được làm tròn LÊN khi đưa vào bộ giải, nên mọi
  phương án tìm được đều khả thi với thời gian thực.
- Sau khi giải, quãng đường và tính khả thi (tải trọng, khung giờ, giờ về kho, đủ khách) được tính lại bằng số
  thực, độc lập với bộ giải (`solomon.check`).
- 60 giây mỗi bài, máy 2 nhân. Lệnh: `python tools/chay_solomon.py --time 60`.

## Kết quả

| Bài | Số xe | BKS số xe | Quãng đường | BKS quãng đường | Chênh quãng đường |
|---|---|---|---|---|---|
| C101 | 10 | 10 | 828,94 | 828,94 | 0,00% |
| C102 | 10 | 10 | 828,94 | 828,94 | 0,00% |
| C201 | 3 | 3 | 591,56 | 591,56 | 0,00% |
| C202 | 3 | 3 | 591,56 | 591,56 | 0,00% |
| R101 | 19 | 19 | 1653,53 | 1650,80 | +0,17% |
| R102 | 18 | 17 | 1479,67 | 1486,12 | (thêm 1 xe) |
| R201 | 4 | 4 | 1254,57 | 1252,37 | +0,18% |
| R202 | 4 | 3 | 1115,26 | 1191,70 | (thêm 1 xe) |
| RC101 | 16 | 14 | 1669,37 | 1696,95 | (thêm 2 xe) |
| RC102 | 15 | 12 | 1509,89 | 1554,75 | (thêm 3 xe) |
| RC201 | 4 | 4 | 1443,75 | 1406,94 | +2,62% |
| RC202 | 4 | 3 | 1209,76 | 1365,65 | (thêm 1 xe) |

Số liệu đầy đủ: `data/benchmark/solomon/ket_qua_solomon.csv`.

## Nhận xét

- 12/12 bài khả thi khi kiểm tra lại bằng số thực.
- 7/12 bài dùng đúng số xe của BKS. Ở 7 bài này, quãng đường chênh trung bình 0,42%. Bốn bài nhóm C trùng
  đúng BKS.
- 5 bài còn lại dùng thêm 1–3 xe (chủ yếu nhóm RC1, khung giờ hẹp). Quãng đường ở các bài này ngắn hơn BKS vì có
  thêm xe, nên không so sánh trực tiếp được.
- Như vậy bộ giải cho quãng đường rất sát kết quả tốt nhất thế giới. Điểm yếu là giảm số xe khi khung giờ hẹp:
  Guided Local Search của OR-Tools chỉ cải thiện chi phí cung đường, không có bước chuyên ép bớt xe như các thuật
  toán chuyên biệt (ví dụ HGS của Vidal) đạt BKS với nhiều thời gian chạy hơn.
- Với dữ liệu của đồ án, số xe tìm được bằng cận dưới K_min ở bộ gốc (2 xe), nên điểm yếu này chưa ảnh hưởng tới
  kết quả trong báo cáo.

## Nguồn

- Bài toán và kết quả tốt nhất: SINTEF, "VRPTW – 100 customers", https://www.sintef.no/projectweb/top/vrptw/100-customers/
- Tệp bài toán chuyển từ bản JSON của bộ Solomon: https://github.com/CervEdin/solomon-vrptw-benchmarks
- Solomon, M. M. (1987). Algorithms for the vehicle routing and scheduling problems with time window constraints.
  Operations Research, 35(2), 254–265.
