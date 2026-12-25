# -*- coding: utf-8 -*-
"""Kiểm thử giao diện với bộ dữ liệu kiểm thử mở rộng (data/kiem_thu): mở từng bộ trong cửa sổ chính như người dùng
chọn "Chọn dữ liệu khác", ghi lại thông báo hiện ra, kiểm tra ứng dụng không bị sập và nút Lập kế hoạch chỉ bật khi
dữ liệu không có lỗi. Với tệp lưu bằng Excel vùng Việt Nam, giả lập người dùng bấm "Chuyển về định dạng chuẩn".
Kiểm thử không gọi mạng: các bộ này chưa có quãng đường đã lưu nên bước lấy từ OSRM được thay bằng lỗi mất mạng.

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
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402


def main():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    from PyQt5 import QtWebEngineWidgets  # noqa: F401
    app = QApplication(sys.argv)
    from smartlog import matrix as mxmod
    from smartlog import validation as valmod
    from smartlog.testgen import generate
    from smartlog.ui.main_window import MainWindow

    def no_network(*_a, **_k):
        raise ConnectionError("kiểm thử không gọi mạng")
    mxmod.build_osrm = no_network

    def idle(timeout=60):
        """Xử lý sự kiện cho tới khi không còn tác vụ nền."""
        t0 = time.time()
        for _ in range(10):
            app.processEvents()
            time.sleep(0.01)
        while w.busy and time.time() - t0 < timeout:
            app.processEvents()
            time.sleep(0.01)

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
            idle()
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
        loaded = w.ds is not None and str(w.ds.folder) == str(folder)
        n_err = valmod.counts(w.issues)["ERROR"] if loaded else None
        can_solve = w.wf_btn["solve"].isEnabled() if loaded else False
        ok = err is None and (can_solve == (n_err == 0) if loaded else w.ds is None and bool(w.load_error))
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
    # đang lập kế hoạch thì không đổi được bộ dữ liệu, nếu không kế hoạch sẽ gắn nhầm vào bộ mới
    base = ROOT / "data" / "du_lieu_goc"
    w.load_folder(base, "Dữ liệu gốc", "")
    idle()
    w.run_solve()
    started = w.busy
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(ROOT / "data" / "scenarios" / "S01"))
    w.open_folder()
    w.reload()
    kept = started and str(w.ds.folder) == str(base)
    idle()
    planned = {o for sol in w.solutions.values() for r in sol.routes for o in r.orders}
    ok = kept and bool(planned) and planned <= set(w.ds.order_map)
    fails += not ok
    rows.append({"ma": "DOI_BO", "doc_duoc": "", "loi": "", "nut_lap_ke_hoach": "",
                 "thong_bao": "mở thư mục khác khi đang lập kế hoạch", "sap": "", "ket_qua": "ĐẠT" if ok else "KHÔNG ĐẠT"})
    print(f"DOI_BO {'ĐẠT' if ok else 'KHÔNG ĐẠT'}     mở thư mục khác khi đang lập kế hoạch bị từ chối", flush=True)
    # bộ không đọc được: không còn kế hoạch của bộ trước; sửa tệp rồi bấm Tải lại thì nạp được
    broken = tmp / "gio_sai"
    shutil.copytree(base, broken)
    orders = broken / "orders.csv"
    text = orders.read_text(encoding="utf-8-sig")
    orders.write_text(text.replace("09:00", "9h00", 1), encoding="utf-8-sig")
    w.load_folder(broken, "Giờ sai", "")
    idle()
    ok = w.ds is None and "9h00" in w.load_error and not w.solutions and not w.wf_btn["solve"].isEnabled()
    orders.write_text(text, encoding="utf-8-sig")
    w.reload()
    idle()
    ok = ok and w.ds is not None and not w.load_error and w.wf_btn["solve"].isEnabled()
    fails += not ok
    rows.append({"ma": "TAI_LAI", "doc_duoc": "", "loi": "", "nut_lap_ke_hoach": "",
                 "thong_bao": "sửa tệp lỗi rồi bấm Tải lại", "sap": "", "ket_qua": "ĐẠT" if ok else "KHÔNG ĐẠT"})
    print(f"TAI_LAI {'ĐẠT' if ok else 'KHÔNG ĐẠT'}    sửa tệp lỗi rồi bấm Tải lại thì nạp được", flush=True)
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
    print(f"\nGiao diện: ĐẠT {len(rows) - fails}/{len(rows)} mục. Kết quả: {out}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
