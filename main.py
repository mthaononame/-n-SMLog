# -*- coding: utf-8 -*-
"""Smart Logistics App - điểm khởi động ứng dụng Windows (PyQt5)."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _fix_qt_plugin_path():
    """Qt5 không tìm được plugin "windows" khi đường dẫn có dấu tiếng Việt (ví dụ 'A:\\đồ án smartlog').
    Chỉ rõ thư mục plugin và, nếu đường dẫn có ký tự ngoài ASCII, dùng dạng đường dẫn ngắn 8.3 của Windows."""
    import os
    try:
        import PyQt5
    except ImportError:
        return
    base = Path(PyQt5.__file__).resolve().parent / "Qt5"
    plugins, binp = base / "plugins", base / "bin"
    if not plugins.is_dir():
        return

    def short(p: Path) -> str:
        s = str(p)
        if sys.platform.startswith("win") and not s.isascii():
            try:
                import ctypes
                buf = ctypes.create_unicode_buffer(1024)
                if ctypes.windll.kernel32.GetShortPathNameW(s, buf, 1024):
                    return buf.value
            except Exception:  # noqa: BLE001
                pass
        return s
    os.environ["QT_PLUGIN_PATH"] = short(plugins)
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = short(plugins / "platforms")
    # QtWebEngine (chỉ dùng cho nền Google Maps; bản đồ OpenStreetMap vẽ thẳng bằng Qt): chỉ rõ tiến trình phụ và tài
    # nguyên. Nếu không có, hoặc đường dẫn có dấu mà Windows không cấp được tên ngắn, tắt khung web để Qt không dừng app.
    proc = binp / ("QtWebEngineProcess.exe" if sys.platform.startswith("win") else "QtWebEngineProcess")
    if not proc.is_file():
        proc = base / "libexec" / "QtWebEngineProcess"
    if proc.is_file() and short(proc).isascii():
        os.environ["QTWEBENGINEPROCESS_PATH"] = short(proc)
        if (base / "resources").is_dir():
            os.environ["QTWEBENGINE_RESOURCES_PATH"] = short(base / "resources")
        loc = base / "translations" / "qtwebengine_locales"
        if loc.is_dir():
            os.environ["QTWEBENGINE_LOCALES_PATH"] = short(loc)
    elif sys.platform.startswith("win"):
        os.environ["SMARTLOG_NO_WEB"] = "1"
    if sys.platform.startswith("win") and binp.is_dir():
        try:
            os.add_dll_directory(str(binp))
        except Exception:  # noqa: BLE001
            pass
        os.environ["PATH"] = str(binp) + os.pathsep + os.environ.get("PATH", "")


def _relaunch_in_app_env():
    """Khi app bị chạy bằng một Python khác (ví dụ .venv cũ trong thư mục có dấu tiếng Việt, nơi Qt không chạy
    được), chạy lại bằng Python của môi trường ứng dụng ghi trong tools/venv_python.txt."""
    import os
    import subprocess
    if not sys.platform.startswith("win") or os.environ.get("SMARTLOG_RELAUNCHED"):
        return
    here = Path(__file__).resolve().parent
    try:
        target = Path((here / "tools" / "venv_python.txt").read_text(encoding="utf-8").strip())
    except OSError:
        return
    if not target.is_file():
        return
    cur = Path(sys.executable)
    try:
        if cur.resolve().parent == target.resolve().parent:
            return
    except OSError:
        pass
    bad = not str(cur).isascii()
    if not bad:
        try:
            import PyQt5.QtWebEngineWidgets  # noqa: F401
        except Exception:  # noqa: BLE001
            bad = True
    if not bad:
        return
    exe = target
    if cur.name.lower() == "pythonw.exe" and target.with_name("pythonw.exe").is_file():
        exe = target.with_name("pythonw.exe")
    env = dict(os.environ, SMARTLOG_RELAUNCHED="1")
    for k in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QTWEBENGINEPROCESS_PATH", "PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    sys.exit(subprocess.call([str(exe), str(here / "main.py")] + sys.argv[1:], env=env, cwd=str(here)))


def main():
    import os
    _relaunch_in_app_env()
    _fix_qt_plugin_path()
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SmartLogistics.App.1")
        except Exception:  # noqa: BLE001
            pass
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    if not os.environ.get("SMARTLOG_NO_WEB"):
        try:  # QtWebEngine phải được import trước khi tạo QApplication
            from PyQt5 import QtWebEngineWidgets  # noqa: F401
        except Exception:  # noqa: BLE001
            pass
    from PyQt5.QtCore import QCoreApplication
    if os.environ.get("QT_PLUGIN_PATH"):
        QCoreApplication.addLibraryPath(os.environ["QT_PLUGIN_PATH"])
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    from smartlog import APP_NAME, app_root
    app.setApplicationName(APP_NAME)
    icon = app_root() / "assets" / "app.ico"
    if icon.is_file():
        from PyQt5.QtGui import QIcon
        app.setWindowIcon(QIcon(str(icon)))
    from smartlog.applog import setup_logging
    setup_logging()
    logging.getLogger("smartlog").info("Khởi động %s", APP_NAME)
    _install_error_handler(app)
    from smartlog.ui.main_window import MainWindow
    w = MainWindow()
    w.show()
    code = app.exec_()
    if w.busy:              # đóng cửa sổ khi đang tính dở: thoát ngay, không để tiến trình chạy ngầm tới khi tính xong
        w.settings.sync()
        logging.shutdown()
        os._exit(code)
    sys.exit(code)


def _install_error_handler(app):
    """Lỗi không lường trước: ghi vào smartlogistics_error.log và báo cho người dùng thay vì đóng ứng dụng."""
    import traceback
    from PyQt5.QtWidgets import QMessageBox
    from smartlog import app_root
    log = app_root() / "smartlogistics_error.log"

    def hook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        logging.getLogger("smartlog").critical("Lỗi không lường trước\n%s", text)
        try:
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass
        QMessageBox.critical(None, "Smart Logistics App", f"Đã xảy ra lỗi:\n{value}\n\nChi tiết ghi tại {log}")
    sys.excepthook = hook


if __name__ == "__main__":
    main()
