# -*- coding: utf-8 -*-
"""Chuẩn bị môi trường .venv cho Smart Logistics App (chạy được nhiều lần, chỉ cài khi cần).
Dùng bởi tác vụ VS Code 'Chuẩn bị môi trường' và có thể chạy tay: py -3 tools/setup_env.py"""
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Qt5 (PyQt5) không nạp được plugin khi đường dẫn có ký tự ngoài ASCII (ví dụ "đồ án").
# Khi thư mục dự án có dấu, đặt môi trường ảo ở %LOCALAPPDATA%\\SmartLogisticsApp\\venv (đường dẫn không dấu).
if str(ROOT).isascii() or not os.environ.get("LOCALAPPDATA"):
    VENV = ROOT / ".venv"
else:
    VENV = Path(os.environ["LOCALAPPDATA"]) / "SmartLogisticsApp" / "venv"
PY = VENV / ("Scripts/python.exe" if sys.platform.startswith("win") else "bin/python")
REQ = ROOT / "requirements.txt"
MARK = VENV / ".requirements.sha256"


def main():
    if sys.version_info < (3, 10):
        sys.exit(f"Cần Python 3.10 - 3.14, đang dùng {sys.version.split()[0]}")
    if not PY.exists():
        print("Tạo môi trường .venv ...", flush=True)
        venv.EnvBuilder(with_pip=True).create(VENV)
    digest = hashlib.sha256(REQ.read_bytes()).hexdigest()
    if MARK.exists() and MARK.read_text().strip() == digest:
        print("Môi trường đã sẵn sàng:", VENV)
        write_pointer()
        return
    print("Cài thư viện (lần đầu mất vài phút, cần Internet) ...", flush=True)
    subprocess.call([str(PY), "-m", "pip", "install", "--upgrade", "pip"])      # không nâng được pip thì vẫn cài tiếp
    if subprocess.call([str(PY), "-m", "pip", "install", "-r", str(REQ)]) != 0:
        if not usable():
            sys.exit("Không cài được thư viện. Kiểm tra kết nối Internet rồi chạy lại.")
        # Đã cài từ trước nhưng danh sách thư viện vừa đổi mà máy không có mạng: vẫn mở app, lần sau có mạng sẽ cập nhật.
        print("Chưa cập nhật được thư viện (cần Internet). Dùng tạm bộ đã cài trên máy.")
        write_pointer()
        return
    MARK.write_text(digest)
    write_pointer()
    print("Đã cài xong thư viện.")


def usable():
    """Môi trường đã cài có đủ thư viện để mở app và lập kế hoạch không (PyVRP hoặc OR-Tools)."""
    code = ("import PyQt5.QtWidgets, numpy, pandas, requests, folium, openpyxl\n"
            "try:\n    import pyvrp\nexcept ImportError:\n    import ortools")
    return subprocess.call([str(PY), "-c", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def write_pointer():
    (ROOT / "tools" / "venv_python.txt").write_text(str(PY), encoding="utf-8")


if __name__ == "__main__":
    main()
