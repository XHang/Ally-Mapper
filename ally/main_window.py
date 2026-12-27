"""主窗口协调配置、图片编辑和后台输入。"""

from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .canvas import Canvas
from .config import choose, profile, save_config, validate
from .dialogs import AppDialog, GroupDialog, KeyDialog, ScopeDialog, SourcesDialog
from .layout import AUX, EXTRAS, GROUPS, PAD_RECTS, assign, summary
from .widgets import button, fit, label, row


class MainWindow(QMainWindow):
    def __init__(self, root, path, data, runtime):
        super().__init__()
        self.path, self.data, self.runtime = path, data, runtime
        self.profiles = data["profiles"]
        self.current = choose(self.profiles, "")
        self.dirty = False
        self.setWindowTitle("Ally Mapper    ·    掌机按键映射")
        panel = QWidget()
        self.setCentralWidget(panel)
        box = QVBoxLayout(panel)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(10)

        self.edit = button("编辑热区", self.edit_mode, toggle=True)
        self.effective = label("", "active")
        self.effective.setMaximumWidth(330)
        row(
            box,
            button("＋  新建映射", self.create, "primary"),
            self.edit,
            None,
            label("当前生效", "muted"),
            self.effective,
        )
        self.effective.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.effective.setMinimumWidth(56)

        self.bars = QStackedWidget()
        self.bars.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        box.addWidget(self.bars)
        normal = self.bar()
        self.combo = QComboBox()
        self.combo.setMinimumWidth(138)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo.currentIndexChanged.connect(self.switch_edit)
        self.enable = button("启用", self.activate_profile)
        more = button("管理")
        menu = QMenu(more)
        menu.addAction("重命名", self.rename)
        menu.addAction("删除配置", self.remove)
        more.setMenu(menu)
        self.pause = button("暂停映射", self.toggle_pause, toggle=True)
        row(
            normal,
            label("正在编辑", "muted"),
            self.combo,
            self.enable,
            more,
            button("辅助输入", self.sources),
            self.pause,
        )

        editing = self.bar()
        self.image_type = QComboBox()
        self.image_type.addItems(["手柄热区", "键盘热区"])
        self.image_type.currentIndexChanged.connect(self.change_image)
        self.region = QComboBox()
        self.region.setMinimumWidth(119)
        self.region.activated.connect(self.select_region)
        row(
            editing,
            self.image_type,
            self.region,
            None,
            button("还原选中", self.restore_one),
            button("还原本图", self.restore_all),
            button("完成", self.edit.click, "primary"),
        )

        self.stack = QStackedWidget()
        self.keyboard_image = root / "键盘图.jpg"
        self.pad = Canvas("pad", root / "游戏机图.jpg", data["regions"]["pad"])
        self.keyboard = Canvas("keyboard", self.keyboard_image, data["regions"]["keyboard"])
        for canvas in (self.pad, self.keyboard):
            canvas.selected.connect(self.region.setCurrentText)
            canvas.changed.connect(self.save_regions)
            self.stack.addWidget(canvas)
        self.pad.clicked.connect(self.bind)
        self.pad.hovered.connect(self.hint)
        box.addWidget(self.stack, 1)

        self.shortcuts = QWidget()
        shortcuts = QVBoxLayout(self.shortcuts)
        shortcuts.setContentsMargins(0, 0, 0, 0)
        self.extra = {}
        for key in (*EXTRAS[:3], "左十字键", "右十字键", *EXTRAS[3:]):
            control = button(key, lambda checked=False, k=key: self.bind(k), "small")
            self.extra[key] = control
        row(shortcuts, *self.extra.values())
        box.addWidget(self.shortcuts)

        self.device = label("", "muted")
        self.message = label("", "muted")
        self.message.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.message.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row(box, self.device, self.message).setStretch(1, 1)
        self.reload_combo()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.status)
        self.timer.start(180)
        self.status()
        fit(self, 1120, 746)

    def bar(self):
        widget = QWidget()
        self.bars.addWidget(widget)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        return layout

    def status(self):
        name, index, error, blocked = self.runtime.status
        if self.pause.isChecked() or self.edit.isChecked():
            name = "已暂停"
        elif error:
            name = "输入异常"
        elif not name:
            name = "正在检测"
        self.effective.setText(self.fontMetrics().elidedText(name, Qt.ElideRight, 266))
        self.effective.setToolTip(
            name + ("  ·  编辑器在前台或目标不可识别时暂停输出" if blocked else "")
        )
        note = "●  未检测到手柄" if index is None else f"●  XInput  {index + 1}  已连接"
        if self.dirty:
            note = "●  配置未保存"
        elif error:
            note = error
        self.device.setText(note)
        self.device.setToolTip(error or "自动连接首个可用的 XInput 手柄，请在掌机上选择手柄模式。")

    def hint(self, key=""):
        if self.edit.isChecked():
            text = "拖动框体移动，拖四角缩放  ·  方向键微调，Shift + 方向键缩放  ·  自动保存"
        elif key:
            text = f"{key}    /    {summary(self.current, key)}"
            if key in AUX:
                text += "    ·    " + self.data["sources"].get(key, "需设置辅助输入")
        else:
            text = "点击图中按键设置映射  ·  绿色表示已绑定  ·  自动保存"
            if self.pad.unavailable:
                text = "黄色按键尚未接入，请设置辅助输入  ·  自动保存"
        self.message.setText(text)
        self.message.setToolTip(text)

    def reload_combo(self):
        self.combo.blockSignals(True)
        self.combo.clear()
        for p in self.profiles:
            scope = Path(p["path"]).name or "全局"
            self.combo.addItem(scope if p["name"] == scope else f"{p['name']}    /    {scope}")
            self.combo.setItemData(self.combo.count() - 1, p["path"] or "全局", Qt.ToolTipRole)
        self.combo.setCurrentIndex(self.profiles.index(self.current))
        self.combo.blockSignals(False)
        self.refresh()

    def switch_edit(self, index):
        if index >= 0:
            self.current = self.profiles[index]
            self.refresh()

    def refresh(self):
        enabled = choose(self.profiles, self.current["path"]) is self.current
        self.combo.setToolTip(self.current["path"] or "默认全局配置")
        self.enable.setText("已启用" if enabled else "启用")
        self.enable.setEnabled(not enabled)
        self.pad.bound = {k for k in PAD_RECTS if summary(self.current, k) != "未绑定"}
        self.pad.unavailable = (self.pad.bound & set(AUX)) - self.data["sources"].keys()
        self.pad.update()
        for k, b in self.extra.items():
            value = summary(self.current, k)
            b.setToolTip(f"{k}    /    {value}")
            bound = value != "未绑定"
            display = self.fontMetrics().elidedText(value, Qt.ElideRight, 48)
            b.setText(k if k in GROUPS or not bound else f"{k} · {display}")
            b.setStyleSheet("color:#52e1bf; border-color:#338e7e;" if bound else "")
        self.hint()

    def publish(self):
        self.runtime.publish(self.data, self.pause.isChecked() or self.edit.isChecked())
        self.status()

    def save(self):
        self.publish()
        try:
            save_config(self.path, self.data)
            self.dirty = False
        except (ValueError, OSError) as exc:
            self.dirty = True
            QMessageBox.warning(self, "保存失败", f"更改暂时只在内存中生效，请检查文件权限。\n{exc}")

    def name_input(self, suggested, original=None):
        while True:
            result, ok = QInputDialog.getText(self, "配置名称", "输入便于识别的配置名称", text=suggested)
            if not ok:
                return None
            name = result.strip()
            if name and not any(p["name"] == name and p is not original for p in self.profiles):
                return name
            QMessageBox.warning(self, "名称无效", "请使用非空且不重复的名称。")

    def create(self):
        dialog = ScopeDialog(self)
        if not dialog.exec():
            return
        path = ""
        if dialog.specific:
            apps = AppDialog(self)
            if not apps.exec():
                return
            path = apps.path
        base = Path(path).stem or "全局"
        suggestion = base
        n = 1
        while any(p["name"] == suggestion for p in self.profiles):
            n += 1
            suggestion = f"{base} {n}"
        name = self.name_input(suggestion)
        if name:
            if self.edit.isChecked():
                self.edit.click()
            self.current = profile(name, path)
            self.profiles.insert(0, self.current)
            self.reload_combo()
            self.save()

    def rename(self):
        name = self.name_input(self.current["name"], self.current)
        if name:
            self.current["name"] = name
            self.reload_combo()
            self.save()

    def remove(self):
        path = self.current["path"]
        if not path and sum(not p["path"] for p in self.profiles) == 1:
            QMessageBox.information(self, "保留全局配置", "需要至少一份全局配置作为默认映射。")
            return
        if (
            QMessageBox.question(
                self,
                "删除配置",
                f"确定删除「{self.current['name']}」？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.profiles.remove(self.current)
            self.current = choose(self.profiles, path)
            self.reload_combo()
            self.save()

    def activate_profile(self):
        self.profiles.remove(self.current)
        self.profiles.insert(0, self.current)
        self.reload_combo()
        self.save()

    def sources(self):
        dialog = SourcesDialog(self, self.data["sources"])
        if dialog.exec():
            self.apply_binding(dialog.value)

    def apply_binding(self, sources, key=None, value=None):
        # 先校验候选配置，避免把模拟输出当成辅助键输入反复触发。
        candidate = deepcopy(self.current)
        if key is not None:
            assign(candidate, key, value)
        profiles = [candidate if p is self.current else p for p in self.profiles]
        try:
            validate(dict(self.data, sources=sources, profiles=profiles))
        except ValueError as exc:
            QMessageBox.warning(self, "按键冲突", f"{exc}。请换一个未使用的功能键。")
            return
        self.data["sources"] = sources
        self.current.update(candidate)
        self.refresh()
        self.save()

    def bind(self, key):
        if self.edit.isChecked():
            return
        if key in GROUPS:
            dialog = GroupDialog(self, key, self.current, self.keyboard_image, self.keyboard.regions)
        else:
            dialog = KeyDialog(
                self,
                self.keyboard_image,
                self.keyboard.regions,
                key,
                self.current["bindings"].get(key),
                self.data["sources"],
            )
        if dialog.exec():
            sources = self.data["sources"].copy()
            if key in AUX:
                if dialog.source.currentIndex():
                    sources[key] = dialog.source.currentText()
                else:
                    sources.pop(key, None)
            self.apply_binding(sources, key, dialog.value)

    def toggle_pause(self, paused):
        self.pause.setText("恢复映射" if paused else "暂停映射")
        self.publish()

    def edit_mode(self, enabled):
        self.bars.setCurrentIndex(int(enabled))
        self.shortcuts.setVisible(not enabled)
        if enabled:
            self.change_image(self.image_type.currentIndex())
        else:
            self.stack.currentWidget().edit(False)
            self.stack.setCurrentIndex(0)
        self.hint()
        self.publish()

    def change_image(self, index):
        self.stack.currentWidget().edit(False)
        self.stack.setCurrentIndex(index)
        canvas = self.stack.currentWidget()
        self.region.clear()
        self.region.addItems(list(canvas.regions))
        canvas.edit(True)

    def select_region(self, index):
        canvas = self.stack.currentWidget()
        canvas.select(self.region.itemText(index))
        canvas.setFocus()

    def restore_one(self):
        self.stack.currentWidget().reset()

    def restore_all(self):
        if (
            QMessageBox.question(
                self,
                "还原热区",
                "确定还原当前图片的全部热区？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.stack.currentWidget().reset(True)

    def save_regions(self):
        self.save()

    def closeEvent(self, event):
        if self.dirty:
            self.save()
            if (
                self.dirty
                and QMessageBox.question(
                    self,
                    "未保存",
                    "仍未保存，确定退出？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                event.ignore()
                return
        self.timer.stop()
        self.runtime.stop()
        event.accept()
