"""使用 Qt 离屏界面点击真实图片，测试时不启动输入线程。"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from ally.config import initial, read_config
from ally.layout import MOUSE_BUTTONS, summary
from ally.main_window import MainWindow
from ally.widgets import STYLE

ROOT = Path(__file__).resolve().parents[1]


def click_key(canvas, key):
    QTest.mouseClick(canvas, Qt.LeftButton, pos=canvas.rect_for(key).center().toPoint())


def press(dialog, text):
    next(b for b in dialog.findChildren(QPushButton) if b.text() == text).click()


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "试验.json"
        self.window = MainWindow(ROOT, self.path, initial(), Mock(status=("全局", None, "", False)))
        self.window.resize(940, 580)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.window.close)

    def test_relative_hit(self):
        w = self.window
        w.edit.click()
        for index in (0, 1):
            w.image_type.setCurrentIndex(index)
            canvas = w.stack.currentWidget()
            for size in ((720, 405), (1280, 960), (1480, 440)):
                w.resize(*size)
                self.app.processEvents()
                for key in canvas.regions:
                    self.assertEqual(canvas.hit(canvas.rect_for(key).center()), key)
                self.assertEqual(canvas.hit(QPoint(1, 1)), "")

    def test_drag_resize_persist(self):
        w = self.window
        w.edit.click()
        for index, key in ((0, "左摇杆"), (1, "W")):
            w.image_type.setCurrentIndex(index)
            self.app.processEvents()
            canvas = w.stack.currentWidget()
            rect = canvas.rect_for(key)
            for pos, delta in [(rect.center(), QPoint(6, 4)), (rect.bottomRight(), QPoint(11, 8))]:
                start = (
                    pos.toPoint()
                    if pos == rect.center()
                    else canvas.rect_for(key).bottomRight().toPoint()
                )
                QTest.mousePress(canvas, Qt.LeftButton, pos=start)
                QTest.mouseMove(canvas, start + delta)
                QTest.mouseRelease(canvas, Qt.LeftButton, pos=start + delta)
            after = canvas.rect_for(key)
            self.assertAlmostEqual(after.left(), rect.left() + 6)
            self.assertAlmostEqual(after.height(), rect.height() + 8)
            self.assertAlmostEqual(after.width(), rect.width() + 11)
            loaded = read_config(self.path)
            self.assertEqual(loaded["regions"][canvas.kind][key], list(canvas.regions[key]))
            QTest.keyClick(canvas, Qt.Key_Left)
            self.assertLess(canvas.rect_for(key).x(), after.x())
        w.edit.click()
        self.assertIs(w.stack.currentWidget(), w.pad)

    def modal(self, action):
        def run():
            dialog = self.app.activeModalWidget()
            QTimer.singleShot(800, dialog.reject)
            action(dialog)

        QTimer.singleShot(10, run)

    def test_bind_from_picture(self):
        w = self.window
        self.modal(lambda dialog: click_key(dialog.canvas, "空格"))
        click_key(w.pad, "A")
        self.assertEqual(w.current["bindings"]["A"], "空格")
        self.modal(lambda dialog: press(dialog, "WASD"))
        click_key(w.pad, "左摇杆")
        self.assertEqual(summary(w.current, "左摇杆"), "WASD")
        self.modal(lambda dialog: press(dialog, "键盘方向键"))
        w.extra["右十字键"].click()
        self.assertEqual(w.current["bindings"]["A"], "↓")

        def customize(dialog):
            self.modal(lambda kb: press(kb, "F4"))
            dialog.buttons[2].click()
            press(dialog, "应用自定义")

        self.modal(customize)
        click_key(w.pad, "右摇杆")
        self.assertEqual(read_config(self.path)["profiles"][0]["bindings"]["右摇杆左"], "F4")

    def test_auxiliary_binding(self):
        w = self.window
        self.modal(lambda dialog: click_key(dialog.canvas, "Tab"))
        click_key(w.pad, "M1")
        self.assertIn("M1", w.pad.unavailable)

        def connect(dialog):
            dialog.source.setCurrentText("F14")
            click_key(dialog.canvas, "Enter")

        self.modal(connect)
        click_key(w.pad, "M1")
        self.assertNotIn("M1", w.pad.unavailable)
        self.assertEqual(read_config(self.path)["sources"], {"M1": "F14"})

    def test_mouse_button_bindings(self):
        w = self.window
        for button, output in zip(("A", "B", "X"), MOUSE_BUTTONS, strict=True):
            self.modal(lambda dialog, output=output: press(dialog, output))
            click_key(w.pad, button)
            self.assertEqual(w.current["bindings"][button], output)
        loaded = read_config(self.path)
        self.assertEqual(
            loaded["profiles"][0]["bindings"],
            {"A": "鼠标左键", "B": "鼠标中键", "X": "鼠标右键"},
        )

    def test_application_creation(self):
        w = self.window

        def choose_scope(dialog):
            self.modal(choose_app)
            press(dialog, "指定应用程序")

        def choose_app(dialog):
            dialog.items.setCurrentRow(0)
            press(dialog, "选择")

        with (
            patch("ally.dialogs.windows.applications", return_value=[("abc.exe", "应用", 22)]),
            patch.object(w, "name_input", return_value="专属"),
        ):
            self.modal(choose_scope)
            w.create()
        self.assertEqual(w.current["path"], "abc.exe")
        self.assertEqual(w.effective.text(), "全局")
        self.assertEqual(read_config(self.path)["profiles"][0]["name"], "专属")
