# -*- coding: utf-8 -*-
"""Kiểm thử giao diện bằng cách bấm ngẫu nhiên: mỗi bước chọn một nút, mục menu, ô chọn, danh sách hoặc trang đang hiện
rồi bấm như người dùng, kể cả khi ứng dụng đang tính. Mọi lỗi chưa được xử lý đều được ghi lại kèm các bước ngay trước đó.

Không gọi mạng, không mở trình duyệt; tệp chỉ ghi vào thư mục tạm. Hộp chọn thư mục trả về ngẫu nhiên một bộ đúng,
một bộ có lỗi hoặc thư mục trống.

    python tests/ui_bam_ngau_nhien.py [số giây] [số khởi đầu]      (đặt QT_QPA_PLATFORM=offscreen nếu không có màn hình)
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SMARTLOG_NO_WEB", "1")

from PyQt5.QtCore import QTimer  # noqa: E402
from PyQt5.QtWidgets import (  # noqa: E402
    QAbstractButton, QAction, QApplication, QComboBox, QDialog, QFileDialog, QInputDialog, QListWidget, QMenu,
    QMessageBox, QTabWidget)

FOLDERS = [DATA / "du_lieu_goc", DATA / "scenarios" / "S01", DATA / "scenarios" / "S05", DATA / "kiem_thu" / "E02",
           DATA / "kiem_thu" / "E08", DATA / "kiem_thu" / "E15", None]


def main(seconds: float = 60.0, seed: int = 1) -> int:
    rnd = random.Random(seed)
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    tmp = Path(tempfile.mkdtemp())
    steps, errors = [], {}

    def hook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb)[-3:])
        errors.setdefault(text, list(steps[-4:]))
    sys.excepthook = hook

    # ---- thay những gì chạm ra ngoài ứng dụng
    def pick_folder(*_a, **_k):
        src, dst = rnd.choice(FOLDERS), tmp / f"bo_{rnd.randrange(10 ** 9)}"
        if src is None:
            dst.mkdir()
        else:
            shutil.copytree(src, dst)
        return rnd.choice([str(dst), ""])

    def pick_file(*args, **_k):
        excel = any("Excel" in str(a) for a in args)
        path = DATA / "mau_excel" / "Data_SmartLogistics.xlsx" if excel else DATA / "du_lieu_goc" / "travel_matrix.csv"
        return rnd.choice([(str(path), ""), ("", "")])

    def nested(answer):
        """Hộp thoại thật có vòng lặp sự kiện riêng, nên hộp thay thế cũng vậy."""
        def show(*_a, **_k):
            d = QDialog(window)
            QTimer.singleShot(rnd.randrange(50, 400), d.accept)
            real_exec(d)
            return answer() if callable(answer) else answer
        return show

    def message_box(box):
        buttons = box.buttons()
        box.picked = rnd.choice(buttons) if buttons else None
        return 0
    real_exec = QDialog.exec_
    QFileDialog.getExistingDirectory = staticmethod(pick_folder)
    QFileDialog.getOpenFileName = staticmethod(pick_file)
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(tmp / f"luu_{rnd.randrange(10 ** 9)}.csv"), ""))
    QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
    for name in ("critical", "warning", "information", "about"):
        setattr(QMessageBox, name, staticmethod(nested(QMessageBox.Ok)))
    QMessageBox.question = staticmethod(nested(lambda: rnd.choice([QMessageBox.Yes, QMessageBox.No])))
    QMessageBox.exec_ = message_box
    QMessageBox.clickedButton = lambda box: getattr(box, "picked", None)
    QMenu.exec_ = lambda *_a: None
    webbrowser.open = lambda *_a, **_k: True
    subprocess.Popen = lambda *_a, **_k: None
    if hasattr(os, "startfile"):
        os.startfile = lambda *_a, **_k: None

    from smartlog import matrix as mxmod
    from smartlog.directions import RouteGeo
    from smartlog.ui import results_map
    from smartlog.ui.main_window import MainWindow

    def no_network(*_a, **_k):
        time.sleep(rnd.random() * 0.3)
        raise ConnectionError("kiểm thử không gọi mạng")

    def fake_routes(ds, sol, *_a, **_k):
        time.sleep(rnd.random() * 0.3)
        return {r.vehicle: RouteGeo(r.vehicle, "osrm", [ds.coords(s.loc) for s in r.stops], [],
                                    rnd.choice(["", "", "mất mạng"])) for r in sol.routes}
    mxmod.build_osrm, results_map.fetch_all = no_network, fake_routes
    results_map.test_google_key = lambda *_a, **_k: "khóa thử không dùng được"

    window = MainWindow()
    window.resize(1366, 768)
    window.show()
    started, modal = time.time(), [None, 0.0]

    def choices():
        out = [("nút", x) for x in window.findChildren(QAbstractButton) if x.isVisible() and x.isEnabled()]
        out += [("ô chọn", x) for x in window.findChildren(QComboBox) if x.isVisible() and x.isEnabled() and x.count()]
        out += [("danh sách", x) for x in window.findChildren(QListWidget) if x.isVisible() and x.count()]
        out += [("thẻ", x) for x in window.findChildren(QTabWidget) if x.isVisible()]
        out += [("menu", x) for x in window.findChildren(QAction) if x.isEnabled() and x.text() and not x.menu()]
        return out + [("trang", i) for i in range(window.stack.count())] * 2

    def step():
        if time.time() - started > seconds:
            app.quit()
            return
        QTimer.singleShot(rnd.randrange(5, 140), step)      # hẹn trước để bước sau vẫn chạy khi đang mở hộp thoại
        box = QApplication.activeModalWidget()
        if box is not None:
            if modal[0] is not box:
                modal[:] = [box, time.time()]
            elif time.time() - modal[1] > 1.0:
                inside = [b for b in box.findChildren(QAbstractButton) if b.isVisible() and b.isEnabled()]
                rnd.choice(inside).click() if inside and rnd.random() < 0.5 else box.close()
            return
        window.settings.setValue("time_limit", 1)
        window.ck_tl_auto.setChecked(False)                 # mỗi lần lập kế hoạch chỉ tính 1 giây
        kind, x = rnd.choice(choices())
        text = x.currentText() if isinstance(x, QComboBox) else x.text() if hasattr(x, "text") else str(x)[:20]
        if "Thoát" in text:
            return
        steps.append(f"{kind}: {text}")
        if kind == "nút":
            x.click()
        elif kind == "menu":
            x.trigger()
        elif kind == "trang":
            window.tabs.setCurrentIndex(x)
        elif kind == "ô chọn":
            i = rnd.randrange(x.count())
            x.setCurrentIndex(i)
            x.activated.emit(i)
        else:
            (x.setCurrentRow if kind == "danh sách" else x.setCurrentIndex)(rnd.randrange(x.count()))

    QTimer.singleShot(300, step)
    app.exec_()
    print(f"Bấm ngẫu nhiên {len(steps)} bước trong {seconds:.0f} giây (số khởi đầu {seed}): {len(errors)} lỗi")
    for text, before in errors.items():
        print("- Các bước ngay trước:", " | ".join(before))
        print(text)
    shutil.rmtree(tmp, ignore_errors=True)
    sys.stdout.flush()
    os._exit(1 if errors else 0)


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 60.0, int(sys.argv[2]) if len(sys.argv) > 2 else 1)
