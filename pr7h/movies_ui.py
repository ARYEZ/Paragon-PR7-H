"""The MOVIES section, laid out the way tinyMediaManager's movie view is: the library's movies in a list on the left
(title, year, and whether each has an NFO, poster, fanart, logo), the selected movie's details on the right (poster
and plot, ids on top, then its landscape, then its fanart), and SCRAPE / EDIT / RENAME for the selected movies. The Movie Editor (the original's
MovieEditorDialog) searches TMDB, shows every field, and writes the NFO and artwork.

Fixes from the original: every field you can edit is saved (IMDB / TMDB id, sort title, set, writer, trailer were
shown but dropped), the library updates after a save without a rescan, and renaming goes through the renamer's
history, so Undo (Ctrl+Z) takes it back."""

from __future__ import annotations

import os

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QSplitter, QTableView, QTabWidget, QVBoxLayout,
                               QWidget)

from . import art, keys, media, nfo, rename, settings, theme, work
from .media_ui import (CERTIFICATIONS, GenreChips, MediaSettings, Picture, TagChips, art_url, field,
                       library_folders, set_library_folders)

FLAG_COLUMNS = ("has_nfo", "has_poster", "has_fanart", "has_logo")


class MovieModel(QAbstractTableModel):
    HEADERS = ("TITLE", "YEAR", "NFO", "POSTER", "FANART", "LOGO", "RATING")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[dict] = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        m = self.rows[index.row()]
        c = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if c == 0:
                return m["name"]
            if c == 1:
                return m.get("year") or ""
            if 2 <= c <= 5:
                return "✓" if m.get(FLAG_COLUMNS[c - 2]) else "–"
            if c == 6:
                r = float(m.get("rating") or 0)
                return f"{r:.1f}" if r else ""
        if role == Qt.ItemDataRole.ForegroundRole and 2 <= c <= 5:
            return QColor(theme.LED_ORANGE) if m.get(FLAG_COLUMNS[c - 2]) else QColor(theme.METER_RED)
        if role == Qt.ItemDataRole.TextAlignmentRole and c >= 1:
            return int(Qt.AlignmentFlag.AlignCenter)
        if role == Qt.ItemDataRole.ToolTipRole:
            return m["video_file"]
        return None


class MoviesPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.movies: list[dict] = []
        self.shown: list[dict] = []
        self.loading = False
        self._build()

    # ---------------------------------------------------------------- building
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(10)
        bar = QHBoxLayout()
        self.update_btn = QPushButton("UPDATE SOURCES")
        self.update_btn.setToolTip("Look through the library folders again for new, changed and removed movies")
        self.update_btn.clicked.connect(lambda: self.load(force=True))
        self.scrape_btn = QPushButton("SEARCH && SCRAPE")
        self.scrape_btn.setObjectName("start")
        self.scrape_btn.setToolTip("Find the selected movie on TMDB, then save its NFO and artwork (the editor)")
        self.scrape_btn.clicked.connect(self.edit_selected)
        self.rename_btn = QPushButton("RENAME")
        self.rename_btn.setToolTip("Give the selected movies (file, its NFO and artwork, and folder) the name "
                                   "“Title (Year)” from their NFO. Undo (Ctrl+Z) takes it back.")
        self.rename_btn.clicked.connect(self.rename_selected)
        self.art_btn = QPushButton("DOWNLOAD MISSING ART")
        self.art_btn.setToolTip("For the selected scraped movies: every kind of artwork they haven't got yet, from "
                                "TMDB and Fanart.tv (what's there is kept)")
        self.art_btn.clicked.connect(self.missing_art)
        self.folders_btn = QPushButton("FOLDERS")
        self.folders_btn.clicked.connect(self.settings)
        for b in (self.update_btn, self.scrape_btn, self.rename_btn, self.art_btn, self.folders_btn):
            bar.addWidget(b)
        bar.addSpacing(12)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter movies: title, year or genre")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _t: self.apply_filter())
        bar.addWidget(self.filter, 1)
        self.sort = QComboBox()
        for key, label in (("name", "Alphabetical"), ("date", "Date added"), ("year", "Year"), ("rating", "Rating")):
            self.sort.addItem(label, key)
        i = self.sort.findData(settings.get("library_sort", "name"))
        self.sort.setCurrentIndex(max(i, 0))
        self.sort.currentIndexChanged.connect(self._sort_changed)
        self.missing = QComboBox()
        for key, label in (("", "All movies"), ("has_nfo", "No NFO"), ("has_poster", "No poster"),
                           ("has_fanart", "No fanart")):
            self.missing.addItem(label, key)
        self.missing.currentIndexChanged.connect(lambda _i: self.apply_filter())
        bar.addWidget(self.missing)
        bar.addWidget(self.sort)
        lay.addLayout(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        self.model = MovieModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c, w in enumerate((0, 60, 50, 60, 60, 50, 60)):
            if c:
                self.table.setColumnWidth(c, w)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self.show_details())
        self.table.doubleClicked.connect(lambda _i: self.edit_selected())
        split.addWidget(self.table)
        split.addWidget(self._details())
        split.setSizes([620, 700])

    def _details(self) -> QWidget:
        box = QFrame()
        box.setObjectName("panel")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)
        # poster and details on top, then the landscape, then the fanart: both 16:9, sized to the room left (_fit_art)
        self.d_landscape = Picture(160, 90, "NO LANDSCAPE")     # small to start: they never make the window taller
        self.d_fanart = Picture(160, 90, "NO FANART")
        row = QHBoxLayout()
        self.d_poster = Picture(170, 250, "NO POSTER")
        row.addWidget(self.d_poster, 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        self.d_title = QLabel("NO MOVIE SELECTED")
        self.d_title.setProperty("role", "heading")
        self.d_title.setWordWrap(True)
        self.d_meta = QLabel("")
        self.d_meta.setProperty("role", "dim")
        self.d_genres = QLabel("")
        self.d_genres.setStyleSheet(f"color: {theme.LED_ORANGE};")
        self.d_plot = QLabel("")
        self.d_plot.setProperty("content", "true")       # Inter: a plot's case matters (Bebas Neue has none)
        self.d_plot.setWordWrap(True)
        self.d_plot.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.d_path = QLabel("")
        self.d_path.setProperty("content", "true")
        self.d_path.setProperty("role", "dim")
        self.d_path.setWordWrap(True)
        self.d_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.d_flags = QLabel("")
        for w in (self.d_title, self.d_meta, self.d_genres, self.d_plot):
            info.addWidget(w)
        info.addSpacing(10)
        info.addWidget(self.d_flags)
        info.addWidget(self.d_path)
        info.addStretch(1)
        row.addLayout(info, 1)
        lay.addLayout(row)
        self.d_art = QWidget()                             # the two wide pictures, one above the other
        art = QVBoxLayout(self.d_art)
        art.setContentsMargins(0, 0, 0, 0)
        art.setSpacing(10)
        art.addWidget(self.d_landscape, 0, Qt.AlignmentFlag.AlignHCenter)
        art.addWidget(self.d_fanart, 0, Qt.AlignmentFlag.AlignHCenter)
        art.addStretch(1)
        self.d_art.setMinimumSize(1, 1)                    # not 0 (= "use the layout's"): the window can shrink again
        self.d_art.installEventFilter(self)
        lay.addWidget(self.d_art, 1)
        keys_row = QHBoxLayout()
        self.edit_btn = QPushButton("OPEN EDITOR")
        self.edit_btn.clicked.connect(self.edit_selected)
        self.open_btn = QPushButton("OPEN FOLDER")
        self.open_btn.clicked.connect(self.open_folder)
        self.rescan_btn = QPushButton("RESCAN MOVIE")
        self.rescan_btn.clicked.connect(self.rescan_selected)
        self.renamer_btn = QPushButton("SEND TO RENAMER")
        self.renamer_btn.setToolTip("Add the selected movies' files to the renamer's list")
        self.renamer_btn.clicked.connect(self.send_to_renamer)
        for b in (self.edit_btn, self.open_btn, self.rescan_btn, self.renamer_btn):
            keys_row.addWidget(b)
        keys_row.addStretch(1)
        lay.addLayout(keys_row)
        return box

    # ---------------------------------------------------------------- the library
    def activate(self):
        """The section was opened: load the library the first time."""
        if not self.movies and not self.loading:
            self.load()

    def load(self, force: bool = False):
        folders = library_folders("movie")
        if not folders:
            self.window.status("No movie library folders yet: add one in FOLDERS (or File > Media Settings).")
            self.model.set_rows([])
            self.show_details()
            return
        self.loading = True
        self.update_btn.setEnabled(False)
        self.window.status("Looking through the movie library…")
        work.run(lambda: media.load_movies(folders, force), self._loaded, self._failed, owner=self)

    def _loaded(self, result):
        movies, cached = result
        self.loading = False
        self.update_btn.setEnabled(True)
        self.movies = movies
        self.apply_filter()
        self.window.status(f"{len(movies)} movie{'s' if len(movies) != 1 else ''}"
                           + (" (from the last scan: UPDATE SOURCES looks again)" if cached else ""))

    def _failed(self, msg):
        self.loading = False
        self.update_btn.setEnabled(True)
        self.window._ask("error", msg)

    def _sort_changed(self):
        settings.set("library_sort", self.sort.currentData())
        self.apply_filter()

    def apply_filter(self):
        text = self.filter.text().strip().lower()
        missing = self.missing.currentData()
        rows = []
        for m in self.movies:
            hay = " ".join([m["name"], str(m.get("year", "")), " ".join(m.get("genres", []))]).lower()
            if text and text not in hay:
                continue
            if missing and m.get(missing):
                continue
            rows.append(m)
        keep = {m["video_file"] for m in self.selected()}
        self.shown = media.sort_items(rows, self.sort.currentData())
        self.model.set_rows(self.shown)
        sel = self.table.selectionModel()
        for i, m in enumerate(self.shown):
            if m["video_file"] in keep:
                self.table.selectRow(i) if sel is None else sel.select(
                    self.model.index(i, 0), sel.SelectionFlag.Select | sel.SelectionFlag.Rows)
        self.window.count_label.setText(f"{len(self.shown)} of {len(self.movies)} movies")
        self.show_details()

    def selected(self) -> list[dict]:
        sm = self.table.selectionModel()
        if sm is None:
            return []
        return [self.shown[i.row()] for i in sorted(sm.selectedRows(), key=lambda i: i.row()) if i.row() < len(self.shown)]

    def select_video(self, video: str):
        for i, m in enumerate(self.shown):
            if os.path.normcase(m["video_file"]) == os.path.normcase(video):
                self.table.selectRow(i)
                return

    def show_details(self):
        sel = self.selected()
        m = sel[0] if sel else None
        for b in (self.edit_btn, self.open_btn, self.rescan_btn, self.renamer_btn):
            b.setEnabled(m is not None)
        if m is None:
            self.d_title.setText("NO MOVIE SELECTED" if self.movies else "NO MOVIES")
            for w in (self.d_meta, self.d_genres, self.d_plot, self.d_path, self.d_flags):
                w.setText("")
            self.d_poster.clear_picture()
            self.d_landscape.clear_picture()
            self.d_fanart.clear_picture()
            return
        self.d_title.setText(f"{m['name']} ({m['year']})" if m.get("year") else m["name"])
        meta = []
        if m.get("runtime"):
            meta.append(f"{m['runtime']} min")
        if float(m.get("rating") or 0):
            meta.append(f"★ {float(m['rating']):.1f}")
        if m.get("tmdb_id"):
            meta.append(f"TMDB {m['tmdb_id']}")
        if m.get("imdb_id"):
            meta.append(m["imdb_id"])
        if m.get("set_name"):
            meta.append(m["set_name"])
        self.d_meta.setText("   ·   ".join(meta))
        self.d_genres.setText(" / ".join(m.get("genres", [])))
        self.d_plot.setText(m.get("plot") or ("" if m.get("has_nfo") else "No NFO yet: SEARCH & SCRAPE finds the "
                                                                            "movie on TMDB."))
        self.d_path.setText(m["video_file"] + (f"   ({len(sel)} selected)" if len(sel) > 1 else ""))
        self.d_flags.setText("   ".join(f"{'✓' if m.get('has_' + k) else '✗'} {k.upper()}"
                                        for k in ("nfo", "poster", "fanart", "landscape", "logo", "clearart",
                                                  "banner", "disc")))
        self.d_poster.show_file(m.get("poster_path"))
        self.d_landscape.show_file(m.get("landscape_path"))
        self.d_fanart.show_file(m.get("fanart_path"))

    def eventFilter(self, obj, event):
        if obj is getattr(self, "d_art", None) and event.type() == QEvent.Type.Resize:
            self._fit_art()
        return super().eventFilter(obj, event)

    def _fit_art(self):
        """Landscape and fanart as large as the panel allows: each 16:9, together no taller than the room under the
        poster row."""
        room_w, room_h = self.d_art.width(), self.d_art.height()
        h = max(40, min((room_h - 10) // 2, room_w * 9 // 16))
        w = h * 16 // 9
        for pic in (self.d_landscape, self.d_fanart):
            pic.fit(w, h)

    # ---------------------------------------------------------------- actions
    def settings(self):
        dlg = MediaSettings(lambda title: self.window._ask("library_folder", title), self)
        if self.window._ask("dialog", dlg) is not False:
            media.clear_cache("movie")
            self.load(force=True)

    def edit_selected(self):
        sel = self.selected()
        if not sel:
            return
        if not keys.get("tmdb"):
            self.window._ask("error", "Searching TMDB needs your API key: add it in FOLDERS (Media Settings). It's "
                                      "free at themoviedb.org.")
            return
        m = sel[0]
        dlg = MovieEditor(m, self.window, self)
        if self.window._ask("dialog", dlg) and dlg.saved:
            self.replace(m, media.rescan_movie(dict(m, video_file=dlg.video)))

    def replace(self, old: dict, new: dict):
        for i, m in enumerate(self.movies):
            if m is old or m["video_file"] == old["video_file"]:
                self.movies[i] = new
        media.save_movie_caches(library_folders("movie"), self.movies)
        self.apply_filter()
        self.select_video(new["video_file"])

    def missing_art(self):
        sel = [m for m in self.selected() if m.get("tmdb_id")]
        if not sel:
            self.window._ask("error", "Select movies that have been scraped (their NFO has a TMDB id).")
            return
        if not keys.get("tmdb"):
            self.window._ask("error", "Artwork comes from TMDB: add your API key in File > Media Settings.")
            return
        tmdb, fanart = keys.tmdb(), keys.fanart()
        self.art_btn.setEnabled(False)
        self.window.status(f"Looking for artwork for {len(sel)} movie(s)…")

        def job():
            out = []
            for m in sel:
                out.append((m, media.download_missing_art(m, tmdb, fanart)))
            return out

        work.run(job, self._art_done, self._art_failed, owner=self)

    def _art_failed(self, msg):
        self.art_btn.setEnabled(True)
        self.window._ask("error", msg)

    def _art_done(self, results):
        self.art_btn.setEnabled(True)
        total, errors = 0, []
        for m, (written, errs) in results:
            total += len(written)
            errors += errs
            self.replace(m, media.rescan_movie(m))
        self.window.status(f"Downloaded {total} picture(s) for {len(results)} movie(s).")
        if errors:
            self.window._ask("error", "Some pictures couldn't be downloaded:\n" + "\n".join(errors[:8]))

    def rescan_selected(self):
        for m in self.selected():
            self.replace(m, media.rescan_movie(m))

    def open_folder(self):
        sel = self.selected()
        if sel:
            QDesktopServices.openUrl(QUrl.fromLocalFile(sel[0]["path"]))

    def send_to_renamer(self):
        files = [m["video_file"] for m in self.selected()]
        if files:
            self.window.open_paths(files)
            self.window.show_section("renamer")

    def rename_selected(self):
        sel = [m for m in self.selected() if m.get("has_nfo")]
        if not sel:
            self.window._ask("error", "Only movies with an NFO can be renamed from their title and year: scrape them "
                                      "first.")
            return
        pairs, moves = [], []
        for m in sel:
            p = media.movie_rename_pairs(m, {"title": m["title"], "year": m.get("year")})
            pairs += p
            if p:
                moves.append((m, p))
        if not pairs:
            self.window._ask("info", "The selected movies already have their names.")
            return
        preview = "\n".join(f"{os.path.basename(a)}  →  {os.path.basename(b)}" for a, b in pairs[:12])
        more = f"\n… and {len(pairs) - 12} more" if len(pairs) > 12 else ""
        if not self.window._ask("confirm", f"Rename {len(pairs)} file(s) and folder(s)?\n\n{preview}{more}"):
            return
        batch = rename.run(pairs)
        self.window.record_batch(batch)
        done = {os.path.normcase(a): b for a, b in batch.renamed}
        for m, p in moves:
            video, folder = m["video_file"], m["path"]
            video = done.get(os.path.normcase(video), video)
            new_folder = done.get(os.path.normcase(folder))
            if new_folder:
                video = os.path.join(new_folder, os.path.basename(video))
            self.replace(m, media.rescan_movie(dict(m, video_file=video, path=new_folder or folder)))
        if batch.errors:
            self.window._ask("error", "Some couldn't be renamed:\n" + "\n".join(f"{os.path.basename(o)}: {e}"
                                                                              for o, e in batch.errors[:8]))
        self.window.status(f"Renamed {len(batch.renamed)}: Undo (Ctrl+Z) takes it back.")


# ------------------------------------------------------------------------------------------------ the editor
class MovieEditor(QDialog):
    """One movie: search TMDB, check and change every field, choose the artwork, SAVE writes the NFO (and stream
    details), downloads the artwork and (if asked) renames the movie "Title (Year)"."""

    def __init__(self, movie: dict, window, parent=None):
        super().__init__(parent)
        self.movie, self.window = movie, window
        self.video = movie["video_file"]
        self.details: dict = {}
        self.art: dict = {}                     # kind -> TMDB path / Fanart.tv address chosen (downloaded on save)
        self.results: list[dict] = []
        self.stream: dict | None = None
        self.saved = False
        self.tmdb = keys.tmdb()
        self.setWindowTitle(f"Movie Editor - {os.path.basename(self.video)}")
        self.resize(1360, 860)
        self._build()
        self._load_existing()
        work.run(lambda: nfo.probe(self.video), self._got_stream, lambda _m: None, owner=self)

    def _build(self):
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        head = QLabel("MOVIE EDITOR")
        head.setProperty("role", "heading")
        top.addWidget(head)
        top.addSpacing(20)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Movie title…")
        self.q.returnPressed.connect(self.search)
        self.q_year = QLineEdit()
        self.q_year.setPlaceholderText("Year")
        self.q_year.setFixedWidth(70)
        self.q_year.returnPressed.connect(self.search)
        self.search_btn = QPushButton("SEARCH")
        self.search_btn.clicked.connect(self.search)
        top.addWidget(self.q, 1)
        top.addWidget(self.q_year)
        top.addWidget(self.search_btn)
        lay.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(field("Search results"))
        self.result_list = QListWidget()
        self.result_list.currentRowChanged.connect(self.choose)
        ll.addWidget(self.result_list, 1)
        self.result_note = QLabel("")
        self.result_note.setProperty("role", "dim")
        self.result_note.setWordWrap(True)
        ll.addWidget(self.result_note)
        left.setMinimumWidth(220)
        split.addWidget(left)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._info_tab(), "INFORMATION")
        self.tabs.addTab(self._extended_tab(), "EXTENDED")
        self.tabs.addTab(self._stream_tab(), "STREAM DETAILS")
        split.addWidget(self.tabs)
        split.addWidget(self._art_panel())
        split.setSizes([260, 760, 320])

        bottom = QHBoxLayout()
        self.status = QLabel("")
        self.status.setProperty("role", "dim")
        bottom.addWidget(self.status, 1)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        self.save_btn = QPushButton("SAVE")
        self.save_btn.setObjectName("start")
        self.save_btn.clicked.connect(self.save)
        bottom.addWidget(cancel)
        bottom.addWidget(self.save_btn)
        lay.addLayout(bottom)

    def _info_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setVerticalSpacing(4)
        self.f: dict[str, QWidget] = {}

        def line(key, label, row, col, span=1):
            e = QLineEdit()
            g.addWidget(field(label), row * 2, col, 1, span)
            g.addWidget(e, row * 2 + 1, col, 1, span)
            self.f[key] = e
            return e

        files = line("files", "File", 0, 0, 4)
        files.setReadOnly(True)
        line("title", "Title", 1, 0, 2)
        line("original_title", "Original title", 1, 2, 2)
        line("sort_title", "Sort title", 2, 0, 2)
        line("set_name", "Set (collection)", 2, 2, 2)
        line("tagline", "Tagline", 3, 0, 4)
        line("release_date", "Released (YYYY-MM-DD)", 4, 0)
        line("year", "Year", 4, 1)
        self.f["runtime"] = QSpinBox()
        self.f["runtime"].setRange(0, 1000)
        self.f["runtime"].setSuffix(" min")
        g.addWidget(field("Runtime"), 8, 2)
        g.addWidget(self.f["runtime"], 9, 2)
        self.f["certification"] = QComboBox()
        self.f["certification"].setEditable(True)
        self.f["certification"].addItems(CERTIFICATIONS)
        g.addWidget(field("Certification"), 8, 3)
        g.addWidget(self.f["certification"], 9, 3)
        line("director", "Director", 5, 0, 2)
        line("writers", "Writers (comma between)", 5, 2, 2)
        line("id", "TMDB id", 6, 0)
        line("imdb_id", "IMDB id", 6, 1)
        self.rating = QLabel("")
        self.rating.setProperty("role", "dim")
        g.addWidget(field("Rating"), 12, 2, 1, 2)
        g.addWidget(self.rating, 13, 2, 1, 2)
        line("trailer", "Trailer (address)", 7, 0, 4)
        g.addWidget(field("Plot"), 16, 0, 1, 4)
        self.f["overview"] = QPlainTextEdit()
        self.f["overview"].setStyleSheet("font-family: \"Inter\"; font-size: 13px;")
        g.addWidget(self.f["overview"], 17, 0, 1, 4)
        g.setRowStretch(17, 1)
        for c in range(4):
            g.setColumnStretch(c, 1)                   # four even columns
        return w

    def _extended_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(field("Genres"))
        self.genres = GenreChips()
        lay.addWidget(self.genres)
        lay.addSpacing(10)
        lay.addWidget(field("Studios"))
        self.studios = TagChips("New studio…", "No studios yet: add one below")
        lay.addWidget(self.studios)
        lay.addSpacing(10)
        lay.addWidget(field("Countries"))
        self.countries = TagChips("New country…", "No countries yet")
        lay.addWidget(self.countries)
        lay.addSpacing(10)
        lay.addWidget(field("Tags"))
        self.tags = TagChips("New tag…", "No tags yet")
        lay.addWidget(self.tags)
        lay.addSpacing(10)
        lay.addWidget(field("Cast (from TMDB)"))
        self.cast = QLabel("")
        self.cast.setWordWrap(True)
        self.cast.setProperty("role", "dim")
        lay.addWidget(self.cast)
        lay.addStretch(1)
        scroll.setWidget(w)
        return scroll

    def _stream_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.stream_label = QLabel("Reading the file with ffprobe…")
        self.stream_label.setWordWrap(True)
        self.stream_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.stream_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.stream_label, 1)
        return w

    def _art_panel(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(340)
        box = QWidget()
        scroll.setWidget(box)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 10, 0)
        self.pics: dict[str, Picture] = {}
        self.get: dict[str, QCheckBox] = {}
        for kind, (w, h) in (("poster", (170, 250)), ("fanart", (300, 130)), ("landscape", (300, 130)),
                             ("logo", (300, 70)), ("clearart", (220, 110)), ("banner", (300, 56)),
                             ("disc", (130, 130))):
            row = QHBoxLayout()
            row.addWidget(field(kind))
            row.addStretch(1)
            cb = QCheckBox("DOWNLOAD")
            cb.setChecked(True)
            row.addWidget(cb)
            lay.addLayout(row)
            pic = Picture(w, h, f"NO {kind.upper()}")
            pic.setToolTip("Click to choose another picture")
            pic.setCursor(Qt.CursorShape.PointingHandCursor)
            pic.clicked.connect(lambda k=kind: self.choose_art(k))
            lay.addWidget(pic, 0, Qt.AlignmentFlag.AlignHCenter)
            self.pics[kind], self.get[kind] = pic, cb
        lay.addSpacing(8)
        self.write_nfo = QCheckBox("WRITE THE NFO")
        self.write_nfo.setChecked(True)
        self.rename = QCheckBox("RENAME TO “TITLE (YEAR)”")
        self.rename.setToolTip("The video, the files named after it and (a movie in its own folder) the folder. "
                               "Undo (Ctrl+Z) takes it back.")
        self.rename.setChecked(settings.get_bool("movie_rename", False))
        lay.addWidget(self.write_nfo)
        lay.addWidget(self.rename)
        lay.addStretch(1)
        return scroll

    # ---------------------------------------------------------------- filling in
    def _load_existing(self):
        self.f["files"].setText(self.video)
        path = self.movie.get("nfo_path") or nfo.find_movie_nfo(self.video)
        data = nfo.parse_movie(path) if path else None
        if data and data.get("title"):
            self.details = data
            self.fill(data)
            self.result_list.addItem(QListWidgetItem(f"From the NFO: {data['title']}"))
            self.result_note.setText("Search to update it from TMDB.")
            self.q.setText(data["title"])
            self.q_year.setText(str(data.get("year") or ""))
        else:
            guess = media.parse_movie(os.path.basename(self.movie["path"]) if self.movie.get("own_folder")
                                      else os.path.basename(self.video))
            if not guess["title"]:
                guess = media.parse_movie(os.path.basename(self.video))
            self.q.setText(guess["title"])
            self.q_year.setText(guess["year"])
            self.f["title"].setText(guess["title"])
            self.f["year"].setText(guess["year"])
            if guess["title"]:
                QTimer.singleShot(0, self.search)          # no NFO: look it up straight away, as the original did
        for kind, pic in self.pics.items():
            local = self.movie.get(f"{kind}_path") or nfo.find_movie_artwork(self.video).get(kind)
            if local:
                pic.show_file(local)
                self.get[kind].setChecked(False)          # don't replace what's there unless another is chosen

    def fill(self, d: dict):
        f = self.f
        for key in ("title", "original_title", "tagline", "release_date", "director", "imdb_id", "trailer", "set_name"):
            f[key].setText(str(d.get(key) or ""))
        f["sort_title"].setText(d.get("sort_title") or "")
        f["year"].setText(str(d.get("year") or (d.get("release_date") or "")[:4]))
        f["id"].setText(str(d.get("id") or ""))
        f["writers"].setText(", ".join(d.get("writers") or ([d["writer"]] if d.get("writer") else [])))
        f["runtime"].setValue(int(d.get("runtime") or 0))
        f["certification"].setCurrentText(d.get("certification") or "")
        f["overview"].setPlainText(d.get("overview") or "")
        self.rating.setText(f"TMDB {float(d.get('vote_average') or 0):.1f}   ·   {int(d.get('vote_count') or 0)} votes")
        self.genres.set_selected(d.get("genres") or [])
        self.studios.set_names(d.get("production_companies") or [])
        self.countries.set_names(d.get("countries") or [])
        self.tags.set_names(d.get("tags") or [])
        cast = d.get("cast") or []
        self.cast.setText(", ".join(f"{a['name']} ({a.get('character') or a.get('role') or ''})".replace(" ()", "")
                                    for a in cast[:15]) or "None")

    def collect(self) -> dict:
        """The details with every field as it is in the editor."""
        d = dict(self.details)
        f = self.f
        for key in ("title", "original_title", "sort_title", "tagline", "release_date", "director", "imdb_id",
                    "trailer", "set_name"):
            d[key] = f[key].text().strip()
        d["year"] = f["year"].text().strip() or d["release_date"][:4]
        tmdb_id = f["id"].text().strip()
        d["id"] = int(tmdb_id) if tmdb_id.isdigit() else ""
        d["writers"] = [w.strip() for w in f["writers"].text().split(",") if w.strip()]
        d["runtime"] = f["runtime"].value()
        d["certification"] = f["certification"].currentText().strip()
        d["overview"] = f["overview"].toPlainText().strip()
        d["genres"] = self.genres.selected()
        d["production_companies"] = self.studios.names
        d["countries"] = self.countries.names
        d["tags"] = self.tags.names
        if not d.get("cast") and d.get("actors"):
            d["cast"] = [{"name": a["name"], "character": a.get("role", ""), "thumb": a.get("thumb", "")}
                         for a in d["actors"]]
        return d

    def _got_stream(self, info):
        self.stream = info
        info = info or (self.details.get("fileinfo") if self.details.get("fileinfo", {}).get("video") else None)
        if not info:
            self.stream_label.setText("No stream details: ffprobe isn't installed (FFmpeg), or it couldn't read the "
                                      "file.")
            return
        v = info.get("video") or {}
        lines = ["VIDEO", f"   {v.get('codec', '')}   {v.get('width', 0)} × {v.get('height', 0)}   aspect "
                          f"{v.get('aspect', '')}   {int(v.get('duration', 0)) // 60} min"]
        if info.get("audio"):
            lines.append("AUDIO")
            lines += [f"   {i}.  {a.get('language', '')}   {a.get('codec', '')}   {a.get('channels', '')} ch"
                      for i, a in enumerate(info["audio"], 1)]
        if info.get("subtitles"):
            lines.append("SUBTITLES")
            lines += [f"   {i}.  {s.get('language', '')}" for i, s in enumerate(info["subtitles"], 1)]
        self.stream_label.setText("\n".join(lines))

    # ---------------------------------------------------------------- TMDB
    def search(self):
        query = self.q.text().strip()
        if not query:
            return
        year = self.q_year.text().strip() or None
        self.result_note.setText("Searching TMDB…")
        self.search_btn.setEnabled(False)
        work.run(lambda: self.tmdb.search_movie(query, year), self._found, self._search_failed, owner=self)

    def _found(self, results):
        self.search_btn.setEnabled(True)
        self.results = results
        self.result_list.blockSignals(True)
        self.result_list.clear()
        for r in results:
            it = QListWidgetItem(f"{r['title']} ({r['year']})" if r.get("year") else r["title"])
            it.setToolTip(r.get("overview", ""))
            self.result_list.addItem(it)
        self.result_list.setCurrentRow(-1)
        self.result_list.blockSignals(False)
        self.result_note.setText(f"{len(results)} found: click one." if results else "Nothing found: try another "
                                                                                     "title, or no year.")

    def _search_failed(self, msg):
        self.search_btn.setEnabled(True)
        self.result_note.setText(msg)

    def choose(self, row: int):
        if not (0 <= row < len(self.results)):
            return
        movie_id = self.results[row]["id"]
        self.status.setText("Getting the movie's details from TMDB…")
        work.run(lambda: self.tmdb.movie(movie_id), self._chosen, self._choose_failed, owner=self)

    def _choose_failed(self, msg):
        self.status.setText(msg)

    def _chosen(self, d: dict):
        keep_trailer = self.f["trailer"].text().strip()
        self.details = d
        self.fill(d)
        if keep_trailer:
            self.f["trailer"].setText(keep_trailer)
        self.status.setText(f"{d.get('title')}: check the fields, then SAVE.")
        for kind, key in (("poster", "poster_path"), ("fanart", "backdrop_path"), ("landscape", "landscape_path"),
                          ("logo", "logo_path")):
            src = d.get(key) or (d.get("backdrop_path") if kind == "landscape" else "")
            if src:
                self.set_art(kind, src)
        # what TMDB hasn't (clearart, disc, banner; a logo for some) from Fanart.tv, picked the way tinyMediaManager
        # picks: your language, then the most liked
        want = [k for k in art.KINDS if k not in self.art and not self.movie.get(f"has_{k}")]
        if want and d.get("id"):
            tmdb, fanart, movie_id = self.tmdb, keys.fanart(), d["id"]
            work.run(lambda: art.pick_all("movie", movie_id, tmdb, fanart, want), self._picked, lambda _m: None,
                     owner=self)

    def _picked(self, found: dict):
        for kind, src in found.items():
            if kind not in self.art and kind in self.pics:
                self.set_art(kind, src)

    def set_art(self, kind: str, src: str):
        self.art[kind] = src
        self.get[kind].setChecked(True)
        self.pics[kind].show_url(art_url(src, "w342" if kind == "poster" else "w500"))

    def choose_art(self, kind: str):
        movie_id = self.collect().get("id")
        if not movie_id:
            self.window._ask("info", "Search and choose the movie first: its pictures come from TMDB.")
            return
        from .artwork_ui import ImageChooser
        dlg = ImageChooser("movie", movie_id, kind, self.f["title"].text(), self)
        if self.window._ask("dialog", dlg) and dlg.chosen:
            self.set_art(kind, dlg.chosen)

    # ---------------------------------------------------------------- saving
    def save(self):
        d = self.collect()
        if not d.get("title"):
            self.window._ask("error", "The movie needs a title.")
            return
        settings.set("movie_rename", self.rename.isChecked())
        art = {k: v for k, v in self.art.items() if self.get[k].isChecked()}
        video, own = self.video, bool(self.movie.get("own_folder", True))
        write_nfo = self.write_nfo.isChecked()
        self.save_btn.setEnabled(False)
        self.status.setText("Saving…")
        work.run(lambda: media.save_movie(video, d, art, own, write_nfo),
                 lambda r: self._saved(d, r), self._save_failed, owner=self)

    def _save_failed(self, msg):
        self.save_btn.setEnabled(True)
        self.status.setText(msg)
        self.window._ask("error", msg)

    def _saved(self, d, result):
        written, errors = result
        self.saved = True
        if self.rename.isChecked():
            m = dict(self.movie, video_file=self.video)
            pairs = media.movie_rename_pairs(m, d)
            if pairs:
                batch = rename.run(pairs)
                self.window.record_batch(batch)
                done = {os.path.normcase(a): b for a, b in batch.renamed}
                video = done.get(os.path.normcase(self.video), self.video)
                new_folder = done.get(os.path.normcase(os.path.dirname(self.video)))
                if new_folder:
                    video = os.path.join(new_folder, os.path.basename(video))
                self.video = video
                errors += [f"{os.path.basename(o)}: {e}" for o, e in batch.errors]
        if errors:
            self.window._ask("error", f"Saved {len(written)} file(s), but:\n" + "\n".join(errors[:8]))
        self.window.status(f"{d['title']}: saved {len(written)} file(s).")
        self.accept()
