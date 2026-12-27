"""Ally Mapper 的 Windows 入口。"""

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from ally.config import read_config, save_config
from ally.main_window import MainWindow
from ally.runtime import Runtime
from ally.widgets import STYLE

ROOT = Path(__file__).resolve().parent


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Ally Mapper")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    path = ROOT / "config.json"
    lock = QLockFile(str(ROOT / "mapper.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.warning(None, "无法启动", "请检查程序是否已运行，以及程序目录是否可写。")
        return 1
    try:
        data = read_config(path)
        runtime = Runtime(data)
        window = MainWindow(ROOT, path, data, runtime)
        if not path.exists():
            save_config(path, data)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        QMessageBox.critical(
            None,
            "加载失败",
            f"{exc}\n请检查两张图片和配置文件。\n如配置损坏，可将其改名备份后重启。\n{path}",
        )
        return 1
    runtime.start()
    try:
        window.show()
        return app.exec()
    finally:
        runtime.stop()
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
