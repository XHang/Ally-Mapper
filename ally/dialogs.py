"""配置范围选择、键盘点选、方向组和非标准按键设置。"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLineEdit, QListWidget, QListWidgetItem, QMessageBox

from . import windows
from .canvas import Canvas
from .layout import (
    ARROWS,
    AUX,
    AUX_KEYS,
    DIRECTIONS,
    FACE,
    FUNCTIONS,
    MOUSE_BUTTONS,
    NAVIGATION,
    STICKS,
    members,
    summary,
)
from .widgets import Dialog, button, fit, label, row


class ScopeDialog(Dialog):
    def __init__(self, parent):
        super().__init__(parent, "新建映射")
        self.specific = False
        self.setMinimumWidth(400)
        self.explain("选择生效范围。新配置会自动启用，已有配置仍会保留。")
        self.box.addWidget(button("指定应用程序", self.application, "primary"))
        self.box.addWidget(button("全局", self.accept))
        self.explain("指定程序位于前台时优先使用专属配置，其余时间使用全局配置。")

    def application(self):
        self.specific = True
        self.accept()


class AppDialog(Dialog):
    def __init__(self, parent):
        super().__init__(parent, "选择正在运行的应用")
        self.search = QLineEdit()
        self.search.setPlaceholderText("按进程名、窗口标题或路径筛选")
        row(self.box, self.search, button("刷新", self.refresh))
        self.items = QListWidget()
        self.box.addWidget(self.items)
        self.note = label("", "muted")
        self.box.addWidget(self.note)
        self.submit = self.actions("选择")
        self.items.currentItemChanged.connect(self.check)
        self.items.itemDoubleClicked.connect(self.confirm)
        self.search.textChanged.connect(self.populate)
        self.refresh()
        fit(self, 680, 520)

    def confirm(self):
        if self.submit.isEnabled():
            self.accept()

    def check(self):
        item = self.items.currentItem()
        self.path = item.data(Qt.UserRole) if item else ""
        self.submit.setEnabled(bool(self.path))

    def refresh(self):
        self.apps = windows.applications()
        self.populate()

    def populate(self):
        self.items.clear()
        needle = self.search.text().strip().casefold()
        for path, title, pid in self.apps:
            if needle not in f"{title} {path} {pid}".casefold():
                continue
            text = f"{Path(path).name or '无法读取路径'}    ·    PID {pid}    {title}"
            item = QListWidgetItem(text + "\n" + (path or "权限受限，请检查目标进程权限"))
            item.setData(Qt.UserRole, path)
            item.setToolTip(path or title)
            if not path:
                item.setFlags(Qt.NoItemFlags)
            self.items.addItem(item)
        count = self.items.count()
        self.note.setText(
            f"共 {count} 个进程  ·  根据可执行文件完整路径匹配"
            if count
            else "没有匹配的可见应用，请打开目标程序后刷新。"
        )
        self.check()


class KeyDialog(Dialog):
    def __init__(self, parent, image, rects, name, current, sources=None):
        super().__init__(parent, f"{name}   /   选择键盘或鼠标按键")
        self.value = None
        if name in AUX:
            self.source = QComboBox()
            self.source.addItems(["未接入", *AUX_KEYS])
            self.source.setCurrentText((sources or {}).get(name, "未接入"))
            row(
                self.box,
                label("辅助输入"),
                self.source,
                label("请先在设备软件设为相同的功能键，未接入时仅保存绑定。", "muted"),
                None,
            )
        row(self.box, *(button(k, partial(self.pick, k), "small") for k in FUNCTIONS))
        self.canvas = Canvas("keyboard", image, rects)
        self.canvas.bound = {current} if current else set()
        self.canvas.clicked.connect(self.pick)
        self.box.addWidget(self.canvas, 1)
        row(
            self.box,
            label("鼠标按键", "muted"),
            *(button(k, partial(self.pick, k), "small") for k in MOUSE_BUTTONS),
            None,
        )
        row(self.box, *(button(k, partial(self.pick, k), "small") for k in NAVIGATION))
        self.hint = label("", "muted")
        self.current = current or "未绑定"
        self.hover("")
        self.canvas.hovered.connect(self.hover)
        row(
            self.box,
            self.hint,
            None,
            button("清除绑定", partial(self.pick, None), "danger"),
            button("取消", self.reject),
        )
        fit(self, 1000, 648 if name in AUX else 600)

    def hover(self, key):
        self.hint.setText(
            f"当前  {self.current}    ·    " + (f"选择  {key}" if key else "点选图片按键或下方鼠标按键")
        )

    def pick(self, key):
        self.value = key
        self.accept()


class GroupDialog(Dialog):
    def __init__(self, parent, group, profile, image, rects):
        super().__init__(parent, group)
        self.setMinimumWidth(410)
        self.group = group
        self.image, self.rects = image, rects
        self.keys = [profile["bindings"].get(slot) for slot in members(group)]
        self.explain("当前绑定    " + summary(profile, group))
        if group == "右十字键":
            self.explain("上 Y、下 A、左 X、右 B。整组设置会同时更新四个单键。")
        row(
            self.box,
            button("键盘方向键", partial(self.pick, ARROWS)),
            button("WASD", partial(self.pick, tuple("WSAD"))),
        )
        if group in STICKS:
            self.box.addWidget(button("控制鼠标移动", partial(self.pick, "mouse")))
        self.box.addWidget(label("分别自定义上下左右", "muted"))
        self.buttons = [button("", partial(self.custom, i)) for i in range(4)]
        row(self.box, *self.buttons)
        self.refresh()
        row(
            self.box,
            button("清除整组", partial(self.pick, None), "danger"),
            None,
            button("取消", self.reject),
            button("应用自定义", self.commit, "primary"),
        )

    def refresh(self):
        for i, control in enumerate(self.buttons):
            text = DIRECTIONS[i] + (f" {FACE[i]}" if self.group == "右十字键" else "")
            control.setText(f"{text}\n{self.keys[i] or '—'}")

    def custom(self, index):
        dialog = KeyDialog(
            self, self.image, self.rects, self.group + DIRECTIONS[index], self.keys[index]
        )
        if dialog.exec():
            self.keys[index] = dialog.value
            self.refresh()

    def commit(self):
        self.pick(tuple(self.keys))

    def pick(self, value):
        self.value = value
        self.accept()


class SourcesDialog(Dialog):
    def __init__(self, parent, sources):
        super().__init__(parent, "辅助输入")
        self.setMinimumWidth(440)
        self.explain(
            "标准 XInput 无法单独读取这些按键。若设备软件支持，先让对应按键发出独立功能键（优先 F13 至 F24），再在下方选择相同的信号。"
        )
        self.explain(
            "所选功能键在所有配置中保留为输入，不能再作为输出。实体键盘上的同一键也会触发映射。固件锁定的按键无法使用。"
        )
        self.controls = {}
        for name in AUX:
            combo = QComboBox()
            combo.addItems(["未接入", *AUX_KEYS])
            if name in sources:
                combo.setCurrentText(sources[name])
            row(self.box, label(name), None, combo)
            self.controls[name] = combo
        self.actions("保存", self.commit)

    def commit(self):
        self.value = {k: c.currentText() for k, c in self.controls.items() if c.currentIndex()}
        if len(set(self.value.values())) != len(self.value):
            QMessageBox.warning(self, "输入冲突", "请为每个按键选择不同的信号。")
            return
        self.accept()
