"""The TAGS section's toolbar (from PR7-L): piano-black keys with its line icons. The header and the mark are PR7-H's
(pr7h/widgets.py)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QTransform)
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QWidget

from .. import theme

# --------------------------------------------------------------------------- line icons
def _icon_path(name: str) -> QPainterPath:
    """24x24 line drawings for the toolbar and file list."""
    p = QPainterPath()
    if name == "add":           # an archive box with a plus
        p.addRoundedRect(QRectF(3, 7, 18, 14), 2, 2); p.moveTo(3, 11); p.lineTo(21, 11)
        p.moveTo(12, 1); p.lineTo(12, 9); p.moveTo(8, 5); p.lineTo(16, 5)
    elif name == "extract":     # an arrow out of the box
        p.addRoundedRect(QRectF(3, 11, 18, 10), 2, 2)
        p.moveTo(12, 15); p.lineTo(12, 2); p.moveTo(7.5, 6.5); p.lineTo(12, 2); p.lineTo(16.5, 6.5)
    elif name == "test":        # a check in a circle
        p.addEllipse(QRectF(2.5, 2.5, 19, 19)); p.moveTo(7.5, 12.5); p.lineTo(10.5, 15.5); p.lineTo(16.5, 8.5)
    elif name == "copy":
        p.addRoundedRect(QRectF(8, 8, 13, 13), 2, 2)
        p.moveTo(16, 5); p.lineTo(16, 4); p.quadTo(16, 3, 15, 3); p.lineTo(4, 3); p.quadTo(3, 3, 3, 4)
        p.lineTo(3, 15); p.quadTo(3, 16, 4, 16); p.lineTo(5, 16)
    elif name == "move":
        p.moveTo(2, 12); p.lineTo(15, 12); p.moveTo(10.5, 7.5); p.lineTo(15, 12); p.lineTo(10.5, 16.5)
        p.moveTo(18, 4); p.lineTo(21, 4); p.lineTo(21, 20); p.lineTo(18, 20)
    elif name == "delete":
        p.moveTo(5, 5); p.lineTo(19, 19); p.moveTo(19, 5); p.lineTo(5, 19)
    elif name == "info":
        p.addEllipse(QRectF(2.5, 2.5, 19, 19)); p.moveTo(12, 11); p.lineTo(12, 17)
        p.addEllipse(QRectF(11, 6.5, 2, 2))
    elif name in ("opendir", "adddir"):
        p.moveTo(2.5, 6); p.quadTo(2.5, 4.5, 4, 4.5); p.lineTo(9, 4.5); p.lineTo(11, 7); p.lineTo(20, 7)
        p.quadTo(21.5, 7, 21.5, 8.5); p.lineTo(21.5, 18); p.quadTo(21.5, 19.5, 20, 19.5); p.lineTo(4, 19.5)
        p.quadTo(2.5, 19.5, 2.5, 18); p.closeSubpath()
        if name == "adddir":
            p.moveTo(12, 10); p.lineTo(12, 17); p.moveTo(8.5, 13.5); p.lineTo(15.5, 13.5)
        else:
            p.moveTo(9, 13.5); p.lineTo(15, 13.5); p.moveTo(12.5, 11); p.lineTo(15, 13.5); p.lineTo(12.5, 16)
    elif name == "save":
        p.addRoundedRect(QRectF(3.5, 3.5, 17, 17), 2, 2)
        p.moveTo(7.5, 3.5); p.lineTo(7.5, 9); p.lineTo(15.5, 9); p.lineTo(15.5, 3.5)
        p.addRoundedRect(QRectF(7, 13, 10, 7.5), 1, 1)
    elif name in ("tag", "removetag"):
        _tag(p, 0, 0, 1.0)
        if name == "removetag":
            p.moveTo(15, 15); p.lineTo(21, 21); p.moveTo(21, 15); p.lineTo(15, 21)
    elif name == "undo":
        p.moveTo(9, 5); p.lineTo(4.5, 9.5); p.lineTo(9, 14)
        p.moveTo(4.5, 9.5); p.lineTo(14, 9.5); p.cubicTo(18.5, 9.5, 20, 12.5, 20, 14.5)
        p.cubicTo(20, 17, 18, 19.5, 14, 19.5); p.lineTo(10, 19.5)
    elif name in ("tag2file", "file2tag", "text2tag", "tag2tag"):
        left, right = {"tag2file": ("tag", "page"), "file2tag": ("page", "tag"), "text2tag": ("lines", "tag"),
                       "tag2tag": ("tag", "tag")}[name]
        for kind, x in ((left, 0.5), (right, 13.5)):
            if kind == "tag":
                _tag(p, x, 5, 0.42)
            elif kind == "page":
                p.moveTo(x + 1, 7); p.lineTo(x + 6.5, 7); p.lineTo(x + 9, 9.5); p.lineTo(x + 9, 18); p.lineTo(x + 1, 18)
                p.closeSubpath()
            else:
                for y in (8, 11, 14, 17):
                    p.moveTo(x + 1, y); p.lineTo(x + 9, y)
        p.moveTo(10.2, 12.5); p.lineTo(13.2, 12.5); p.moveTo(12, 11.2); p.lineTo(13.3, 12.5); p.lineTo(12, 13.8)
    elif name == "number":
        p.moveTo(9, 3.5); p.lineTo(7, 20.5); p.moveTo(16, 3.5); p.lineTo(14, 20.5)
        p.moveTo(4, 9); p.lineTo(20.5, 9); p.moveTo(3.5, 15); p.lineTo(20, 15)
    elif name == "actions":
        p.moveTo(13.5, 2.5); p.lineTo(5, 13.5); p.lineTo(11.5, 13.5); p.lineTo(10, 21.5); p.lineTo(19, 10)
        p.lineTo(12.5, 10); p.closeSubpath()
    elif name == "musicbrainz":
        p.addEllipse(QRectF(2.5, 2.5, 19, 19)); p.addEllipse(QRectF(9, 9, 6, 6))
        p.moveTo(12, 5.5); p.arcTo(QRectF(5.5, 5.5, 13, 13), 90, 70)
    elif name == "cover":
        p.addRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
        p.moveTo(3.5, 17); p.lineTo(9, 11.5); p.lineTo(13, 15.5); p.lineTo(15.5, 13); p.lineTo(20.5, 18)
        p.addEllipse(QRectF(14, 6.5, 3.5, 3.5))
    elif name == "audio":
        p.moveTo(5, 2.5); p.lineTo(14, 2.5); p.lineTo(19, 7.5); p.lineTo(19, 21.5); p.lineTo(5, 21.5); p.closeSubpath()
        p.moveTo(10.5, 17.5); p.lineTo(10.5, 10); p.lineTo(15, 9); p.lineTo(15, 16)
        p.addEllipse(QRectF(8, 16, 3, 3)); p.addEllipse(QRectF(12.5, 15, 3, 3))
    elif name == "up":
        p.moveTo(12, 19); p.lineTo(12, 5); p.moveTo(6, 11); p.lineTo(12, 5); p.lineTo(18, 11)
    elif name == "folder":
        p.moveTo(2.5, 6); p.quadTo(2.5, 4.5, 4, 4.5); p.lineTo(9, 4.5); p.lineTo(11, 7); p.lineTo(20, 7)
        p.quadTo(21.5, 7, 21.5, 8.5); p.lineTo(21.5, 18); p.quadTo(21.5, 19.5, 20, 19.5); p.lineTo(4, 19.5)
        p.quadTo(2.5, 19.5, 2.5, 18); p.closeSubpath()
    elif name == "file":
        p.moveTo(5, 2.5); p.lineTo(14, 2.5); p.lineTo(19, 7.5); p.lineTo(19, 21.5); p.lineTo(5, 21.5)
        p.closeSubpath(); p.moveTo(14, 2.5); p.lineTo(14, 7.5); p.lineTo(19, 7.5)
    elif name == "archive":
        p.moveTo(5, 2.5); p.lineTo(19, 2.5); p.lineTo(19, 21.5); p.lineTo(5, 21.5); p.closeSubpath()
        for y in (4.5, 7.5, 10.5):
            p.moveTo(11, y); p.lineTo(13, y)
        for y in (6, 9):
            p.moveTo(13, y); p.lineTo(11, y)
        p.addRoundedRect(QRectF(10, 12, 4, 5), 1, 1)
    return p


def _tag(p: QPainterPath, x: float, y: float, k: float) -> None:
    """A luggage-tag shape (the 'tag' in tag editor), scaled by k from a 24-unit box."""
    pts = [(9, 3), (20.5, 3), (20.5, 21), (9, 21), (3.5, 12)]
    p.moveTo(x + pts[0][0] * k, y + pts[0][1] * k)
    for px, py in pts[1:]:
        p.lineTo(x + px * k, y + py * k)
    p.closeSubpath()
    p.addEllipse(QRectF(x + 8 * k, y + 10.5 * k, 3 * k, 3 * k))


def draw_icon(p: QPainter, name: str, rect: QRectF, colour: QColor | QLinearGradient, width: float = 1.8,
              fill: QColor | None = None) -> None:
    path = _icon_path(name)
    s = min(rect.width(), rect.height()) / 24.0
    t = QTransform().translate(rect.center().x() - 12 * s, rect.center().y() - 12 * s).scale(s, s)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    if fill is not None:
        p.fillPath(t.map(path), fill)
    pen = QPen(colour, width * s if s > 1.2 else width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen); p.setBrush(Qt.NoBrush)
    p.drawPath(t.map(path))
    p.restore()


def file_icon(kind: str, size: int = 18) -> QIcon:
    """Folder: orange line with a faint fill. File: pearl grey. Archive: family red."""
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r = QRectF(0, 0, size, size)
    if kind == "folder":
        fill = QColor(theme.LED_ORANGE); fill.setAlphaF(0.16)
        draw_icon(p, "folder", r, QColor(theme.LED_ORANGE), 1.5, fill)
    elif kind == "archive":
        draw_icon(p, "archive", r, QColor(theme.ACCENT), 1.5)
    elif kind == "audio":
        draw_icon(p, "audio", r, QColor(theme.LED_ORANGE), 1.4)
    else:
        draw_icon(p, "file", r, QColor(theme.TEXT_DIM), 1.4)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------- piano-black keys
class KeyButton(QAbstractButton):
    """A toolbar key: the family's piano-black key (spec section 3) with an icon and an upper-case label."""

    def __init__(self, icon: str, label: str, parent=None):
        super().__init__(parent)
        self.icon_name, self.label = icon, label.upper()
        self.setFixedSize(QSize(74, 62))
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(label.title())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        down = self.isDown()
        hover = self.underMouse() and self.isEnabled()
        r = QRectF(self.rect()).adjusted(3, 2, -3, -5)
        if down:
            r.translate(0, 1)
        # drop shadow
        sh = QColor(0, 0, 0, int(255 * (0.35 if down else 0.6)))
        p.setPen(Qt.NoPen); p.setBrush(sh)
        p.drawRoundedRect(r.translated(0, 2 if down else 3), 6, 6)
        # chamfer
        ch = QLinearGradient(r.topLeft(), r.bottomLeft())
        for pos, c in ((0, "#57565C"), (.18, "#2A292E"), (.7, "#111113"), (1, "#020203")):
            ch.setColorAt(pos, QColor(c))
        p.setBrush(ch); p.drawRoundedRect(r, 6, 6)
        # red glow in the side chamfers
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g0 = QColor(theme.GLOW); g0.setAlphaF(0); g1 = QColor(theme.GLOW); g1.setAlphaF(0.75)
        g.setColorAt(0, g0); g.setColorAt(1, g1)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(r.left(), r.top() + 4, 2.2, r.height() - 8), 1, 1)
        p.drawRoundedRect(QRectF(r.right() - 2.2, r.top() + 4, 2.2, r.height() - 8), 1, 1)
        # top face
        face = r.adjusted(3, 2.5, -3, -4)
        tf = QLinearGradient(face.topLeft(), face.bottomLeft())
        tf.setColorAt(0, QColor("#1C1B20")); tf.setColorAt(1, QColor("#060607"))
        p.setBrush(tf); p.drawRoundedRect(face, 4, 4)
        gloss = QColor(255, 255, 255, int(255 * 0.13))
        p.setBrush(gloss)
        p.save(); p.setClipRect(QRectF(face.left(), face.top(), face.width(), face.height() * 0.55))
        p.drawRoundedRect(face, 4, 4); p.restore()
        p.setPen(QPen(QColor(255, 255, 255, int(255 * 0.45)), 1))
        p.drawLine(QPointF(face.left() + 4, face.top() + 0.5), QPointF(face.right() - 4, face.top() + 0.5))
        p.setPen(QPen(QColor(0, 0, 0, int(255 * 0.6)), 0.8)); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(face, 4, 4)
        outer = QColor(theme.GLOW) if hover else QColor("#000000")
        if hover:
            outer.setAlphaF(0.8)
        p.setPen(QPen(outer, 1)); p.drawRoundedRect(r.adjusted(-0.5, -0.5, 0.5, 0.5), 6.5, 6.5)
        # icon and label
        colour = QColor("#FFFFFF") if (hover or down) else QColor(theme.ON_DARK)  # keys stay black in AURORA
        if not self.isEnabled():
            colour = QColor(theme.TEXT_DIM)
        if not self.label:  # icon-only key (Up): centred
            side = min(18.0, face.height() - 6)
            draw_icon(p, self.icon_name, QRectF(face.center().x() - side / 2, face.center().y() - side / 2, side, side),
                      colour, 1.7)
            return
        draw_icon(p, self.icon_name, QRectF(face.center().x() - 11, face.top() + 7, 22, 22), colour, 1.7)
        f = QFont("Bebas Neue", 1); f.setPixelSize(13); f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
        p.setFont(f); p.setPen(colour)
        p.drawText(QRectF(face.left(), face.bottom() - 19, face.width(), 15), Qt.AlignCenter, self.label)


class Toolbar(QWidget):
    """Mp3tag's toolbar: folders, save, remove tag, undo | the converters, auto-numbering | actions |
    tag sources and cover art."""

    triggered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 8)
        lay.setSpacing(6)
        groups = [[("opendir", "Open"), ("adddir", "Add"), ("save", "Save"), ("removetag", "Remove"),
                   ("undo", "Undo")],
                  [("tag2file", "Tag-File"), ("file2tag", "File-Tag"), ("text2tag", "Text-Tag"),
                   ("tag2tag", "Tag-Tag"), ("number", "Number")],
                  [("actions", "Actions")],
                  [("musicbrainz", "MBrainz"), ("cover", "Cover")]]
        self.keys: dict[str, KeyButton] = {}
        for i, group in enumerate(groups):
            if i:
                sep = QLabel(); sep.setFixedSize(1, 40)
                sep.setStyleSheet(f"background: {theme.PANEL_EDGE};")
                lay.addSpacing(8); lay.addWidget(sep); lay.addSpacing(8)
            for icon, label in group:
                k = KeyButton(icon, label)
                k.clicked.connect(lambda _=False, n=icon: self.triggered.emit(n))
                self.keys[icon] = k
                lay.addWidget(k)
        lay.addStretch(1)
