"""Win32 边界。所有带 HANDLE 的接口均声明指针宽度，支持 64 位系统。"""

import ctypes as c
from ctypes import wintypes as w
import os

from .layout import KEY_RECTS

user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
dwm = c.WinDLL("dwmapi", use_last_error=True)
xinput = c.WinDLL("xinput1_4", use_last_error=True)


def api(dll, name, result, *args):
    function = getattr(dll, name)
    function.restype, function.argtypes = result, args
    return function


Callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
foreground = api(user, "GetForegroundWindow", w.HWND)
enum = api(user, "EnumWindows", w.BOOL, Callback, w.LPARAM)
children = api(user, "EnumChildWindows", w.BOOL, w.HWND, Callback, w.LPARAM)
visible = api(user, "IsWindowVisible", w.BOOL, w.HWND)
title = api(user, "GetWindowTextW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
window_pid = api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
attribute = api(dwm, "DwmGetWindowAttribute", c.c_long, w.HWND, w.DWORD, c.c_void_p, w.DWORD)
open_process = api(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
query_image = api(
    kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)
)
close = api(kernel, "CloseHandle", w.BOOL, w.HANDLE)
key_state = api(user, "GetAsyncKeyState", c.c_short, c.c_int)


def pid_of(hwnd):
    pid = w.DWORD()
    window_pid(hwnd, c.byref(pid))
    return pid.value


def executable(pid):
    # PROCESS_QUERY_LIMITED_INFORMATION
    handle = open_process(0x1000, False, pid)
    if not handle:
        return ""
    try:
        size = w.DWORD(32768)
        data = c.create_unicode_buffer(size.value)
        if query_image(handle, 0, data, c.byref(size)):
            return data.value
        return ""
    finally:
        close(handle)


def application(hwnd, pid):
    """部分商店应用的顶层窗口由系统宿主承载，优先识别实际子进程。"""
    path = executable(pid)
    if os.path.basename(path).lower() == "applicationframehost.exe":
        found = []

        @Callback
        def visit(child, _):
            other = pid_of(child)
            if other and other != pid and visible(child):
                target = executable(other)
                if target:
                    found.append((other, target))
                    return False
            return True

        children(hwnd, visit, 0)
        if found:
            return found[0]
    return pid, path


def applications():
    """枚举可见进程，合并同一进程的多个窗口。无权限读取路径的行保留提示。"""
    rows = {}

    @Callback
    def visit(hwnd, _):
        if not visible(hwnd):
            return True
        hidden = w.DWORD()
        if attribute(hwnd, 14, c.byref(hidden), c.sizeof(hidden)) == 0 and hidden.value:
            return True
        pid = pid_of(hwnd)
        if not pid or pid == os.getpid():
            return True
        pid, path = application(hwnd, pid)
        buf = c.create_unicode_buffer(1024)
        title(hwnd, buf, len(buf))
        if pid not in rows or (buf.value and not rows[pid][1]):
            rows[pid] = (path, buf.value, pid)
        return True

    enum(visit, 0)
    return sorted(rows.values(), key=lambda r: (not r[1], os.path.basename(r[0]).casefold()))


class Gamepad(c.Structure):
    _fields_ = [
        ("buttons", w.WORD),
        ("lt", w.BYTE),
        ("rt", w.BYTE),
        ("lx", c.c_short),
        ("ly", c.c_short),
        ("rx", c.c_short),
        ("ry", c.c_short),
    ]


class State(c.Structure):
    _fields_ = [("packet", w.DWORD), ("pad", Gamepad)]


get_state = api(xinput, "XInputGetState", w.DWORD, w.DWORD, c.POINTER(State))


def read_pad(index):
    state = State()
    if get_state(index, c.byref(state)) == 0:
        return state.pad
    return None


def auxiliary(sources):
    # 只轮询用户显式选择的辅助键。配置校验阻止同一个键被再次输出。
    return {name for name, key in sources.items() if key_state(0x6F + int(key[1:])) & 0x8000}


class MouseInput(c.Structure):
    _fields_ = [
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("data", w.DWORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class KeyInput(c.Structure):
    _fields_ = [
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class Payload(c.Union):
    _fields_ = [("mouse", MouseInput), ("key", KeyInput)]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("payload", Payload)]


send = api(user, "SendInput", w.UINT, w.UINT, c.POINTER(Input), c.c_int)

# PC/AT Set 1 物理键位，0x100 标记 E0 扩展前缀，区分左右修饰键。
SCANS = dict(
    zip(
        KEY_RECTS,
        (
            0x29,
            *range(2, 14),
            14,
            15,
            *range(16, 28),
            43,
            58,
            *range(30, 41),
            28,
            42,
            *range(44, 54),
            54,
            29,
            0x15B,
            56,
            57,
            0x138,
            0x15C,
            0x15D,
            0x11D,
        ),
        strict=True,
    )
)
SCANS.update(
    {
        "Esc": 1,
        **{f"F{i}": 58 + i for i in range(1, 11)},
        "F11": 87,
        "F12": 88,
        "↑": 0x148,
        "↓": 0x150,
        "←": 0x14B,
        "→": 0x14D,
        "Insert": 0x152,
        "Delete": 0x153,
        "Home": 0x147,
        "End": 0x14F,
        "PgUp": 0x149,
        "PgDn": 0x151,
    }
)


def send_one(event):
    if send(1, c.byref(event), c.sizeof(Input)) != 1:
        raise OSError("系统拒绝模拟输入，请检查目标程序权限")


def keyboard(name, down):
    code = SCANS[name]
    flags = 8 | (1 if code & 0x100 else 0) | (0 if down else 2)
    send_one(Input(1, Payload(key=KeyInput(0, code & 255, flags, 0, 0))))


MOUSE_FLAGS = {
    "鼠标左键": (0x0002, 0x0004),
    "鼠标中键": (0x0020, 0x0040),
    "鼠标右键": (0x0008, 0x0010),
}


def mouse(name, down):
    flags = MOUSE_FLAGS[name][0 if down else 1]
    send_one(Input(0, Payload(mouse=MouseInput(0, 0, 0, flags, 0, 0))))


def output(name, down):
    if name in MOUSE_FLAGS:
        mouse(name, down)
    else:
        keyboard(name, down)


def move(dx, dy):
    send_one(Input(0, Payload(mouse=MouseInput(dx, dy, 0, 1, 0, 0))))
