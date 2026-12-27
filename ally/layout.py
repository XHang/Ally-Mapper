"""两张图的热区都是 (左, 上, 宽, 高)，单位为图片宽高的比例。"""

DIRECTIONS = ("上", "下", "左", "右")
FACE = ("Y", "A", "X", "B")
STICKS = ("左摇杆", "右摇杆")
PADS = ("左十字键", "右十字键")
GROUPS = STICKS + PADS
EXTRAS = ("LB", "LT", "L3", "R3", "RT", "RB")
AUX = ("M1", "M2", "Xbox", "控制中心", "奥创")
BUTTONS = (*FACE, "视图", "菜单", *EXTRAS, *AUX)
AUX_KEYS = [f"F{i}" for i in range(13, 25)] + [f"F{i}" for i in range(1, 13)]

# 右侧菱形的中央空隙用于整组设置，四个外侧按钮可分别点选。
PAD_RECTS = {
    "左摇杆": (0.128, 0.183, 0.066, 0.130),
    "左十字键": (0.186, 0.291, 0.071, 0.142),
    "右摇杆": (0.750, 0.282, 0.065, 0.130),
    "Y": (0.817, 0.126, 0.031, 0.062),
    "A": (0.817, 0.242, 0.031, 0.062),
    "X": (0.789, 0.183, 0.031, 0.062),
    "B": (0.845, 0.183, 0.031, 0.062),
    "右十字键": (0.821, 0.191, 0.023, 0.047),
    "Xbox": (0.202, 0.168, 0.029, 0.067),
    "控制中心": (0.239, 0.144, 0.019, 0.055),
    "视图": (0.239, 0.202, 0.019, 0.056),
    "奥创": (0.742, 0.144, 0.019, 0.055),
    "菜单": (0.742, 0.202, 0.019, 0.056),
    "M1": (0.218, 0.782, 0.057, 0.079),
    "M2": (0.672, 0.767, 0.070, 0.090),
}

# 不等宽的修饰键按所占标准键宽计量，完全独立于原图分辨率。
_ROWS = [
    [*"~1234567890-=", ("Backspace", 2)],
    [("Tab", 1.5), *"QWERTYUIOP[]", ("\\", 1.5)],
    [("Caps Lock", 1.75), *"ASDFGHJKL;'", ("Enter", 2.25)],
    [("左 Shift", 2.25), *"ZXCVBNM,./", ("右 Shift", 2.75)],
    [
        ("左 Ctrl", 1.5),
        "左 Win",
        ("左 Alt", 1.5),
        ("空格", 6),
        ("右 Alt", 1.5),
        "右 Win",
        "Menu",
        ("右 Ctrl", 1.5),
    ],
]


def keyboard_rects():
    result = {}
    for i, row in enumerate(_ROWS):
        total = sum(1 if isinstance(k, str) else k[1] for k in row)
        offset = 0
        for item in row:
            key, width = (item, 1) if isinstance(item, str) else item
            result[key] = (offset / total, i / len(_ROWS), width / total, 1 / len(_ROWS))
            offset += width
    return result


KEY_RECTS = keyboard_rects()
ARROWS = ("↑", "↓", "←", "→")
FUNCTIONS = ("Esc", *(f"F{i}" for i in range(1, 13)))
NAVIGATION = ("Insert", "Delete", "Home", "End", "PgUp", "PgDn", *ARROWS)
KEYS = frozenset((*KEY_RECTS, *FUNCTIONS, *NAVIGATION))
MOUSE_BUTTONS = ("鼠标左键", "鼠标中键", "鼠标右键")
OUTPUTS = KEYS | frozenset(MOUSE_BUTTONS)
DEFAULTS = {"pad": PAD_RECTS, "keyboard": KEY_RECTS}


def members(group):
    """右十字与 ABXY 使用同一组槽位，防止叠加发键。"""
    return FACE if group == "右十字键" else tuple(group + d for d in DIRECTIONS)


SLOTS = frozenset((*BUTTONS, *(k for g in GROUPS for k in members(g))))


def assign(profile, name, value):
    """普通按键用字符串，方向组用四元组、'mouse' 或 None。"""
    bindings = profile["bindings"]
    if name in GROUPS:
        profile["mouse"] = [s for s in profile["mouse"] if s != name]
        if value == "mouse":
            if name not in STICKS:
                raise ValueError("只有摇杆支持鼠标移动")
            profile["mouse"].append(name)
            value = None
        entries = zip(members(name), value or (None,) * 4, strict=True)
    else:
        entries = [(name, value)]
    for slot, key in entries:
        if key:
            bindings[slot] = key
        else:
            bindings.pop(slot, None)


def summary(profile, name):
    keys = profile["bindings"]
    if name in profile["mouse"]:
        return "控制鼠标移动"
    if name not in GROUPS:
        return keys.get(name, "未绑定")
    values = tuple(keys.get(k) for k in members(name))
    if not any(values):
        return "未绑定"
    if values == ARROWS:
        return "键盘方向键"
    if values == tuple("WSAD"):
        return "WASD"
    return "   ".join(d + " " + (k or "—") for d, k in zip(DIRECTIONS, values))
