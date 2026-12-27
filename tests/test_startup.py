"""使用临时目录启动完整事件循环，不向真实程序输出按键。"""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from ally.config import read_config


class StartupTests(unittest.TestCase):
    def test_start_close(self):
        root = Path(__file__).resolve().parents[1]
        script = """
import main
import sys
from PySide6.QtCore import QTimer
from unittest.mock import patch
from pathlib import Path
main.ROOT = Path(sys.argv[1])
original = main.MainWindow.show
def launch(self):
    original(self)
    QTimer.singleShot(300, self.close)
with patch.object(main.MainWindow, 'show', launch):
    raise SystemExit(main.main())
"""
        with TemporaryDirectory() as folder:
            for image in ("游戏机图.jpg", "键盘图.jpg"):
                shutil.copy(root / image, folder)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            subprocess.run(
                [sys.executable, "-c", script, folder], cwd=root, env=env, check=True, timeout=12
            )
            path = Path(folder) / "config.json"
            self.assertTrue(path.exists())
            self.assertEqual(read_config(path)["profiles"][0]["name"], "全局")
            self.assertFalse((Path(folder) / "mapper.lock").exists())
