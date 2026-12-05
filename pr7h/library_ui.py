"""The FILES section, from the original's File Library: a folder's files (and its subfolders' with SUBFOLDERS),
filtered by type and name, ticked, and sent to the renamer."""

from __future__ import annotations

import os

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QRadioButton, QTableView, QVBoxLayout, QWidget)

from . import library, settings, work
from .files import human_size

COLUMNS = ["NAME", "TYPE", "SIZE", "FOLDER"]


class FileListModel(QAbstractTableModel):
    """Plain lists (the family's rule): the shown entries and the ticked paths."""

    def __init__(self):
        super().__init__()
        self.entries: list[dict] = []
        self.ticked: set[str] = set()

    def set_entries(self, entries):
        self.beginResetModel()
        self.entries = entries
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.entries)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def flags(self, index):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        return f | Qt.ItemFlag.ItemIsUserCheckable if index.column() == 0 else f

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        e = self.entries[index.row()]
        c = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return (e["name"], (e["ext"].lstrip(".").upper() or "—"), human_size(e["size"]), e["folder"])[c]
        if role == Qt.ItemDataRole.CheckStateRole and c == 0:
            return Qt.CheckState.Checked if e["path"] in self.ticked else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.TextAlignmentRole and c == 2:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ToolTipRole:
            return e["path"]
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            p = self.entries[index.row()]["path"]
            if Qt.CheckState(value) == Qt.CheckState.Checked:
                self.ticked.add(p)
            else:
                self.ticked.discard(p)
            self.dataChanged.emit(index, index, [role])
            return True
        return False

    def toggle(self, row):
        p = self.entries[row]["path"]
        self.ticked.symmetric_difference_update({p})
        i = self.index(row, 0)
        self.dataChanged.emit(i, i, [Qt.ItemDataRole.CheckStateRole])

    def tick_all(self, on: bool):
        paths = {e["path"] for e in self.entries}
        self.ticked = (self.ticked | paths) if on else (self.ticked - paths)
        if self.entries:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.entries) - 1, 0),
                                  [Qt.ItemDataRole.CheckStateRole])


class FilesPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.folder = settings.get("files_folder", "")
        self.entries: list[dict] = []
        self.loading = False
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(10)
        head = QHBoxLayout()
        self.path_label = QLabel(self.folder or "NO FOLDER CHOSEN")
        self.path_label.setProperty("content", "true")
        self.path_label.setProperty("role", "heading")
        head.addWidget(self.path_label, 1)
        self.refresh_btn = QPushButton("REFRESH")
        self.refresh_btn.clicked.connect(self.load)
        self.change_btn = QPushButton("CHANGE FOLDER")
        self.change_btn.clicked.connect(self.change_folder)
        self.open_btn = QPushButton("OPEN FOLDER")
        self.open_btn.clicked.connect(lambda: self.folder and QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder)))
        for b in (self.refresh_btn, self.change_btn, self.open_btn):
            head.addWidget(b)
        lay.addLayout(head)

        bar = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter files")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _t: self.fill())
        bar.addWidget(self.filter, 1)
        self.kinds = QButtonGroup(self)
        for key, title in library.TITLES.items():
            r = QRadioButton(title.upper())
            r.setProperty("kind", key)
            self.kinds.addButton(r)
            bar.addWidget(r)
            if key == settings.get("files_kind", "all"):
                r.setChecked(True)
        if self.kinds.checkedButton() is None:
            self.kinds.buttons()[0].setChecked(True)
        self.kinds.buttonClicked.connect(lambda b: (settings.set("files_kind", b.property("kind")), self.fill()))
        self.subfolders = QCheckBox("SUBFOLDERS")
        self.subfolders.setChecked(settings.get_bool("files_subfolders", False))
        self.subfolders.toggled.connect(lambda v: (settings.set("files_subfolders", v), self.load()))
        bar.addWidget(self.subfolders)
        lay.addLayout(bar)

        self.model = FileListModel()
        self.model.dataChanged.connect(lambda *_: self.update_counts())
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c, w in ((1, 80), (2, 100), (3, 260)):
            self.table.setColumnWidth(c, w)
        self.table.doubleClicked.connect(lambda i: self.model.toggle(i.row()))
        lay.addWidget(self.table, 1)

        foot = QHBoxLayout()
        self.count = QLabel("")
        self.count.setProperty("role", "dim")
        foot.addWidget(self.count, 1)
        self.all_btn = QPushButton("SELECT ALL")
        self.all_btn.clicked.connect(lambda: self.model.tick_all(True))
        self.none_btn = QPushButton("SELECT NONE")
        self.none_btn.clicked.connect(lambda: self.model.tick_all(False))
        self.send_btn = QPushButton("SEND TO RENAMER")
        self.send_btn.setObjectName("start")
        self.send_btn.clicked.connect(self.send)
        for b in (self.all_btn, self.none_btn, self.send_btn):
            foot.addWidget(b)
        lay.addLayout(foot)

    def kind(self) -> str:
        b = self.kinds.checkedButton()
        return b.property("kind") if b else "all"

    def activate(self):
        if self.folder and not self.entries and not self.loading:
            self.load()

    def change_folder(self):
        path = self.window._ask("library_folder", "Choose a Folder")
        if path:
            self.folder = path
            settings.set("files_folder", path)
            self.path_label.setText(path)
            self.model.ticked.clear()
            self.load()

    def load(self):
        if not self.folder or not os.path.isdir(self.folder):
            self.entries = []
            self.fill()
            return
        self.loading = True
        folder, rec = self.folder, self.subfolders.isChecked()
        work.run(lambda: library.scan_library(folder, rec), self._loaded,
                 lambda m: (setattr(self, "loading", False), self.window._ask("error", m)), owner=self)

    def _loaded(self, entries):
        self.loading = False
        self.entries = entries
        have = {e["path"] for e in entries}
        self.model.ticked &= have
        self.fill()

    def fill(self):
        self.model.set_entries(library.shown(self.entries, self.kind(), self.filter.text()))
        self.update_counts()

    def update_counts(self):
        self.count.setText(f"{len(self.model.entries)} of {len(self.entries)} files · {len(self.model.ticked)} "
                           f"selected")

    def send(self):
        ticked = [e["path"] for e in self.entries if e["path"] in self.model.ticked]
        if not ticked:
            self.window._ask("error", "Tick the files to send first (SELECT ALL ticks every file shown).")
            return
        self.window.show_section("renamer")
        self.window.open_paths(ticked)
        self.window.status(f"Added {len(ticked)} file(s) from the file library.")
