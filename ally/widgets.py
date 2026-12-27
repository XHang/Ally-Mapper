"""公共界面组件和配色。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

STYLE = """
QWidget {color:#e6ebf4; font: 14px "Microsoft YaHei UI"; }
QMainWindow, QDialog, QMessageBox, QInputDialog {background:#10141c;}
QPushButton, QComboBox, QLineEdit {
    background:#202734; border:1px solid #333d4e; border-radius:8px;
    padding:6px 12px; min-height:21px;
}
QPushButton:hover, QComboBox:hover {background:#2d394b; border-color:#64748b;}
QPushButton:pressed {background:#3e4c60;}
QPushButton:checked {color:#72efd2; background:#17352f; border-color:#338e7e;}
QPushButton#primary {background:#52e1bf; border-color:#52e1bf; color:#081f1c; font-weight:600;}
QPushButton#primary:hover {background:#80f2d6;}
QPushButton#danger {color:#ffaba9;}
QPushButton:disabled, QPushButton#primary:disabled {color:#7c8696; background:#1c222e; border-color:#283040;}
QPushButton#small {padding:5px 6px;}
QComboBox {padding-right:24px;}
QComboBox QAbstractItemView, QListWidget, QMenu {background:#1c2330; selection-background-color:#245d56;
    border:1px solid #364357; border-radius:6px; padding:4px; outline:none;}
QListWidget::item {padding:8px; border-radius:4px;}
QMenu::item {padding:8px 24px;}
QMenu::item:selected {background:#245d56;}
QLabel#title {font-size:19px; font-weight:600;}
QLabel#muted {color:#a2b0c5; font-size:13px;}
QLabel#active {color:#60e7c8; font-weight:600; background:#16302d; border-radius:9px; padding:8px 13px;}
QLabel#error {color:#ffc469; font-size:13px;}
QFrame#divider {background:#293345; max-height:1px;}
QToolTip {background:#233245; color:white; border:1px solid #53617a; padding:5px;}
"""


def label(text="", role=""):
    result = QLabel(text)
    result.setTextFormat(Qt.PlainText)
    result.setObjectName(role)
    return result


def button(text, callback=None, role="", toggle=False):
    result = QPushButton(text)
    result.setObjectName(role)
    result.setCursor(Qt.PointingHandCursor)
    result.setCheckable(toggle)
    result.setAutoDefault(False)
    if callback is not None:
        result.clicked.connect(callback)
    return result


def row(layout, *items):
    line = QHBoxLayout()
    line.setSpacing(8)
    for item in items:
        if item is None:
            line.addStretch()
        else:
            line.addWidget(item)
    layout.addLayout(line)
    return line


def fit(widget, width, height):
    area = (widget.screen() or QApplication.primaryScreen()).availableGeometry()
    widget.resize(min(width, int(area.width() * 0.96)), min(height, int(area.height() * 0.91)))


class Dialog(QDialog):
    def __init__(self, parent, heading):
        super().__init__(parent)
        self.setWindowTitle(heading)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 16, 18, 16)
        self.box.setSpacing(12)
        self.box.addWidget(label(heading, "title"))

    def exec(self):
        # exec() 返回后调用者可立即读取选择结果，下一轮事件循环再释放图片。
        try:
            return super().exec()
        finally:
            self.deleteLater()

    def explain(self, text):
        note = label(text, "muted")
        note.setWordWrap(True)
        self.box.addWidget(note)

    def actions(self, caption="确定", action=None):
        submit = button(caption, action or self.accept, "primary")
        row(self.box, None, button("取消", self.reject), submit)
        return submit
