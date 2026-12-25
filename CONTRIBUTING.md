# Hướng dẫn đóng góp

## Chuẩn bị môi trường
```bat
tools\setup_env.bat              :: môi trường chạy ứng dụng
pip install -r requirements-dev.txt
pre-commit install               :: tự kiểm tra mã mỗi lần commit
```

## Quy trình làm việc
1. Tạo nhánh từ `main`: `feature/<ten-ngan>`, `fix/<ten-ngan>` hoặc `docs/<ten-ngan>`.
2. Commit nhỏ, mỗi commit một ý. Tiêu đề theo [Conventional Commits](https://www.conventionalcommits.org/vi/):
   `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`, `refactor: ...`.
3. Mở pull request vào `main`. CI phải xanh và có ít nhất một thành viên khác duyệt trước khi gộp.
4. Thay đổi người dùng nhìn thấy được thì ghi vào `CHANGELOG.md`.

## Trước khi mở pull request
```bat
ruff check smartlog tests tools main.py
python -m pytest --cov
```
- Sửa lõi tối ưu (`ils.py`, `solver.py`, `solution.py`, `matrix.py`): chạy thêm `python tools\chay_solomon.py --time 30 c101 r101 rc101`
  và kiểm tra số liệu Bảng 7.8 không đổi (`tests/test_ils.py` khóa 2 xe, 82,15 km trên bộ gốc).
- Sửa giao diện: chụp màn hình các trang ở 1366×768 và 1920×1080.

## Quy ước mã
- Python 3.10+, dòng tối đa 120 ký tự, chú thích và thông báo cho người dùng bằng tiếng Việt có dấu.
- Không gọi mạng trong luồng giao diện; tác vụ dài chạy bằng `Worker` (QThreadPool).
- Không bắt lỗi rồi bỏ qua im lặng: ghi vào nhật ký bằng `logging.getLogger(__name__)`.
- Mã trong `smartlog/vendor/` là mã gốc của thành viên: chỉ sửa khi có lỗi và ghi rõ trong commit.
