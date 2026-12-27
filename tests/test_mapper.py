"""不向操作系统注入事件。验证配置、XInput 解码、输出结构和前台切换。"""

from collections import Counter
import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ally import windows as win
from ally.config import choose, initial, profile, read_config, save_config, validate
from ally.engine import Engine
from ally.layout import ARROWS, KEYS, MOUSE_BUTTONS, OUTPUTS, assign, summary
from ally.runtime import Runtime


class ConfigTests(unittest.TestCase):
    def test_scope_order_and_roundtrip(self):
        data = initial()
        app = profile("游戏", r"D:\游戏\Demo.exe")
        data["profiles"].insert(0, app)
        assign(app, "右十字键", ARROWS)
        self.assertEqual(app["bindings"], dict(Y="↑", A="↓", X="←", B="→"))
        assign(app, "A", "W")
        self.assertIn("下 W", summary(app, "右十字键"))
        self.assertIs(choose(data["profiles"], r"d:\游戏\demo.exe"), app)
        self.assertEqual(choose(data["profiles"], r"C:\游戏\demo.exe")["name"], "全局")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            save_config(path, data)
            self.assertEqual(read_config(path)["profiles"], data["profiles"])
            data["regions"]["pad"]["A"] = [0.9, 0.2, 0.11, 0.02]
            with self.assertRaises(ValueError):
                save_config(path, data)
            self.assertEqual(read_config(path)["profiles"][0], app)

    def test_invalid_config(self):
        data = initial()
        data["sources"] = dict(M1="F13", M2="F13")
        with self.assertRaises(ValueError):
            validate(data)
        data = initial()
        data["profiles"].clear()
        with self.assertRaises(ValueError):
            validate(data)

    def test_mouse_button_bindings(self):
        data = initial()
        app = data["profiles"][0]
        for slot, key in zip(("A", "B", "X"), MOUSE_BUTTONS, strict=True):
            assign(app, slot, key)
        self.assertEqual(
            app["bindings"], {"A": "鼠标左键", "B": "鼠标中键", "X": "鼠标右键"}
        )
        self.assertTrue(set(app["bindings"].values()) <= OUTPUTS)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "mouse.json"
            save_config(path, data)
            self.assertEqual(read_config(path)["profiles"], data["profiles"])
        app["bindings"]["A"] = "鼠标侧键"
        with self.assertRaises(ValueError):
            validate(data)

    def test_auxiliary_cannot_loop(self):
        data = initial()
        data["sources"] = {"M1": "F8"}
        assign(data["profiles"][0], "A", "F8")
        with self.assertRaises(ValueError):
            validate(data)
        with patch.object(win, "key_state", return_value=-32768) as state:
            self.assertEqual(win.auxiliary(data["sources"]), {"M1"})
            state.assert_called_once_with(0x77)

    def test_scans(self):
        self.assertEqual(KEYS, set(win.SCANS))
        self.assertEqual(len(set(win.SCANS.values())), len(KEYS))
        self.assertEqual(OUTPUTS, KEYS | set(MOUSE_BUTTONS))
        self.assertEqual(set(win.MOUSE_FLAGS), set(MOUSE_BUTTONS))
        self.assertEqual(ctypes.sizeof(win.Input), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
        self.assertEqual(ctypes.sizeof(win.State), 16)
        with patch.object(win, "send_one") as fake:
            win.keyboard("↑", True)
            win.keyboard("↑", False)
            win.keyboard("空格", True)
            win.move(-5, 12)
        events = [call.args[0].payload for call in fake.call_args_list]
        self.assertEqual([(e.key.scan, e.key.flags) for e in events[:3]], [(72, 9), (72, 11), (57, 8)])
        self.assertEqual((events[3].mouse.dx, events[3].mouse.dy), (-5, 12))

    def test_mouse_button_output(self):
        with patch.object(win, "send_one") as fake:
            for key in MOUSE_BUTTONS:
                win.output(key, True)
                win.output(key, False)
            win.output("空格", True)
        events = [call.args[0] for call in fake.call_args_list]
        self.assertEqual([event.kind for event in events], [0] * 6 + [1])
        self.assertEqual(
            [event.payload.mouse.flags for event in events[:6]],
            [0x0002, 0x0004, 0x0020, 0x0040, 0x0008, 0x0010],
        )
        self.assertTrue(
            all((event.payload.mouse.dx, event.payload.mouse.dy) == (0, 0) for event in events[:6])
        )
        self.assertEqual((events[6].payload.key.scan, events[6].payload.key.flags), (57, 8))


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.engine = Engine(
            lambda *args: self.events.append(args), lambda *args: self.events.append(args)
        )
        self.p = profile("测试")

    def step(self, **values):
        self.engine.step(self.p, win.Gamepad(**values), set(), 0.01)

    def test_shared_press(self):
        self.p["bindings"] = {"A": "K", "B": "K"}
        for buttons in (0x1000, 0x3000, 0x2000, 0x2000, 0):
            self.step(buttons=buttons)
        self.assertEqual(self.events, [("K", True), ("K", False)])

    def test_directions_and_hysteresis(self):
        assign(self.p, "左摇杆", tuple("WSAD"))
        assign(self.p, "左十字键", ARROWS)
        self.step(lx=-18000, ly=16000, buttons=2)
        self.step(lx=-12000, ly=11500, buttons=2)
        self.assertEqual(self.engine.held, {"A", "W", "↓"})
        self.step(lx=-9500)
        self.assertFalse(self.engine.held)
        self.assertEqual(len(self.events), 6)

    def test_mouse_mode(self):
        assign(self.p, "右摇杆", ARROWS)
        assign(self.p, "右摇杆", "mouse")
        self.step(rx=400, ry=100)
        self.assertFalse(self.events)
        self.step(ry=32767)
        self.assertEqual(self.events, [(0, -12)])
        assign(self.p, "右摇杆", None)
        self.step(rx=32767)
        self.assertEqual(self.events, [(0, -12)])

    def test_mouse_button_bindings(self):
        self.p["bindings"] = {"A": "鼠标左键", "B": "鼠标中键", "X": "鼠标右键", "Y": "鼠标左键"}
        self.step(buttons=0x1000 | 0x2000 | 0x4000 | 0x8000)
        self.assertEqual(self.engine.held, set(MOUSE_BUTTONS))
        self.step(buttons=0x1000)
        self.assertEqual(self.engine.held, {"鼠标左键"})
        self.step(buttons=0x2000)
        self.assertEqual(self.engine.held, {"鼠标中键"})
        self.engine.reset()
        self.assertFalse(self.engine.held)
        self.assertEqual(
            Counter(self.events),
            Counter(
                {
                    ("鼠标左键", True): 1,
                    ("鼠标中键", True): 2,
                    ("鼠标右键", True): 1,
                    ("鼠标左键", False): 1,
                    ("鼠标中键", False): 2,
                    ("鼠标右键", False): 1,
                }
            ),
        )

    def test_trigger_modifiers_and_release(self):
        self.p["bindings"] = {"LT": "左 Shift", "R3": "W", "M1": "空格"}
        self.step(lt=31, buttons=0x80)
        self.step(lt=22, buttons=0x80)
        self.engine.reset()
        self.assertEqual(
            self.events, [("左 Shift", True), ("W", True), ("W", False), ("左 Shift", False)]
        )
        self.engine.step(self.p, None, {"M1"}, 0.01)
        self.assertEqual(self.engine.held, {"空格"})

    def test_runtime_switch_pause_disconnect(self):
        data = initial()
        assign(data["profiles"][0], "A", "W")
        game = profile("游戏", "game.exe")
        assign(game, "A", "K")
        data["profiles"].append(game)
        runtime = Runtime(data)
        runtime.engine = self.engine
        with patch("ally.runtime.win") as fake:
            fake.foreground.return_value = 7
            fake.pid_of.return_value = 100
            fake.application.return_value = (100, "game.exe")
            fake.read_pad.return_value = win.Gamepad(buttons=0x1000)
            fake.auxiliary.return_value = set()
            runtime.poll(1)
            self.assertEqual(runtime.status[0], "游戏")
            fake.pid_of.return_value = 101
            fake.application.return_value = (101, "normal.exe")
            runtime.poll(1.1)
            self.assertEqual(runtime.status[0], "全局")
            runtime.publish(data, True)
            runtime.poll(1.2)
            runtime.publish(data, False)
            runtime.poll(1.3)
            fake.read_pad.return_value = None
            runtime.poll(1.4)
            self.assertIsNone(runtime.index)
        self.assertEqual(
            self.events,
            [("K", True), ("K", False), ("W", True), ("W", False), ("W", True), ("W", False)],
        )
