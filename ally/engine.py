"""将 XInput 状态转换为目标按键集合及连续鼠标位移。"""

import math

from .layout import STICKS, members

MASKS = {
    1: "左十字键上",
    2: "左十字键下",
    4: "左十字键左",
    8: "左十字键右",
    0x10: "菜单",
    0x20: "视图",
    0x40: "L3",
    0x80: "R3",
    0x100: "LB",
    0x200: "RB",
    0x1000: "A",
    0x2000: "B",
    0x4000: "X",
    0x8000: "Y",
}
MODIFIERS = {side + " " + key for side in ("左", "右") for key in ("Shift", "Ctrl", "Alt", "Win")}


class Engine:
    def __init__(self, keyboard, move):
        self.keyboard = keyboard
        self.move = move
        self.held = set()
        self.previous = set()
        self.fraction = (0.0, 0.0)

    def sync(self, wanted):
        # 按目标键去重。两个来源共用一个键时，直到最后一个来源松开才抬键。
        for key in sorted(self.held - wanted, key=MODIFIERS.__contains__):
            self.keyboard(key, False)
            self.held.remove(key)
        for key in sorted(wanted - self.held, key=lambda k: k not in MODIFIERS):
            self.keyboard(key, True)
            self.held.add(key)

    def reset(self):
        """释放全部已成功按下的键。某一键失败时仍尝试释放其余键。"""
        self.previous.clear()
        self.fraction = (0.0, 0.0)
        error = None
        for key in sorted(self.held, key=MODIFIERS.__contains__):
            try:
                self.keyboard(key, False)
                self.held.remove(key)
            except OSError as exc:
                error = exc
        if error:
            raise error

    def step(self, profile, pad, auxiliary, seconds):
        active = set(auxiliary)
        dx = dy = 0.0
        if pad is not None:
            active.update(k for mask, k in MASKS.items() if pad.buttons & mask)
            for slot, value in (("LT", pad.lt), ("RT", pad.rt)):
                if value > (20 if slot in self.previous else 30):
                    active.add(slot)
            for stick, (x, y) in zip(STICKS, ((pad.lx, pad.ly), (pad.rx, pad.ry))):
                if stick in profile["mouse"]:
                    radius = math.hypot(x, y)
                    if radius > 8000:
                        speed = 1250 * (min(1, (radius - 8000) / 24767) ** 1.6)
                        dx += speed * x / radius
                        dy -= speed * y / radius
                else:
                    # 按下/松开阈值分离，避免摇杆在边界反复触发。
                    for slot, value in zip(members(stick), (y, -y, -x, x)):
                        if value > (10000 if slot in self.previous else 14500):
                            active.add(slot)
        self.previous = active
        bindings = profile["bindings"]
        self.sync({bindings[s] for s in active if s in bindings})
        dt = min(seconds, 0.04)
        mx = dx * dt + self.fraction[0] if dx else 0
        my = dy * dt + self.fraction[1] if dy else 0
        self.fraction = (mx - int(mx), my - int(my))
        if int(mx) or int(my):
            self.move(int(mx), int(my))
