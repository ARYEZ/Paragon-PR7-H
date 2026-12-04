"""The image chooser (the original's ImageChooserDialog): every picture TMDB or Fanart.tv has of one kind, as a grid
of small copies loaded in the background; click one, SELECT. `chosen` is then the TMDB path or Fanart.tv address."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QListView, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

from . import art, keys, theme, work
from .scrapers import download

# the grid's tiles: (width, height) of the small copies
TILES = {"poster": (150, 225), "seasonposter": (150, 225), "logo": (220, 86), "clearart": (220, 124),
         "disc": (170, 170), "banner": (330, 61), "fanart": (260, 146), "landscape": (260, 146),
         "characterart": (170, 170)}
MAX_TILES = 60


class ImageChooser(QDialog):
    def __init__(self, media_type: str, tmdb_id, kind: str, title: str, parent=None, tvdb_id=None, season=None):
        super().__init__(parent)
        self.media_type, self.tmdb_id, self.kind = media_type, tmdb_id, kind
        self.tvdb_id, self.season = tvdb_id, season
        self.chosen = ""
        self.found: list[dict] = []
        self.loaded = False
        self.setWindowTitle(f"Choose {art.TITLES.get(kind, kind)} - {title}")
        self.resize(1200, 800)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("SOURCE"))
        self.source = QComboBox()
        for s in art.sources(kind):
            self.source.addItem({"tmdb": "TMDB", "fanart": "Fanart.tv"}[s], s)
        self.source.currentIndexChanged.connect(lambda _i: self.load())
        top.addWidget(self.source)
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        top.addWidget(self.note, 1)
        lay.addLayout(top)
        w, h = TILES.get(kind, (200, 200))
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setIconSize(QSize(w, h))
        self.grid.setGridSize(QSize(w + 20, h + 40))
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setWordWrap(True)
        self.grid.itemSelectionChanged.connect(lambda: self.select_btn.setEnabled(bool(self.grid.selectedItems())))
        self.grid.itemDoubleClicked.connect(lambda _it: self.select())
        lay.addWidget(self.grid, 1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        self.select_btn = QPushButton("SELECT")
        self.select_btn.setObjectName("start")
        self.select_btn.setEnabled(False)
        self.select_btn.clicked.connect(self.select)
        bottom.addWidget(cancel)
        bottom.addWidget(self.select_btn)
        lay.addLayout(bottom)
        self.tmdb, self.fanart = keys.tmdb(), keys.fanart()
        self.load()

    def load(self):
        source = self.source.currentData()
        self.grid.clear()
        self.found = []
        self.loaded = False
        if source == "fanart" and not self.fanart.key:
            self.note.setText("Fanart.tv needs your API key: add it in File > Media Settings (it's free at "
                              "fanart.tv/get-an-api-key).")
            self.loaded = True
            return
        if source == "fanart" and self.media_type != "movie" and not self.tvdb_id:
            self.note.setText("Fanart.tv finds shows by their TVDB id, and this show has none: add it in the editor.")
            self.loaded = True
            return
        self.note.setText("Loading…")
        args = (self.media_type, self.tmdb_id, self.kind, source, self.tmdb, self.fanart, self.tvdb_id, self.season)
        work.run(lambda: art.choices(*args), lambda found, s=source: self._found(s, found), self._failed, owner=self)

    def _failed(self, msg):
        self.note.setText(msg)
        self.loaded = True

    def _found(self, source, found):
        if source != self.source.currentData():
            return
        self.found = found[:MAX_TILES]
        self.loaded = True
        self.note.setText(f"{len(found)} found" + (f" (the first {MAX_TILES} shown)" if len(found) > MAX_TILES else "")
                          if found else "Nothing from this source: try the other one.")
        blank = QPixmap(self.grid.iconSize())
        blank.fill(Qt.GlobalColor.transparent)
        for i, c in enumerate(self.found):
            it = QListWidgetItem(QIcon(blank), c["caption"])
            it.setData(Qt.ItemDataRole.UserRole, c["path"])
            it.setToolTip(c["path"])
            it.setForeground(Qt.GlobalColor.lightGray if theme.FINISH == "obsidian" else Qt.GlobalColor.darkGray)
            self.grid.addItem(it)
            work.run(lambda u=c["thumb"]: download(u), lambda data, row=i, s=source: self._thumb(s, row, data),
                     lambda _m: None, owner=self)

    def _thumb(self, source, row, data):
        if source != self.source.currentData() or row >= self.grid.count():
            return
        pix = QPixmap()
        pix.loadFromData(data)
        if not pix.isNull():
            size = self.grid.iconSize()
            canvas = QPixmap(size)
            canvas.fill(Qt.GlobalColor.transparent)
            from PySide6.QtGui import QPainter
            scaled = pix.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p = QPainter(canvas)
            p.drawPixmap((size.width() - scaled.width()) // 2, (size.height() - scaled.height()) // 2, scaled)
            p.end()
            self.grid.item(row).setIcon(QIcon(canvas))

    def select(self):
        items = self.grid.selectedItems()
        if items:
            self.chosen = items[0].data(Qt.ItemDataRole.UserRole)
            self.accept()
