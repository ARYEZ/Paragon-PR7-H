"""Widgets the movie, TV and music sections share: pictures that load in the background, genre and studio chips,
the library folders dialog and the Media Settings dialog (the user's API keys, library folders, PyRenamer import)."""

from __future__ import annotations

import os
import shutil

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLayout, QLineEdit, QListWidget, QPushButton, QSizePolicy, QVBoxLayout, QWidget)
from PySide6.QtCore import QUrl

from . import keys, media, settings, theme, work
from .scrapers import TMDB, download

DEFAULT_GENRES = ["Action", "Adventure", "Animation", "Comedy", "Crime", "Documentary", "Drama", "Family", "Fantasy",
                  "History", "Horror", "Music", "Mystery", "Romance", "Science Fiction", "Thriller", "War", "Western"]
CERTIFICATIONS = ["", "G", "PG", "PG-13", "R", "NC-17", "NR", "TV-Y", "TV-Y7", "TV-G", "TV-PG", "TV-14", "TV-MA"]
LIBRARY_KINDS = {"movie": "Movie", "tv": "TV", "music": "Music"}


# ------------------------------------------------------------------------------------------------ preferences
def library_folders(kind: str, existing_only: bool = True) -> list[str]:
    paths = [p for p in settings.get_list(f"{kind}_folders") if isinstance(p, str)]
    return [p for p in paths if os.path.isdir(p)] if existing_only else paths


def set_library_folders(kind: str, paths: list[str]) -> None:
    settings.set(f"{kind}_folders", list(dict.fromkeys(paths)))


def custom_genres() -> list[str]:
    return [g for g in settings.get_list("custom_genres") if isinstance(g, str)]


def all_genres() -> list[str]:
    return DEFAULT_GENRES + sorted((g for g in custom_genres() if g.lower() not in {d.lower() for d in DEFAULT_GENRES}),
                                   key=str.lower)


def add_custom_genre(genre: str) -> str:
    """The genre as the list has it: an existing one (any case) is returned, a new one saved for every movie, show and
    album."""
    genre = genre.strip()
    for g in all_genres():
        if g.lower() == genre.lower():
            return g
    settings.set("custom_genres", custom_genres() + [genre])
    return genre


def library_sort() -> str:
    return settings.get("library_sort", "name")


def import_pyrenamer_settings() -> list[str]:
    """The original program's keys, library folders and genres, where PR7-H has none yet. Returns what was taken."""
    cfg = media.pyrenamer_config()
    took = []
    for service, name in (("tmdb", "tmdb_api_key"), ("fanart", "fanart_api_key")):
        if cfg.get(name) and not keys.get(service):
            keys.put(service, str(cfg[name]))
            took.append(f"{keys.SERVICES[service]} key")
    for kind, label in LIBRARY_KINDS.items():
        found = media.pyrenamer_folders(cfg, kind)
        have = library_folders(kind, existing_only=False)
        new = [p for p in found if p not in have]
        if new:
            set_library_folders(kind, have + new)
            took.append(f"{len(new)} {label.lower()} folder{'s' if len(new) != 1 else ''}")
    genres = [g for g in cfg.get("custom_genres", []) if isinstance(g, str)]
    have = {g.lower() for g in all_genres()}
    added = [add_custom_genre(g) for g in genres if g.strip() and g.strip().lower() not in have]
    if added:
        took.append(f"{len(added)} genre{'s' if len(added) != 1 else ''}")
    return took


def ffprobe_found() -> bool:
    return shutil.which("ffprobe") is not None


def art_url(path: str, size: str = "original") -> str:
    """A picture's address: Fanart.tv's are whole addresses already, TMDB's are paths ("/abc.jpg"). The original
    added TMDB's address to Fanart.tv's too, so a picture chosen from Fanart.tv never downloaded."""
    if not path:
        return ""
    return path if path.startswith(("http://", "https://")) else TMDB.image_url(path, size)


# ------------------------------------------------------------------------------------------------ widgets
class Picture(QLabel):
    """A picture scaled into its box (aspect kept): from a file, bytes or a web address (downloaded in the
    background). Clicking it emits `clicked`."""
    clicked = Signal()

    def __init__(self, w: int, h: int, empty: str = "NO PICTURE", parent=None):
        super().__init__(parent)
        self.setFixedSize(w, h)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty = empty
        self.source = ""
        self._pix: QPixmap | None = None
        self.setStyleSheet(f"background: {theme.WIDGET}; border: 1px solid {theme.PANEL_EDGE}; border-radius: 4px;"
                           f"color: {theme.TEXT_DIM}; font-size: 10px;")
        self.clear_picture()

    def clear_picture(self, text: str | None = None):
        self._pix = None
        self.source = ""
        self.setPixmap(QPixmap())
        self.setText(text if text is not None else self.empty)

    def _show(self, pix: QPixmap):
        if pix.isNull():
            self.clear_picture("CAN'T SHOW")
            return
        self._pix = pix
        self.setText("")
        self.setPixmap(pix.scaled(self.size() - QSize(4, 4), Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation))

    def show_bytes(self, data: bytes | None):
        pix = QPixmap()
        if data:
            pix.loadFromData(data)
        if pix.isNull():
            self.clear_picture()
        else:
            self._show(pix)

    def show_file(self, path: str | None):
        if path and os.path.isfile(path):
            self.source = path
            self._show(QPixmap(path))
        else:
            self.clear_picture()

    def fit(self, w: int, h: int):
        """A new box size (the MOVIES panel sizes its wide pictures to the room it has); the picture is scaled again."""
        if (w, h) == (self.width(), self.height()):
            return
        self.setFixedSize(max(1, w), max(1, h))
        if self._pix is not None:
            self._show(self._pix)

    def show_url(self, url: str):
        if not url:
            self.clear_picture()
            return
        self.source = url
        self.setPixmap(QPixmap())
        self.setText("LOADING…")

        def got(data, wanted=url):
            if self.source == wanted:                  # a later picture asked for meanwhile wins
                self.show_bytes(data)

        work.run(lambda: download(url), got, lambda _m: self.clear_picture("NOT FOUND"), owner=self)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)


class WideArt(QWidget):
    """The landscape over the fanart, under a details panel's poster row (MOVIES, TV SHOWS): both 16:9, as large as
    the room allows, together no taller than it. They start small and the widget's minimum is 1 x 1, so neither ever
    makes the window taller or stops it shrinking."""

    def __init__(self, top_empty: str = "NO LANDSCAPE", bottom_empty: str = "NO FANART", parent=None):
        super().__init__(parent)
        self.landscape = Picture(160, 90, top_empty)
        self.fanart = Picture(160, 90, bottom_empty)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self.landscape, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(self.fanart, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)
        self.setMinimumSize(1, 1)                       # not 0, which means "the layout's minimum"

    def resizeEvent(self, e):
        super().resizeEvent(e)
        h = max(40, min((self.height() - 10) // 2, self.width() * 9 // 16))
        for pic in (self.landscape, self.fanart):
            pic.fit(h * 16 // 9, h)

    def clear(self):
        self.landscape.clear_picture()
        self.fanart.clear_picture()


class FlowLayout(QLayout):
    """Lays its widgets out in rows, wrapping like words (Qt's flow layout example)."""

    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self.items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._layout(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self.items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _layout(self, rect, test):
        x, y, line = rect.x(), rect.y(), 0
        sp = self.spacing()
        for it in self.items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() and line > 0:
                x, y, line = rect.x(), y + line + sp, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + sp
            line = max(line, hint.height())
        return y + line - rect.y()


CHIP = (f"QPushButton {{ padding: 4px 10px; border-radius: 11px; font-size: 11px; }}"
        f"QPushButton:checked {{ background: {theme.qss_gradient(theme.LIT, 0.9)}; color: #FFFFFF;"
        f" border: 1px solid #000000; }}")


class GenreChips(QWidget):
    """Every genre as a chip to switch on or off, and "New genre…" to add one (kept for every movie and show)."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.host = QWidget()
        self.flow = FlowLayout(self.host)
        lay.addWidget(self.host)
        row = QHBoxLayout()
        self.new = QLineEdit()
        self.new.setPlaceholderText("New genre…")
        self.new.returnPressed.connect(self._add)
        add = QPushButton("+ ADD")
        add.clicked.connect(self._add)
        row.addWidget(self.new, 1)
        row.addWidget(add)
        lay.addLayout(row)
        self.buttons: dict[str, QPushButton] = {}
        self.set_selected([])

    def _rebuild(self, selected: list[str]):
        while self.flow.count():
            it = self.flow.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.buttons = {}
        names = all_genres() + [g for g in selected if g.lower() not in {a.lower() for a in all_genres()}]
        chosen = {g.lower() for g in selected}
        for g in names:
            b = QPushButton(g)
            b.setCheckable(True)
            b.setChecked(g.lower() in chosen)
            b.setStyleSheet(CHIP)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.toggled.connect(lambda _on: self.changed.emit())
            self.flow.addWidget(b)
            self.buttons[g] = b
        self.host.updateGeometry()

    def set_selected(self, genres: list[str]):
        self._rebuild(list(genres or []))

    def selected(self) -> list[str]:
        return [g for g, b in self.buttons.items() if b.isChecked()]

    def _add(self):
        text = self.new.text().strip()
        if not text:
            return
        g = add_custom_genre(text)
        sel = self.selected()
        if g not in sel:
            sel.append(g)
        self._rebuild(sel)
        self.new.clear()
        self.changed.emit()


class TagChips(QWidget):
    """A list of names as chips (click one to take it away) and an entry to add one: studios, networks, labels."""
    changed = Signal()

    def __init__(self, placeholder: str, empty: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.host = QWidget()
        self.flow = FlowLayout(self.host)
        lay.addWidget(self.host)
        self.empty = QLabel(empty)
        self.empty.setProperty("role", "dim")
        lay.addWidget(self.empty)
        row = QHBoxLayout()
        self.new = QLineEdit()
        self.new.setPlaceholderText(placeholder)
        self.new.returnPressed.connect(self._add)
        add = QPushButton("+ ADD")
        add.clicked.connect(self._add)
        row.addWidget(self.new, 1)
        row.addWidget(add)
        lay.addLayout(row)
        self.names: list[str] = []
        self.set_names([])

    def set_names(self, names: list[str]):
        self.names = [n for n in dict.fromkeys(n.strip() for n in names or []) if n]
        while self.flow.count():
            it = self.flow.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        for n in self.names:
            b = QPushButton(f"{n}  ✕")
            b.setStyleSheet(CHIP)
            b.setToolTip("Click to take it away")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, name=n: self._remove(name))
            self.flow.addWidget(b)
        self.empty.setVisible(not self.names)
        self.host.updateGeometry()

    def _remove(self, name):
        self.set_names([n for n in self.names if n != name])
        self.changed.emit()

    def _add(self):
        text = self.new.text().strip()
        if text and text.lower() not in {n.lower() for n in self.names}:
            self.set_names(self.names + [text])
            self.changed.emit()
        self.new.clear()


# ------------------------------------------------------------------------------------------------ dialogs
class FoldersDialog(QDialog):
    """A library's folders: everything in every folder listed shows in the library together."""

    def __init__(self, kind: str, ask_folder, parent=None):
        super().__init__(parent)
        label = LIBRARY_KINDS[kind]
        self.kind, self.ask_folder = kind, ask_folder
        self.setWindowTitle(f"{label} Library Folders")
        self.resize(640, 430)
        lay = QVBoxLayout(self)
        blurb = QLabel({"movie": "Movies from every folder listed here appear together in the Movie Library. A folder "
                                 "holds a folder per movie, or the movies' files.",
                        "tv": "Shows from every folder listed here appear together in the TV Library. A folder holds "
                              "a folder per show.",
                        "music": "Artists from every folder listed here appear together in the Music Library. A "
                                 "folder holds a folder per artist, with a folder per album."}[kind])
        blurb.setWordWrap(True)
        lay.addWidget(blurb)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        add = QPushButton("ADD FOLDER")
        add.clicked.connect(self.add)
        rem = QPushButton("REMOVE")
        rem.clicked.connect(self.remove)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        done = QPushButton("DONE")
        done.clicked.connect(self.accept)
        row.addWidget(done)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        self.list.clear()
        paths = library_folders(self.kind, existing_only=False)
        for p in paths:
            self.list.addItem(p + ("" if os.path.isdir(p) else "   (not found)"))
        if not paths:
            self.list.addItem("No folders yet: click ADD FOLDER.")

    def add(self):
        p = self.ask_folder(f"Select a {LIBRARY_KINDS[self.kind]} Library Folder")
        if p:
            set_library_folders(self.kind, library_folders(self.kind, False) + [os.path.normpath(p)])
            self.refresh()

    def remove(self):
        paths = library_folders(self.kind, existing_only=False)
        row = self.list.currentRow()
        if 0 <= row < len(paths):
            del paths[row]
            set_library_folders(self.kind, paths)
            media.clear_cache()
            self.refresh()


class MediaSettings(QDialog):
    """The user's API keys and the libraries' folders."""

    def __init__(self, ask_folder, parent=None):
        super().__init__(parent)
        self.ask_folder = ask_folder
        self.setWindowTitle("Media Settings")
        self.resize(640, 470)
        lay = QVBoxLayout(self)
        head = QLabel("MEDIA MANAGER")
        head.setProperty("role", "heading")
        lay.addWidget(head)
        blurb = QLabel("Information and artwork for movies and TV shows come from TMDB (and, if you add its key, more "
                       "artwork from Fanart.tv). Both are free: make an account and ask for an API key. The keys are "
                       "yours and stay on this computer"
                       + (" (in Windows Credential Manager)." if keys.STORE == "credman" else "."))
        blurb.setWordWrap(True)
        blurb.setProperty("role", "dim")
        lay.addWidget(blurb)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.tmdb = self._key_row(form, "tmdb", "TMDB API KEY (v3)", "https://www.themoviedb.org/settings/api")
        self.fanart = self._key_row(form, "fanart", "FANART.TV API KEY (optional)", "https://fanart.tv/get-an-api-key/")
        lay.addLayout(form)
        self.show_keys = QCheckBox("SHOW THE KEYS")
        self.show_keys.toggled.connect(self._echo)
        lay.addWidget(self.show_keys)
        libs = QFormLayout()
        self.folder_labels = {}
        for kind, label in LIBRARY_KINDS.items():
            row = QHBoxLayout()
            lab = QLabel()
            lab.setProperty("role", "dim")
            btn = QPushButton("FOLDERS")
            btn.clicked.connect(lambda _c=False, k=kind: self.folders(k))
            row.addWidget(lab, 1)
            row.addWidget(btn)
            self.folder_labels[kind] = lab
            libs.addRow(f"{label.upper()} LIBRARY", row)
        lay.addLayout(libs)
        probe = QLabel("ffprobe found: stream details (codec, resolution, audio, subtitles) go into the NFOs."
                       if ffprobe_found() else
                       "ffprobe isn't installed: NFOs are written without stream details. Install FFmpeg "
                       "(winget install ffmpeg) to add them.")
        probe.setWordWrap(True)
        probe.setProperty("role", "dim")
        lay.addWidget(probe)
        imp = QPushButton("IMPORT PYRENAMER SETTINGS")
        imp.setToolTip("The original program's API keys, library folders and genres, where PR7-H has none yet")
        imp.clicked.connect(self.import_pyrenamer)
        imp.setEnabled(bool(media.pyrenamer_config()))
        lay.addWidget(imp, 0, Qt.AlignmentFlag.AlignLeft)
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        lay.addWidget(self.note)
        credit = QLabel("This product uses the TMDB API but is not endorsed or certified by TMDB.")
        credit.setProperty("role", "dim")
        lay.addWidget(credit)
        lay.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._labels()

    def _key_row(self, form, service, label, url):
        row = QHBoxLayout()
        edit = QLineEdit(keys.get(service))
        edit.setEchoMode(QLineEdit.EchoMode.Password)
        get = QPushButton("GET A KEY")
        get.setToolTip(url)
        get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
        row.addWidget(edit, 1)
        row.addWidget(get)
        form.addRow(label, row)
        return edit

    def _echo(self, on):
        mode = QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
        self.tmdb.setEchoMode(mode)
        self.fanart.setEchoMode(mode)

    def _labels(self):
        for kind, lab in self.folder_labels.items():
            paths = library_folders(kind, existing_only=False)
            if not paths:
                lab.setText("Not set")
            else:
                first = paths[0] if len(paths[0]) <= 40 else "…" + paths[0][-38:]
                lab.setText(first + (f"  (+{len(paths) - 1} more)" if len(paths) > 1 else ""))

    def folders(self, kind):
        FoldersDialog(kind, self.ask_folder, self).exec()
        self._labels()

    def import_pyrenamer(self):
        took = import_pyrenamer_settings()
        self.tmdb.setText(keys.get("tmdb"))
        self.fanart.setText(keys.get("fanart"))
        self._labels()
        self.note.setText("Imported: " + ", ".join(took) if took else "Nothing new to import.")

    def save(self):
        keys.put("tmdb", self.tmdb.text())
        keys.put("fanart", self.fanart.text())
        self.accept()


def field(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setProperty("role", "field")
    return lab


def expanding(w: QWidget) -> QWidget:
    w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    return w
