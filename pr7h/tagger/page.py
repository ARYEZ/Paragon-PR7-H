"""The TAGS section (PR7-L, the family's Mp3tag-style tag editor, moved into PR7-H in 0.8.0), laid out like Mp3tag:
its menus and toolbar on top, the tag panel and cover on the left, the file grid on the right, its status line below.

Its menus' keys work while the section has the focus (Qt.WidgetWithChildrenShortcut); the window turns off its own
actions with the same keys meanwhile (Ctrl+O, Ctrl+R, Del), since Qt fires neither of two shortcuts that clash.
Ctrl+Z is the window's Undo: tag saves here are steps in the same Undo as every batch (window.record_tag_step).
Questions go through window._ask, as everywhere in PR7-H (tests answer them in window.answers)."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QBuffer, QIODevice, QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QImage, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFileDialog, QGridLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMenu, QMenuBar, QScrollArea, QSplitter,
                               QTreeView, QVBoxLayout, QWidget)

from .. import theme
from . import settings, tags
from .musicbrainz import fmt_length
from .tags import SEP, TagFile
from .widgets import Toolbar, file_icon

KEEP = "< keep >"
BLANK = "< blank >"
# The panel's fields, in Mp3tag's order: (label, field).
PANEL_FIELDS = [("Title", "TITLE"), ("Artist", "ARTIST"), ("Album", "ALBUM"), ("Year", "YEAR"), ("Track", "TRACK"),
                ("Genre", "GENRE"), ("Comment", "COMMENT"), ("Album Artist", "ALBUMARTIST"),
                ("Composer", "COMPOSER"), ("Disc", "DISCNUMBER")]


def _num(text: str):
    head = text.split("/")[0].strip()
    return (0, int(head), text) if head.isdigit() else (1, 0, text.lower())


def _kbps(t: TagFile) -> str:
    return f"{round(t.info.bitrate / 1000)} kbps" if t.info.bitrate else ""


# Grid columns: (title, text, sort key)
COLUMNS = [
    ("Filename", lambda t: t.filename, lambda t: t.filename.lower()),
    ("Title", lambda t: t.get("TITLE"), None), ("Artist", lambda t: t.get("ARTIST"), None),
    ("Album", lambda t: t.get("ALBUM"), None), ("Track", lambda t: t.get("TRACK"), lambda t: _num(t.get("TRACK"))),
    ("Year", lambda t: t.get("YEAR"), None), ("Genre", lambda t: t.get("GENRE"), None),
    ("Length", lambda t: fmt_length(t.info.length), lambda t: t.info.length),
    ("Bitrate", _kbps, lambda t: t.info.bitrate), ("Codec", lambda t: t.info.codec, None),
    ("Tag", lambda t: t.tag_label, None), ("Path", lambda t: os.path.dirname(t.path), lambda t: t.path.lower()),
]


class FileModel(QAbstractTableModel):
    """The grid's rows as plain Python lists of TagFiles (Qt asks for each cell): `all_rows` is every file
    loaded, `rows` the ones the filter (F3) lets through, which is what the grid shows and what every
    command works on, as in Mp3tag."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[TagFile] = []
        self.all_rows: list[TagFile] = []
        self.keep = None  # the filter: TagFile -> bool, or None for every file
        self.icon = file_icon("audio")

    def _passes(self, t: TagFile) -> bool:
        if self.keep is None:
            return True
        try:
            return bool(self.keep(t))
        except Exception:  # noqa: BLE001 - a format string that fails on one file just doesn't match it
            return False

    def set_filter(self, keep):
        self.beginResetModel()
        self.keep = keep
        self.rows = [t for t in self.all_rows if self._passes(t)]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section][0].upper()
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        t = self.rows[index.row()]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return COLUMNS[index.column()][1](t)
        if role == Qt.DecorationRole and index.column() == 0:
            return self.icon
        if role == Qt.TextAlignmentRole and COLUMNS[index.column()][0] in ("Track", "Length", "Bitrate"):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def set_rows(self, rows: list[TagFile]):
        self.beginResetModel()
        self.all_rows = list(rows)
        self.rows = [t for t in self.all_rows if self._passes(t)]
        self.endResetModel()

    def add_rows(self, rows: list[TagFile]):
        self.all_rows.extend(rows)
        shown = [t for t in rows if self._passes(t)]
        if shown:
            self.beginInsertRows(QModelIndex(), len(self.rows), len(self.rows) + len(shown) - 1)
            self.rows.extend(shown)
            self.endInsertRows()

    def replace(self, row: int, t: TagFile):
        """A shown file read again (saved, renamed): it stays where it is even if it no longer matches the
        filter, so the file being edited doesn't vanish; the next change to the filter sorts that out."""
        old = self.rows[row]
        self.rows[row] = t
        for i, a in enumerate(self.all_rows):
            if a is old:
                self.all_rows[i] = t
                break
        self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1))

    def remove(self, row: int):
        self.beginRemoveRows(QModelIndex(), row, row)
        t = self.rows.pop(row)
        self.all_rows = [a for a in self.all_rows if a is not t]
        self.endRemoveRows()

    def sort(self, column, order=Qt.AscendingOrder):
        _, text, key = COLUMNS[column]
        self.layoutAboutToBeChanged.emit()
        k = key or (lambda t: text(t).lower())
        self.all_rows.sort(key=k, reverse=order == Qt.DescendingOrder)
        self.rows.sort(key=k, reverse=order == Qt.DescendingOrder)
        self.layoutChanged.emit()


class FilterBar(QWidget):
    """View > Filter (F3): an expression or plain words; the list shows only the files that match."""

    changed = Signal(str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QHBoxLayout, QPushButton
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lab = QLabel("FILTER")
        lab.setProperty("role", "field")
        lay.addWidget(lab)
        self.box = QComboBox()
        self.box.setEditable(True)
        self.box.setInsertPolicy(QComboBox.NoInsert)
        self.box.lineEdit().setPlaceholderText('Words, or e.g.  artist HAS beatles AND %year% LESS 1970  ·  '
                                               'genre MISSING  ·  NOT %_covers% PRESENT')
        self.box.addItems([h for h in settings.get_list("filter_history") if isinstance(h, str)])
        self.box.setCurrentIndex(-1)
        self.box.editTextChanged.connect(lambda _t: self._timer.start())
        self.box.lineEdit().returnPressed.connect(self.remember)
        lay.addWidget(self.box, 1)
        self.message = QLabel("")
        self.message.setProperty("role", "error")
        lay.addWidget(self.message)
        close = QPushButton("Close")
        close.setToolTip("Close the filter and show every file (F3, Esc)")
        close.clicked.connect(self.closed.emit)
        lay.addWidget(close)
        self._timer = QTimer(self, singleShot=True, interval=250)  # wait for a pause in typing
        self._timer.timeout.connect(lambda: self.changed.emit(self.box.currentText()))

    def text(self) -> str:
        return self.box.currentText()

    def remember(self):
        t = self.box.currentText().strip()
        if t:
            history = list(dict.fromkeys([t] + settings.get_list("filter_history")))[:20]
            settings.set("filter_history", history)
            if self.box.findText(t) < 0:
                self.box.insertItem(0, t)
        self._timer.stop()
        self.changed.emit(self.box.currentText())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.closed.emit()
        else:
            super().keyPressEvent(e)


class FileView(QTreeView):
    """The grid; a selected row gets one family-gradient band across its width (as PR7-Z's list).
    Folders and audio files dropped on it are added."""

    dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)

    def drawRow(self, painter: QPainter, option, index):
        super().drawRow(painter, option, index)
        if self.selectionModel().isRowSelected(index.row(), index.parent()):
            r = QRectF(option.rect)
            r.setLeft(0)
            r.setRight(self.viewport().width())
            painter.save()
            painter.fillRect(r, theme.family_gradient(r.left(), 0, r.right(), 0, theme.LIT, 0.22))
            painter.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 1))
            painter.drawLine(QPointF(r.left(), r.top() + 0.5), QPointF(r.right(), r.top() + 0.5))
            painter.drawLine(QPointF(r.left(), r.bottom() - 0.5), QPointF(r.right(), r.bottom() - 0.5))
            painter.restore()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            e.acceptProposedAction()
            self.dropped.emit(paths)


# ---------------------------------------------------------------------------------------------- cover box
def shrink_image(data: bytes, max_side: int, quality: int = 90) -> bytes:
    """The picture scaled down so its longer side is `max_side` (never up), as JPEG (PNG stays PNG)."""
    img = QImage.fromData(data)
    if img.isNull() or max(img.width(), img.height()) <= max_side:
        return data
    img = img.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    png = tags.image_mime(data) == "image/png"
    img.save(buf, "PNG" if png else "JPEG", -1 if png else quality)
    return bytes(buf.data())


class CoverBox(QLabel):
    """The panel's cover: shows the selection's front cover; right-click for Add / Extract / Remove ...;
    an image file dropped on it replaces the cover (saved with the tag, as Mp3tag does)."""

    def __init__(self, panel: "TagPanel"):
        super().__init__()
        self.panel = panel
        self.setFixedSize(QSize(240, 240))
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.panel.cover_menu(self.mapToGlobal(pos)))
        self.restyle()

    def restyle(self):
        self.setStyleSheet(f"background: {theme.WIDGET}; border: 1px solid {theme.PANEL_EDGE}; border-radius: 6px;"
                           f" color: {theme.TEXT_DIM};")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasImage():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        for u in md.urls():
            if u.isLocalFile():
                try:
                    self.panel.set_pending_cover(Path(u.toLocalFile()).read_bytes())
                except OSError:
                    pass
                return
        if md.hasImage():
            self.panel.set_pending_cover(_qimage_bytes(md.imageData()))


def _qimage_bytes(img) -> bytes:
    img = QImage(img)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPEG", 92)
    return bytes(buf.data())


# ---------------------------------------------------------------------------------------------- the panel
class TagPanel(QScrollArea):
    """Mp3tag's tag panel: one box per field; '< keep >' when the selected files differ. Edits wait for
    Save (Ctrl+S); a changed box is marked with the accent border."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumWidth(320)
        self.setMaximumWidth(400)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(14, 8, 10, 10)
        col.setSpacing(4)
        box = QGroupBox("TAG PANEL")
        g = QGridLayout(box)
        g.setVerticalSpacing(5)
        self.fields: dict[str, QComboBox] = {}
        self.dirty: set[str] = set()
        self._filling = False
        for r, (label, name) in enumerate(PANEL_FIELDS):
            lab = QLabel(label.upper())
            lab.setProperty("role", "field")
            c = QComboBox()
            c.setEditable(True)
            c.setInsertPolicy(QComboBox.NoInsert)
            c.setObjectName(name)
            c.editTextChanged.connect(lambda _t, n=name: self._edited(n))
            self.fields[name] = c
            g.addWidget(lab, r, 0)
            g.addWidget(c, r, 1)
        g.setColumnStretch(1, 1)
        col.addWidget(box)
        cover = QGroupBox("COVER")
        cl = QVBoxLayout(cover)
        self.cover = CoverBox(self)
        cl.addWidget(self.cover, 0, Qt.AlignHCenter)
        self.cover_info = QLabel("")
        self.cover_info.setProperty("role", "dim")
        self.cover_info.setAlignment(Qt.AlignCenter)
        self.cover_info.setWordWrap(True)
        cl.addWidget(self.cover_info)
        col.addWidget(cover)
        col.addStretch(1)
        self.setWidget(inner)
        self.files: list[TagFile] = []
        self.pending_pictures: list[tags.Picture] | None = None  # None: leave the files' pictures alone
        self.shown_picture: tags.Picture | None = None
        self.max_cover = 0  # Options: shrink added covers to this many pixels (0 = as they are)
        self.show_files([])

    # ---------------------------------------------------------------------------------------- fields
    def _edited(self, name: str):
        if self._filling:
            return
        self.dirty.add(name)
        self.fields[name].setStyleSheet(f"QComboBox {{ border: 1px solid {theme.ACCENT}; }}")
        self.changed.emit()

    @property
    def has_changes(self) -> bool:
        return bool(self.dirty) or self.pending_pictures is not None

    def show_files(self, files: list[TagFile]):
        """Fill the boxes from the selection: the common value, or '< keep >' where they differ."""
        self._filling = True
        self.files = files
        self.dirty.clear()
        self.pending_pictures = None
        for _, name in PANEL_FIELDS:
            c = self.fields[name]
            c.setStyleSheet("")
            c.clear()
            c.setEnabled(bool(files))
            values = list(dict.fromkeys(f.get(name) for f in files))
            c.addItems([KEEP, BLANK] + [v for v in values if v])
            if not files:
                c.setEditText("")
            elif len(values) == 1:
                c.setEditText(values[0])
            else:
                c.setEditText(KEEP)
        self._filling = False
        self._show_cover()

    def changes(self) -> dict[str, list[str] | None]:
        """The edited fields: a value, None to remove (empty or '< blank >'); '< keep >' changes nothing."""
        out = {}
        for name in self.dirty:
            text = self.fields[name].currentText()
            if text == KEEP:
                continue
            out[name] = None if text in ("", BLANK) else text.split(SEP)
        return out

    # ---------------------------------------------------------------------------------------- cover
    def _show_cover(self):
        pics = self.pending_pictures
        if pics is not None:
            pic = pics[0] if pics else None
            self._paint_cover(pic, "No cover (on save)" if not pic else None)
            return
        # Compared by their fingerprints: only the one cover shown is read from its file.
        keys = {(m.sha1 if m else None) for m in (f.front_meta() for f in self.files)}
        if not self.files:
            self._paint_cover(None, "")
        elif len(keys) > 1:
            self._paint_cover(None, KEEP)
        else:
            pics = self.files[0].load_pictures()
            front = next((p for p in pics if p.type == tags.FRONT), pics[0] if pics else None)
            self._paint_cover(front, "No cover")

    def _paint_cover(self, pic: tags.Picture | None, text: str | None):
        self.shown_picture = pic
        if pic is None:
            self.cover.setPixmap(QPixmap())
            self.cover.setText(text or "")
            self.cover_info.setText("")
            return
        pm = QPixmap()
        pm.loadFromData(pic.data)
        if pm.isNull():
            self.cover.setPixmap(QPixmap())
            self.cover.setText("Unreadable picture")
        else:
            self.cover.setPixmap(pm.scaled(234, 234, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        info = tags.picture_info(pic)
        if self.pending_pictures is not None:
            info += "  (on save)"
        self.cover_info.setText(info)

    def set_pending_cover(self, data: bytes | None):
        """Replace the selection's cover with this picture (None: remove all pictures), on Save."""
        if not self.files:
            return
        if data is not None and self.max_cover:
            data = shrink_image(data, self.max_cover)
        self.pending_pictures = [tags.Picture(data, type=tags.FRONT)] if data else []
        self._show_cover()
        self.changed.emit()

    def cover_menu(self, at):
        m = QMenu(self)
        have = self.shown_picture is not None
        m.addAction("Add cover...", self.add_cover).setEnabled(bool(self.files))
        m.addAction("Extract cover...", self.extract_cover).setEnabled(have)
        m.addAction("Resize cover...", self.resize_cover).setEnabled(have)
        m.addAction("Remove cover", lambda: self.set_pending_cover(None)).setEnabled(bool(self.files))
        m.addSeparator()
        m.addAction("Copy cover", self.copy_cover).setEnabled(have)
        m.addAction("Paste cover", self.paste_cover).setEnabled(
            bool(self.files) and QGuiApplication.clipboard().mimeData().hasImage())
        m.exec(at)

    def add_cover(self):
        start = os.path.dirname(self.files[0].path) if self.files else ""
        path, _ = QFileDialog.getOpenFileName(self, "Add cover", start, "Images (*.jpg *.jpeg *.png *.gif *.bmp *.webp)")
        if path:
            self.set_pending_cover(Path(path).read_bytes())

    def extract_cover(self):
        pic = self.shown_picture
        if not pic:
            return
        ext = {"image/png": ".png", "image/gif": ".gif", "image/bmp": ".bmp", "image/webp": ".webp"}.get(pic.mime, ".jpg")
        start = os.path.join(os.path.dirname(self.files[0].path), "folder" + ext) if self.files else "folder" + ext
        path, _ = QFileDialog.getSaveFileName(self, "Extract cover", start, f"Image (*{ext})")
        if path:
            Path(path).write_bytes(pic.data)

    def resize_cover(self):
        pic = self.shown_picture
        if not pic:
            return
        w, h = tags.image_size(pic.data)
        side, ok = QInputDialog.getInt(self, "Resize cover", f"Longer side in pixels (now {max(w, h)}):",
                                       min(max(w, h), 1000) if w else 600, 50, 10000, 50)
        if ok:
            self.pending_pictures = [tags.Picture(shrink_image(pic.data, side), type=pic.type, desc=pic.desc)]
            self._show_cover()
            self.changed.emit()

    def copy_cover(self):
        if self.shown_picture:
            QGuiApplication.clipboard().setImage(QImage.fromData(self.shown_picture.data))

    def paste_cover(self):
        img = QGuiApplication.clipboard().image()
        if not img.isNull():
            self.set_pending_cover(_qimage_bytes(img))

    def restyle(self):
        self.cover.restyle()
        for name in self.dirty:
            self.fields[name].setStyleSheet(f"QComboBox {{ border: 1px solid {theme.ACCENT}; }}")


# ---------------------------------------------------------------------------------------------- the section
# Menus: (text with shortcut after a tab, slot name); "-" is a separator. Undo shows Ctrl+Z but is the window's
# action (one Undo for every section); Help is the window's.
MENUS = {
    "&File": [("Change &Directory...\tCtrl+D", "open_dir"), ("&Add Directory...\tCtrl+Shift+D", "add_dir"),
              ("&Refresh\tF5", "refresh"), "-", ("&Save Tag\tCtrl+S", "save"), ("Remo&ve Tag\tCtrl+R", "remove_tag"),
              ("&Undo\tCtrl+Z", "undo"), "-", ("&Export...\tCtrl+E", "export_files"),
              ("Create &Playlist...\tCtrl+L", "create_playlist"), "-", ("&Options...\tCtrl+O", "options")],
    "&Edit": [("Select &All\tCtrl+A", "select_all"), ("&Invert Selection", "invert_selection"), "-",
              ("&Copy Tag\tCtrl+C", "copy_tag"), ("&Paste Tag\tCtrl+V", "paste_tag"), "-",
              ("Remove from &List\tDel", "remove_from_list")],
    "&View": [("&Tag Panel\tF6", "toggle_panel"), ("&Extended Tags...\tAlt+T", "extended_tags"), "-",
              ("&Filter\tF3", "toggle_filter")],
    "&Convert": [("&Tag - Filename\tAlt+1", "tag_to_filename"), ("&Filename - Tag\tAlt+2", "filename_to_tag"),
                 ("Te&xt file - Tag\tAlt+3", "text_to_tag"), ("Tag - T&ag\tAlt+5", "tag_to_tag"), "-",
                 ("Auto-&numbering Wizard...\tCtrl+K", "auto_number")],
    "&Actions": [("&Actions...\tAlt+6", "run_actions"), ("Actions (&Quick)...\tAlt+7", "quick_action"), "-",
                 ("&Case Conversion...", "quick_case"), ("&Replace...", "quick_replace"),
                 ("Replace with Regular E&xpression...", "quick_regexp"), ("Re&move Fields...", "quick_remove")],
    "Tag &Sources": [("&MusicBrainz...\tCtrl+I", "musicbrainz"), ("&Discogs...", "discogs"), "-",
                     ("&Cover Art Archive (cover only)...", "cover_only")],
    "E&xtras": [("&Add Cover...", "add_cover"), ("E&xtract Cover...", "extract_cover"),
                ("&Resize Cover...", "resize_cover"), ("Re&move Cover", "remove_cover")],
}
NO_KEY_HERE = {"undo"}          # shown in the menu, but the key is the window's
TOOLBAR_SLOTS = {"opendir": "open_dir", "adddir": "add_dir", "save": "save", "removetag": "remove_tag",
                 "undo": "undo", "musicbrainz": "musicbrainz", "cover": "cover_only", "tag2file": "tag_to_filename",
                 "file2tag": "filename_to_tag", "text2tag": "text_to_tag", "tag2tag": "tag_to_tag",
                 "number": "auto_number", "actions": "run_actions"}
# the window's own actions whose keys this section's menus use
WINDOW_KEYS_TAKEN = ("add_files", "start", "remove")


class TagsPage(QWidget):
    def __init__(self, window, client=None):
        super().__init__()
        self.window = window
        self.client = client  # the MusicBrainz client (tests pass one with recorded answers)
        self.discogs_client = None  # made on first use with the token from Options
        self._library = False  # the file cache: opened on first use
        self._restored = False
        self.folder = ""
        self.copied: dict[str, list[str]] | None = None
        self._copied_pictures: list = []
        self.actions_by_slot: dict[str, QAction] = {}
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.menubar = QMenuBar()
        self.menubar.setNativeMenuBar(False)
        for title, items in MENUS.items():
            m = self.menubar.addMenu(title)
            for it in items:
                if it == "-":
                    m.addSeparator()
                    continue
                text, slot = it
                text, _, sc = text.partition("\t")
                a = QAction(text, self)
                if sc:
                    a.setShortcut(QKeySequence(sc))
                    if slot in NO_KEY_HERE:
                        a.setShortcut(QKeySequence())
                        a.setText(f"{text}\t{sc}")
                    a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
                    self.addAction(a)           # the key works while the focus is anywhere in the section
                a.triggered.connect(lambda _c=False, n=slot: getattr(self, n)())
                self.actions_by_slot[slot] = a
                m.addAction(a)
        col.addWidget(self.menubar)
        self.toolbar = Toolbar()
        for key, button in self.toolbar.keys.items():
            if key not in TOOLBAR_SLOTS:
                button.setEnabled(False)
        self.toolbar.triggered.connect(lambda n: getattr(self, TOOLBAR_SLOTS[n])() if n in TOOLBAR_SLOTS else None)
        col.addWidget(self.toolbar)
        self.split = QSplitter(Qt.Horizontal)
        self.panel = TagPanel()
        self.panel.max_cover = settings.get_int("cover_max_side", 0)
        self.panel.changed.connect(self._update_title)
        self.split.addWidget(self.panel)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(4, 8, 16, 6)
        self.view = FileView()
        self.view.setRootIsDecorated(False)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setUniformRowHeights(True)
        self.view.setIconSize(QSize(18, 18))
        self.view.setSortingEnabled(True)
        self.model = FileModel()
        self.view.setModel(self.model)
        self.view.header().setSortIndicator(-1, Qt.AscendingOrder)
        widths = settings.get_list("column_widths") or [250, 190, 110, 120, 60, 60, 150, 70, 90, 120, 100]
        for i, w in enumerate(widths[:len(COLUMNS) - 1]):
            self.view.header().resizeSection(i, int(w))
        self.view.header().setSectionResizeMode(QHeaderView.Interactive)
        self.view.header().setStretchLastSection(True)
        self.view.selectionModel().selectionChanged.connect(self._selection_changed)
        self.view.dropped.connect(lambda paths: self.load(paths, add=True))
        self.view.doubleClicked.connect(lambda _i: self.panel.fields["TITLE"].setFocus())
        self.filter_bar = FilterBar()
        self.filter_bar.changed.connect(self.apply_filter)
        self.filter_bar.closed.connect(self.toggle_filter)
        self.filter_bar.setVisible(False)
        rl.addWidget(self.filter_bar)
        rl.addWidget(self.view)
        self.split.addWidget(right)
        self.split.setStretchFactor(1, 1)
        col.addWidget(self.split, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(16, 2, 16, 6)
        self.status = [QLabel(""), QLabel(""), QLabel(""), QLabel("")]
        for lab, stretch in zip(self.status, (0, 0, 0, 1)):
            lab.setProperty("role", "dim")
            bar.addWidget(lab, stretch)
            bar.addSpacing(18)
        self.unsaved = QLabel("")
        self.unsaved.setProperty("role", "error")
        bar.addWidget(self.unsaved)
        col.addLayout(bar)
        self._update_title()

    # ---------------------------------------------------------------------------------------- in the window
    def activate(self):
        """Shown: the folders that were open last time come back (the first time only), the window's clashing keys
        rest, and the grid takes the focus so the menus' keys work at once."""
        if not self._restored:
            self._restored = True
            if not self.model.all_rows:
                last = [p for p in settings.get_list("open_paths") if isinstance(p, str) and os.path.exists(p)]
                if last:
                    self.load(last)
        self.view.setFocus()

    def open_paths(self, paths: list[str]):
        """Files and folders from Explorer's "Tag with PR7-H" (or another launch): they become the list, as
        Mp3tag's own Explorer item does."""
        self._restored = True
        if paths:
            self.load(paths)

    def tags_changed(self, paths: list[str]):
        """The window put tags back (Undo), or the MUSIC section saved: rows of those files are read again."""
        self._reload([TagFile(path=p, kind="") for p in paths])
        self.panel.show_files(self.selected())

    def files_moved(self, pairs):
        """Renamed elsewhere (a batch, its Undo): the rows follow their files."""
        self._renamed(list(pairs))

    def shutdown(self):
        """The window is closing: unsaved edits are offered, the cache closes, the columns are remembered."""
        self._confirm_discard()
        if self._library:
            self._library.close()
            self._library = False
        settings.set("column_widths", [self.view.header().sectionSize(i) for i in range(len(COLUMNS) - 1)])

    # ---------------------------------------------------------------------------------------- loading
    def _scan(self, paths: list[str]) -> list[str]:
        sub = settings.get_bool("subdirectories", True)
        out = []
        for p in paths:
            if os.path.isdir(p):
                if sub:
                    for root, dirs, files in os.walk(p):
                        dirs.sort(key=str.lower)
                        out.extend(os.path.join(root, f) for f in sorted(files, key=str.lower))
                else:
                    out.extend(os.path.join(p, f) for f in sorted(os.listdir(p), key=str.lower))
            else:
                out.append(p)
        return [p for p in out if Path(p).suffix.lower() in tags.AUDIO_EXTENSIONS and os.path.isfile(p)]

    def load(self, paths: list[str], add: bool = False):
        """Change Directory (replace the list) or Add Directory (add to it), as Mp3tag does."""
        if not self._confirm_discard():
            return
        files = self._scan(paths)
        have = {os.path.normcase(t.path) for t in self.model.all_rows} if add else set()
        rows, failed = [], 0
        self.read_count = 0
        for i, p in enumerate(files):
            if os.path.normcase(p) in have:
                continue
            try:
                rows.append(self._read(p))
            except (tags.UnsupportedFile, OSError):
                failed += 1
            if i % 50 == 49:
                self.status[3].setText(f"Reading {i + 1} of {len(files)} ({self.read_count} new or changed) ...")
                QApplication.processEvents()
        if self.library:
            self.library.commit()
        if add:
            self.model.add_rows(rows)
        else:
            self.model.set_rows(rows)
            folder = paths[0] if len(paths) == 1 and os.path.isdir(paths[0]) else os.path.dirname(paths[0]) if paths else ""
            self.folder = folder
            if folder:
                settings.set("last_dir", folder)
        sources = [os.path.abspath(p) for p in paths]
        if add:
            sources = settings.get_list("open_paths") + sources
        settings.set("open_paths", list(dict.fromkeys(sources)))
        self.status[3].setText(f"{failed} file(s) couldn't be read" if failed else
                               (f"{len(rows)} file(s), {self.read_count} read from disk, the rest from the cache"
                                if self.read_count < len(rows) else f"{len(rows)} file(s) read")
                               if self.library and rows else "")
        self._selection_changed()
        self._update_title()

    def open_dir(self):
        d = self.window._ask("library_folder", "Change Directory")
        if d:
            self.load([d])

    def add_dir(self):
        d = self.window._ask("library_folder", "Add Directory")
        if d:
            self.load([d], add=True)

    def refresh(self):
        if not self._confirm_discard():
            return
        rows = []
        for i, t in enumerate(self.model.all_rows):  # F5 reads every file again, cache or not (Mp3tag's Refresh)
            try:
                rows.append(self._read(t.path, use_cache=False))
            except (tags.UnsupportedFile, OSError):
                pass
            if i % 50 == 49:
                self.status[3].setText(f"Reading {i + 1} of {len(self.model.all_rows)} ...")
                QApplication.processEvents()
        if self.library:
            self.library.commit()
        self.model.set_rows(rows)
        self.status[3].setText("")
        self._selection_changed()

    # ---------------------------------------------------------------------------------------- the cache
    @property
    def library(self):
        """The file cache, opened on first use; None if it can't be (then every file is read from disk)."""
        if self._library is False:
            from .cache import Library
            try:
                self._library = Library() if settings.get_bool("use_cache", True) else None
            except Exception:  # noqa: BLE001 - a cache that won't open must never stop the section
                self._library = None
        return self._library

    def _read(self, path: str, use_cache: bool = True) -> TagFile:
        """A file for the list: from the cache when it's unchanged on disk, else read (and cached), slim."""
        lib = self.library
        st = os.stat(path)
        if lib and use_cache:
            tf = lib.get(path, st)
            if tf is not None:
                return tf
        tf = tags.read(path)
        self.read_count = getattr(self, "read_count", 0) + 1
        if lib:
            lib.put(tf, st)
        return tf.slim()

    # ---------------------------------------------------------------------------------------- selection
    def selected_rows(self) -> list[int]:
        return sorted(i.row() for i in self.view.selectionModel().selectedRows())

    def selected(self) -> list[TagFile]:
        return [self.model.rows[r] for r in self.selected_rows()]

    def _selection_changed(self, *_):
        files = self.selected()
        if self.panel.has_changes and self.panel.files and self.panel.files != files:
            if self._ask_save(self.panel.files):
                self._write(self.panel.files, self.panel.changes(), self.panel.pending_pictures)
                files = self.selected()
        self.panel.show_files(files)
        shown = files or self.model.rows
        n = len(files)
        total, shown_n = len(self.model.all_rows), len(self.model.rows)
        count = f"{shown_n} of {total} file(s)" if self.model.keep is not None else f"{total} file(s)"
        self.status[0].setText(f"{n} file(s) selected" if n else count)
        self.status[1].setText(fmt_length(sum(t.info.length for t in shown)) or "0:00")
        size = sum(t.size for t in shown)
        self.status[2].setText(f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{size / 1024:.0f} KB")
        self._update_title()

    def _ask_save(self, files) -> bool:
        return bool(self.window._ask("save_tags", len(files)))

    def _confirm_discard(self) -> bool:
        if self.panel.has_changes and self.panel.files:
            if self._ask_save(self.panel.files):
                self._write(self.panel.files, self.panel.changes(), self.panel.pending_pictures)
            self.panel.show_files([])
        return True

    def _update_title(self):
        """Unsaved edits in the panel show on the status line (the window's title is the whole of PR7-H's)."""
        self.unsaved.setText("UNSAVED CHANGES (CTRL+S)" if self.panel.has_changes else "")

    def select_all(self):
        self.view.selectAll()

    def invert_selection(self):
        sel = self.view.selectionModel()
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        all_rows = QItemSelection(self.model.index(0, 0), self.model.index(len(self.model.rows) - 1, len(COLUMNS) - 1))
        sel.select(all_rows, QItemSelectionModel.Toggle | QItemSelectionModel.Rows)

    def remove_from_list(self):
        rows = self.selected_rows()
        self.panel.show_files([])
        for r in reversed(rows):
            self.model.remove(r)
        self._selection_changed()

    # ---------------------------------------------------------------------------------------- writing
    def _options(self) -> tags.WriteOptions:
        return tags.WriteOptions(id3v2_version=settings.get_int("id3v2_version", 3),
                                 id3v1=settings.get_bool("id3v1", True),
                                 preserve_mtime=settings.get_bool("preserve_mtime", False))

    def _reload(self, files: list[TagFile]):
        index = {os.path.normcase(t.path): i for i, t in enumerate(self.model.rows)}
        for f in files:
            i = index.get(os.path.normcase(f.path))
            if i is None:
                continue
            try:
                self.model.replace(i, self._read(f.path, use_cache=False))
            except (tags.UnsupportedFile, OSError):
                pass
        if self.library:
            self.library.commit()

    def _step(self, step: list):
        """One Undo step, in the window's Undo (Ctrl+Z) with every other section's."""
        self.window.record_tag_step(step)
        self.window.files_changed_elsewhere(self, [getattr(x, "path", None) or x.new for x in step])

    def _write(self, files: list[TagFile], changes: dict, pictures) -> int:
        """Save `changes` (and pictures, unless None) to the files; one Undo step. Returns how many failed."""
        if not files or (not changes and pictures is None):
            return 0
        snaps, failed = [], []
        options = self._options()
        for f in files:
            try:
                snap = tags.snapshot(f.path)
                tags.save(f.path, changes, pictures, options)
                snaps.append(snap)
            except (tags.UnsupportedFile, OSError, Exception) as e:  # noqa: BLE001 - report every file's error
                failed.append(f"{f.filename}: {e}")
        if snaps:
            self._step(snaps)
        self._reload(files)
        self.panel.show_files(self.selected())
        if failed:
            self.window._ask("error", "These files couldn't be saved:\n\n" + "\n".join(failed[:20]))
        self._update_title()
        return len(failed)

    def save(self):
        files = self.panel.files or self.selected()
        n = len(files)
        failed = self._write(files, self.panel.changes(), self.panel.pending_pictures)
        if files:
            self.status[3].setText(f"Saved {n - failed} file(s)")

    def remove_tag(self, confirm: bool = True):
        files = self.selected()
        if not files:
            return
        if confirm and not self.window._ask("confirm", f"Remove the tags (and covers) from {len(files)} file(s)?"):
            return
        snaps = []
        for f in files:
            try:
                snaps.append(tags.snapshot(f.path))
                tags.remove_tags(f.path, self._options())
            except (tags.UnsupportedFile, OSError):
                pass
        self._step(snaps)
        self._reload(files)
        self.panel.show_files(self.selected())

    def undo(self):
        """File > Undo: the window's Undo (Ctrl+Z), the newest step of any section."""
        self._confirm_discard()
        self.window.undo()

    # ---------------------------------------------------------------------------------------- converters
    def _renamed(self, moves: list[tuple[str, str]]):
        """Rows whose files were renamed: read them at their new paths."""
        index = {os.path.normcase(t.path): i for i, t in enumerate(self.model.rows)}
        for old, new in moves:
            i = index.get(os.path.normcase(old))
            if self.library:
                self.library.forget(old)
            if i is not None:
                try:
                    self.model.replace(i, self._read(new, use_cache=False))
                except (tags.UnsupportedFile, OSError):
                    pass

    def apply_plan(self, planned) -> int:
        """Apply each planned file's own changes: tags and pictures first (at the file's present name), covers
        exported, then renames; all one Undo step (exported images stay). Returns how many failed."""
        from .convert import apply_renames
        step, failed, exported = [], [], 0
        options = self._options()
        for p in planned:
            if p.error or (not p.changes and p.pictures is None):
                continue
            try:
                snap = tags.snapshot(p.tf.path)
                tags.save(p.tf.path, p.changes or {}, p.pictures, options)
                step.append(snap)
            except Exception as e:  # noqa: BLE001 - report every file's error
                failed.append(f"{p.tf.filename}: {e}")
        self._reload([p.tf for p in planned if not p.error and (p.changes or p.pictures is not None)])
        for p in planned:
            for path, data in p.exports if not p.error else []:
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    Path(path).write_bytes(data)
                    exported += 1
                except OSError as e:
                    failed.append(f"{os.path.basename(path)}: {e}")
        renames = [p for p in planned if p.new and not p.error]
        if renames:
            done, errors = apply_renames(renames)
            failed += errors
            step += done
            self._renamed([(r.old, r.new) for r in done])
            self.window.files_moved_elsewhere(self, [(r.old, r.new) for r in done])
        if step:
            self._step(step)
        self.panel.show_files(self.selected())
        files = len({os.path.normcase(getattr(x, "path", getattr(x, "old", ""))) for x in step})
        self.status[3].setText(f"{files} file(s) changed" + (f", {exported} cover(s) exported" if exported else "")
                               + (f", {len(failed)} failed" if failed else ""))
        if failed:
            self.window._ask("error", "These files couldn't be changed:\n\n" + "\n".join(failed[:20]))
        return len(failed)

    # ---------------------------------------------------------------------------------------- export, playlist
    def _list_files(self, title: str):
        """The selection, in the list's order, or every file when nothing is selected."""
        self._confirm_discard()
        files = self.selected() or list(self.model.rows)
        if not files:
            self.window._ask("info", f"{title}: open a folder first.")
        return files

    def export_files(self):
        from .export_dialog import ExportDialog
        files = self._list_files("Export")
        if not files:
            return
        dlg = ExportDialog(files, self)
        self._dialog = dlg  # tests drive the open dialog
        if dlg.exec():
            self.status[3].setText(f"Exported {len(files)} file(s) to {os.path.basename(dlg.written)}")

    def create_playlist(self):
        from .export_dialog import PlaylistDialog
        files = self._list_files("Create playlist")
        if not files:
            return
        dlg = PlaylistDialog(files, self)
        self._dialog = dlg
        if dlg.exec():
            self.status[3].setText(f"Playlist {os.path.basename(dlg.path)}: {len(files)} file(s)")

    # ---------------------------------------------------------------------------------------- actions
    def apply_actions(self, chosen: list[dict], files: list[TagFile] | None = None) -> int:
        from . import actions, script
        files = files if files is not None else self.selected()
        if not chosen or not files:
            return 0
        try:
            planned = actions.plan(chosen, files)
        except script.ScriptError as e:
            self.window._ask("error", str(e))
            return 1
        if not any(p.changes or p.pictures is not None or p.exports or p.new for p in planned if not p.error):
            self.status[3].setText("The actions changed nothing")
            return 0
        return self.apply_plan(planned)

    def run_actions(self):
        from .actions_dialog import ActionsDialog
        files = self._converter_files("Actions")
        if not files:
            return
        dlg = ActionsDialog(len(files), self)
        self._dialog = dlg  # tests drive the open dialog
        if dlg.exec():
            self.apply_actions(dlg.chosen(), files)

    def quick_action(self, kind: str | None = None):
        """Actions (Quick): one action, run once and not saved, as Mp3tag's Alt+7."""
        from . import actions
        from .actions_dialog import ActionEditor, choose_type
        files = self._converter_files("Actions (Quick)")
        if not files:
            return
        kind = kind or choose_type(self)
        if not kind:
            return
        key = f"quick_{kind}"
        saved = settings.get_list(key)
        dlg = ActionEditor(saved[0] if saved and isinstance(saved[0], dict) else actions.new_action(kind), self)
        self._dialog = dlg
        if dlg.exec():
            settings.set(key, [dlg.value()])  # the form comes back filled in next time
            self.apply_actions([dlg.value()], files)

    def quick_case(self):
        self.quick_action("case")

    def quick_replace(self):
        self.quick_action("replace")

    def quick_regexp(self):
        self.quick_action("regexp")

    def quick_remove(self):
        self.quick_action("remove")

    def _converter_files(self, title: str):
        self._confirm_discard()
        files = self.selected()
        if not files:
            self.window._ask("info", f"{title}: select the files first (Ctrl+A for all).")
        return files

    def _convert(self, kind: str):
        from .convert_dialog import KINDS, ConvertDialog
        files = self._converter_files(KINDS[kind][0])
        if not files:
            return
        dlg = ConvertDialog(kind, files, self)
        self._dialog = dlg  # tests drive the open dialog
        if dlg.exec():
            self.apply_plan(dlg.planned)

    def tag_to_filename(self):
        self._convert("tag2file")

    def filename_to_tag(self):
        self._convert("file2tag")

    def text_to_tag(self):
        self._convert("text2tag")

    def tag_to_tag(self):
        self._convert("tag2tag")

    def auto_number(self):
        from .convert_dialog import AutoNumberDialog
        files = self._converter_files("Auto-numbering Wizard")
        if not files:
            return
        dlg = AutoNumberDialog(files, self)
        self._dialog = dlg
        if dlg.exec():
            self.apply_plan(dlg.planned)

    def copy_tag(self):
        f = self.selected()
        if f:
            self.copied = {k: list(v) for k, v in f[0].fields.items()}
            self._copied_pictures = list(f[0].load_pictures())
            self.status[3].setText(f"Tag of {f[0].filename} copied")

    def paste_tag(self):
        files = self.selected()
        if self.copied is None or not files:
            return
        changes = {k: None for f in files for k in f.fields}  # Mp3tag's Paste Tag replaces the whole tag
        changes.update(self.copied)
        self._write(files, changes, list(self._copied_pictures))

    # ---------------------------------------------------------------------------------------- covers
    def add_cover(self):
        self.panel.add_cover()

    def extract_cover(self):
        self.panel.extract_cover()

    def resize_cover(self):
        self.panel.resize_cover()

    def remove_cover(self):
        self.panel.set_pending_cover(None)

    # ---------------------------------------------------------------------------------------- dialogs
    def _client(self):
        if self.client is None:
            from .musicbrainz import Client
            self.client = Client()
        return self.client

    def musicbrainz(self, cover_only: bool = False):
        self._tag_source(self._client(), cover_only)

    def _discogs_client(self):
        from .. import keys
        token = keys.get("discogs")
        if not token:
            token = self.window._ask("discogs_token")
            if not token or not token.strip():
                return None
            keys.put("discogs", token.strip())
            self.discogs_client = None
        if self.discogs_client is None or self.discogs_client.token != keys.get("discogs"):
            from .discogs import Client
            self.discogs_client = Client(keys.get("discogs"))
        return self.discogs_client

    def discogs(self):
        client = self._discogs_client()
        if client is not None:
            self._tag_source(client)

    def _tag_source(self, client, cover_only: bool = False):
        """Tag Sources > MusicBrainz / Discogs: the shared dialog, on the selection (or every file shown)."""
        from .musicbrainz_dialog import MusicBrainzDialog
        name = getattr(client, "NAME", "MusicBrainz")
        files = self.selected() or list(self.model.rows)
        if not files:
            self.window._ask("info", f"{name}: open a folder and select the files of one album first.")
            return
        self._confirm_discard()
        files = [self.model.rows[i] for i in self.selected_rows()] or list(self.model.rows)
        dlg = MusicBrainzDialog(files, client, self, cover_only=cover_only, options=self._options())
        key = "mb" if name == "MusicBrainz" else name.lower()
        if dlg.cover_size.isVisibleTo(dlg) or name == "MusicBrainz":
            dlg.cover_size.setCurrentText(settings.get(f"{key}_cover_size", "1200"))
        dlg.save_cover.setChecked(settings.get_bool(f"{key}_save_cover", True))
        dlg.folder_jpg.setChecked(settings.get_bool(f"{key}_folder_jpg", False))
        self._mb_dialog = dlg  # tests drive the open dialog
        if dlg.exec() and dlg.snapshots:
            self._step(dlg.snapshots)
            self._reload(files)
            self.panel.show_files(self.selected())
            self.status[3].setText(f"{name}: {len(dlg.snapshots)} file(s) tagged")
        settings.set(f"{key}_cover_size", dlg.cover_size.currentText())
        settings.set(f"{key}_save_cover", dlg.save_cover.isChecked())
        settings.set(f"{key}_folder_jpg", dlg.folder_jpg.isChecked())

    def cover_only(self):
        self.musicbrainz(cover_only=True)

    def extended_tags(self):
        from .dialogs import ExtendedTagsDialog
        files = self.selected()
        if not files:
            return
        self._confirm_discard()
        files = self.selected()
        dlg = ExtendedTagsDialog(files, self)
        if dlg.exec():
            self._write(files, dlg.changes(), None)

    def options(self):
        from .dialogs import OptionsDialog
        dlg = OptionsDialog(self)
        if dlg.exec():
            dlg.apply()
            if self._library and not settings.get_bool("use_cache", True):
                self._library.close()
            self._library = False  # opened again (or not) by the next read, as the option says
            self.panel.max_cover = settings.get_int("cover_max_side", 0)

    def restyle(self):
        """The finish changed (View > OBSIDIAN / AURORA)."""
        self.toolbar.setStyleSheet("")
        self.panel.restyle()

    # ---------------------------------------------------------------------------------------- filter
    def apply_filter(self, text: str):
        from .filter import FilterError, compile_filter
        try:
            keep = compile_filter(text)
        except FilterError as e:
            self.filter_bar.message.setText(str(e))  # the list stays as it is until the filter makes sense
            return
        self.filter_bar.message.setText("")
        self._confirm_discard()
        self.model.set_filter(keep)
        self._selection_changed()

    def toggle_filter(self):
        """F3: show the filter bar and put the cursor in it; again (or Close / Esc): hide it, show every file."""
        if not self.filter_bar.isVisible():
            self.filter_bar.setVisible(True)
            self.filter_bar.box.setFocus()
            self.filter_bar.box.lineEdit().selectAll()
            if self.filter_bar.text().strip():
                self.apply_filter(self.filter_bar.text())
            return
        self.filter_bar.setVisible(False)
        self.filter_bar.message.setText("")
        if self.model.keep is not None:
            self._confirm_discard()
            self.model.set_filter(None)
            self._selection_changed()
        self.view.setFocus()

    def toggle_panel(self):
        self.panel.setVisible(not self.panel.isVisible())
