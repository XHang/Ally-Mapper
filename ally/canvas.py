"""按实际图片显示范围双向转换归一化坐标，包含等比缩放产生的留边。"""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .layout import DEFAULTS

MINT = "#52e1bf"
GOLD = "#ffc469"


def clamp(value, low, high):
    return max(low, min(value, high))


class Canvas(QWidget):
    clicked = Signal(str)
    hovered = Signal(str)
    selected = Signal(str)
    changed = Signal()

    def __init__(self, kind, image, regions):
        super().__init__()
        self.kind = kind
        self.pixmap = QPixmap(str(image))
        if self.pixmap.isNull():
            raise ValueError(f"无法读取图片 {image}")
        self.regions = regions
        self.editing = False
        self.bound = set()
        self.unavailable = set()
        self.focus_key = self.hot = ""
        self.drag = None
        self.setMinimumHeight(100)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("手柄按键图" if kind == "pad" else "键盘按键图")

    def image_box(self):
        aspect = self.pixmap.width() / self.pixmap.height()
        w = min(self.width(), self.height() * aspect)
        h = w / aspect
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def rect_for(self, key):
        box = self.image_box()
        x, y, w, h = self.regions[key]
        return QRectF(
            box.x() + x * box.width(), box.y() + y * box.height(), w * box.width(), h * box.height()
        )

    def unit_point(self, point):
        box = self.image_box()
        return QPointF((point.x() - box.x()) / box.width(), (point.y() - box.y()) / box.height())

    def hit(self, pos):
        p = self.unit_point(pos)
        matches = [
            k for k, (x, y, w, h) in self.regions.items() if x <= p.x() < x + w and y <= p.y() < y + h
        ]
        if self.editing and self.focus_key in matches:
            return self.focus_key
        return min(matches, key=lambda k: self.regions[k][2] * self.regions[k][3], default="")

    def select(self, key):
        self.focus_key = key
        self.selected.emit(key)
        self.update()

    def edit(self, on):
        self.editing = on
        self.drag = None
        self.select(next(iter(self.regions)) if on else "")
        self.setFocus()

    def reset(self, all_keys=False):
        defaults = DEFAULTS[self.kind]
        if all_keys:
            self.regions.update(defaults)
        elif self.focus_key:
            self.regions[self.focus_key] = defaults[self.focus_key]
        self.changed.emit()
        self.update()

    def corners(self):
        if not self.editing or not self.focus_key:
            return {}
        r = self.rect_for(self.focus_key)
        return {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}

    def handle(self, pos):
        items = [(pos - p).manhattanLength() for p in self.corners().values()]
        if items and min(items) <= 9:
            return list(self.corners())[items.index(min(items))]
        return ""

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 14, 14)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), QColor("#000000"))
        painter.drawPixmap(self.image_box(), self.pixmap, QRectF(self.pixmap.rect()))
        for key in sorted(self.regions, key=lambda k: k == self.focus_key):
            selected = key == self.focus_key
            hover = key == self.hot
            bound = key in self.bound
            if self.kind == "keyboard" and not (self.editing or hover or bound):
                continue
            r = self.rect_for(key)
            color = QColor(
                GOLD
                if selected or key in self.unavailable
                else MINT
                if hover or bound
                else "#3589ff"
                if self.editing
                else "#9eceff"
            )
            color.setAlpha(255 if selected or hover or bound or self.editing else 140)
            painter.setPen(QPen(color, 2 if selected or hover or bound else 1))
            color.setAlpha(85 if hover or selected else 52 if bound else 10)
            painter.setBrush(color)
            radius = 2 if self.editing or self.kind == "keyboard" else min(10, r.width() / 4)
            painter.drawRoundedRect(r, radius, radius)
            if key == "右十字键" and not self.editing:
                painter.setPen(QColor("#10202b"))
                painter.drawText(r, Qt.AlignCenter, "+")
        painter.setPen(QPen(QColor("#302110"), 1))
        painter.setBrush(QColor(GOLD))
        for p in self.corners().values():
            painter.drawEllipse(p, 4.5, 4.5)
        painter.end()

    def adjust(self, start, handle, dx, dy):
        x, y, w, h = start
        right, bottom = x + w, y + h
        if not handle:
            x, y = clamp(x + dx, 0, 1 - w), clamp(y + dy, 0, 1 - h)
        else:
            if "l" in handle:
                x = clamp(x + dx, 0, right - 0.008)
            else:
                right = clamp(right + dx, x + 0.008, 1)
            if "t" in handle:
                y = clamp(y + dy, 0, bottom - 0.016)
            else:
                bottom = clamp(bottom + dy, y + 0.016, 1)
            w, h = right - x, bottom - y
        self.regions[self.focus_key] = (x, y, w, h)
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        handle = self.handle(pos)
        key = self.focus_key if handle else self.hit(pos)
        if self.editing and key:
            self.select(key)
            self.drag = self.unit_point(pos), handle, self.regions[key]
        elif key:
            self.drag = key

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.editing and self.drag:
            point, handle, rect = self.drag
            delta = self.unit_point(pos) - point
            self.adjust(rect, handle, delta.x(), delta.y())
            return
        key = self.hit(pos)
        handle = self.handle(pos)
        if handle:
            self.setCursor(Qt.SizeFDiagCursor if handle in ("tl", "br") else Qt.SizeBDiagCursor)
        elif key:
            self.setCursor(Qt.SizeAllCursor if self.editing else Qt.PointingHandCursor)
        else:
            self.unsetCursor()
        if self.hot != key:
            self.hot = key
            self.hovered.emit(key)
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.drag:
            return
        drag, self.drag = self.drag, None
        if self.editing:
            point, handle, rect = drag
            delta = self.unit_point(event.position()) - point
            self.adjust(rect, handle, delta.x(), delta.y())
            self.changed.emit()
        elif drag == self.hit(event.position()):
            self.clicked.emit(drag)

    def leaveEvent(self, event):
        self.hot = ""
        self.hovered.emit("")
        self.update()

    def keyPressEvent(self, event):
        offsets = {
            Qt.Key_Left: (-0.001, 0),
            Qt.Key_Right: (0.001, 0),
            Qt.Key_Up: (0, -0.001),
            Qt.Key_Down: (0, 0.001),
        }
        if self.editing and self.focus_key and event.key() in offsets:
            handle = "br" if event.modifiers() & Qt.ShiftModifier else ""
            self.adjust(self.regions[self.focus_key], handle, *offsets[event.key()])
            self.changed.emit()
        else:
            super().keyPressEvent(event)
