# -*- coding: utf-8 -*-
"""Kiểm thử giao diện với bộ dữ liệu kiểm thử mở rộng (data/kiem_thu): mở từng bộ trong cửa sổ chính như người dùng
chọn "Chọn dữ liệu khác", ghi lại thông báo hiện ra, kiểm tra ứng dụng không bị sập và nút Lập kế hoạch chỉ bật khi
dữ liệu không có lỗi. Với tệp lưu bằng Excel vùng Việt Nam, giả lập người dùng bấm "Chuyển về định dạng chuẩn".

    xvfb-run python tests/ui_kiem_thu.py      (hoặc đặt QT_QPA_PLATFORM=offscreen)
"""
import csv
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication, QMessageBox  # noqa: E402


def main():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    from PyQt5 import QtWebEngineWidgets  # noqa: F401
    app = QApplication(sys.argv)
    from smartlog import validation as valmod
    from smartlog.testgen import generate
    from smartlog.ui.main_window import MainWindow

    shown = []
    QMessageBox.critical = staticmethod(lambda *a, **k: shown.append(("critical", a[2] if len(a) > 2 else "")))
    QMessageBox.warning = staticmethod(lambda *a, **k: shown.append(("warning", a[2] if len(a) > 2 else "")))
    QMessageBox.information = staticmethod(lambda *a, **k: shown.append(("info", a[2] if len(a) > 2 else "")))

    def fake_exec(box):  # hộp thoại có nút "Chuyển về định dạng chuẩn": bấm nút đó
        shown.append(("hoi", box.text()))
        for b in box.buttons():
            if b.text().startswith("Chuyển"):
                box._clicked = b
        return 0
    QMessageBox.exec_ = fake_exec
    QMessageBox.clickedButton = lambda box: getattr(box, "_clicked", None)

    tmp = Path(tempfile.mkdtemp())
    specs = generate(tmp)
    w = MainWindow()
    w.resize(1366, 768)
    w.show()
    rows, fails = [], 0
    for s in specs:
        shown.clear()
        folder = tmp / s.id
        err = None
        try:
            w.load_folder(folder, s.id, s.title)
            for _ in range(10):
                app.processEvents()
                time.sleep(0.01)
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
        loaded = w.ds is not None and str(w.ds.folder) == str(folder)
        n_err = valmod.counts(w.issues)["ERROR"] if loaded else None
        can_solve = w.wf_btn["solve"].isEnabled() if loaded else False
        ok = err is None and (not loaded or can_solve == (n_err == 0))
        if s.id in ("E15", "E16"):   # sau khi chuyển định dạng phải đọc được và hết lỗi
            ok = ok and loaded and n_err == 0
        if s.expect_error_codes and s.id not in ("E15", "E16"):
            ok = ok and not can_solve
        fails += not ok
        msg = " | ".join(f"{k}: {t.splitlines()[0][:90]}" for k, t in shown)
        rows.append({"ma": s.id, "doc_duoc": loaded, "loi": n_err, "nut_lap_ke_hoach": can_solve,
                     "thong_bao": msg, "sap": err or "", "ket_qua": "ĐẠT" if ok else "KHÔNG ĐẠT"})
        print(f"{s.id:4s} {'ĐẠT' if ok else 'KHÔNG ĐẠT':9s} đọc={loaded} lỗi={n_err} nút={can_solve} {msg[:110]} {err or ''}",
              flush=True)
    # thông báo nối nhau dồn dập (nhiều tác vụ xong liên tiếp): không được làm sập ứng dụng
    for k in range(40):
        w.toast(f"Thông báo thử {k}", "info")
        for _ in range(k % 7):
            app.processEvents()
            time.sleep(0.03)
    for _ in range(200):
        app.processEvents()
        time.sleep(0.02)
    rows.append({"ma": "TOAST", "doc_duoc": "", "loi": "", "nut_lap_ke_hoach": "",
                 "thong_bao": "40 thông báo liên tiếp", "sap": "", "ket_qua": "ĐẠT"})
    print("TOAST ĐẠT      40 thông báo liên tiếp không làm sập ứng dụng", flush=True)
    out = ROOT / "data" / "kiem_thu" / "ket_qua_giao_dien.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nGiao diện: ĐẠT {len(rows) - fails}/{len(rows)} bộ dữ liệu. Kết quả: {out}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
