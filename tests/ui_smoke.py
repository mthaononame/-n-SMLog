# -*- coding: utf-8 -*-
"""Kiểm thử khói giao diện: mở app, chạy toàn bộ quy trình, chụp màn hình từng tab (chạy được không cần màn hình:
đặt QT_QPA_PLATFORM=offscreen)."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402


def wait(app, w, cond, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.05)
    return False


def main(out_dir, ds_index=0, tl=3):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    from PyQt5 import QtWebEngineWidgets  # noqa: F401
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    from smartlog.ui.main_window import MainWindow
    w = MainWindow()
    w.resize(1500, 920)
    w.show()
    wait(app, w, lambda: False, 0.6)
    w.tabs.setCurrentIndex(5)
    wait(app, w, lambda: False, 0.4)
    w.grab().save(str(out / "empty_results.png"))
    w.tabs.setCurrentIndex(0)
    w.cb_ds.setCurrentIndex(ds_index)
    w._on_dataset_selected(ds_index)
    wait(app, w, lambda: not w.busy, 30)
    w.sp_tl.setValue(tl)
    w.run_solve()
    ok = wait(app, w, lambda: not w.busy and w.solutions, 180)
    assert ok, "Tối ưu không xong"
    for i in range(w.tabs.count()):
        w.tabs.setCurrentIndex(i)
        wait(app, w, lambda: False, 1.5 if i == 6 else 0.3)
        w.grab().save(str(out / f"tab{i + 1}.png"))
    w.tabs.setCurrentIndex(5)
    w.open_vehicle_detail(list(w.solutions.values())[-1].routes[0].vehicle)
    wait(app, w, lambda: False, 0.5)
    w.grab().save(str(out / "tab6_detail.png"))
    w.resize(1366, 768)
    w.tabs.setCurrentIndex(0)
    wait(app, w, lambda: False, 0.5)
    w.grab().save(str(out / "small_tab1.png"))
    w.seg_view.set_index(0)
    w._set_res_view(0)
    w.tabs.setCurrentIndex(5)
    wait(app, w, lambda: False, 1.2)
    w.grab().save(str(out / "small_tab6.png"))
    res = {m: (len(s.routes), len(s.unassigned)) for m, s in w.solutions.items()}
    print("OK", w.ds.name, res)
    w.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "shots", int(sys.argv[2]) if len(sys.argv) > 2 else 0)
