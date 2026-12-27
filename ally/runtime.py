"""后台线程持有全部输入状态，界面只发布独立配置快照和读取状态。"""

import os
import threading
import time
from copy import deepcopy

from . import windows as win
from .config import choose
from .engine import Engine


class Runtime(threading.Thread):
    def __init__(self, data):
        super().__init__(name="AllyInput", daemon=True)
        self.engine = Engine(win.keyboard, win.move)
        self.stop_event = threading.Event()
        self.publish(data, False)
        self.status = ("", None, "", False)
        self.window = None
        self.path = ""
        self.check_at = self.search_at = 0
        self.index = self.session = None
        self.last = time.monotonic()

    def publish(self, data, paused):
        self.snapshot = (deepcopy(data["profiles"]), data["sources"].copy(), paused)

    def poll(self, now):
        profiles, sources, paused = self.snapshot
        hwnd = win.foreground()
        pid = win.pid_of(hwnd) if hwnd else 0
        # 切窗时立即检查，另每两秒重新核对路径以覆盖进程和句柄复用。
        if self.window != (hwnd, pid) or now >= self.check_at:
            self.window = hwnd, pid
            self.path = win.application(hwnd, pid)[1] if pid else ""
            self.check_at = now + 2
        current = choose(profiles, self.path)
        pad = None
        if self.index is not None:
            pad = win.read_pad(self.index)
            if pad is None:
                self.index = None
                self.search_at = now + 0.5
        elif now >= self.search_at:
            self.search_at = now + 1
            for i in range(4):
                pad = win.read_pad(i)
                if pad is not None:
                    self.index = i
                    break

        blocked = paused or pid in (0, os.getpid()) or not self.path
        session = (pid, self.index, current, sources, blocked)
        if self.session != session:
            self.engine.reset()
            self.session = session
        if not blocked:
            self.engine.step(current, pad, win.auxiliary(sources), now - self.last)
        self.last = now
        self.status = (current["name"], self.index, "", blocked)

    def run(self):
        try:
            while not self.stop_event.is_set():
                try:
                    self.poll(time.monotonic())
                    self.stop_event.wait(0.008 if self.index is not None or self.snapshot[1] else 0.1)
                except Exception as exc:
                    # 拒绝注入或临时失去设备时重复尝试松键，且在界面指示错误。
                    self.session = None
                    self.status = ("", self.index, str(exc), True)
                    try:
                        self.engine.reset()
                    except OSError:
                        pass
                    self.stop_event.wait(0.5)
        finally:
            for _ in range(3):
                try:
                    self.engine.reset()
                    break
                except OSError:
                    time.sleep(0.03)

    def stop(self):
        self.stop_event.set()
        self.join()
