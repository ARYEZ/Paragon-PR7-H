"""The TV SHOWS section, the way tinyMediaManager shows TV: shows, their seasons and episodes in a tree (with which
have NFOs, posters, thumbs), the selected one's details on the right; SEARCH & SCRAPE (the TV Editor), SCRAPE
EPISODES (every episode at once: NFO, thumb, and the name "Show - S01E02 - Title" if asked), RENAME EPISODES,
DOWNLOAD MISSING ART. The TV Editor is the original's TVEditorDialog: the show's fields and artwork, and every
episode's, saved together."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import art, keys, media, nfo, rename, settings, theme, tv, work
from .media_ui import (CERTIFICATIONS, GenreChips, MediaSettings, Picture, TagChips, WideArt, art_url, field,
                       library_folders)

STATUSES = ["", "Returning Series", "Continuing", "Ended", "Canceled", "In Production", "Planned"]
ROLE = Qt.ItemDataRole.UserRole


def _flag(on: bool) -> str:
    return "✓" if on else "–"


class TVPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.shows: list[dict] = []
        self.loading = False
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(10)
        bar = QHBoxLayout()
        self.update_btn = QPushButton("UPDATE SOURCES")
        self.update_btn.clicked.connect(lambda: self.load(force=True))
        self.scrape_btn = QPushButton("SEARCH && SCRAPE")
        self.scrape_btn.setObjectName("start")
        self.scrape_btn.setToolTip("Find the selected show on TMDB, check its fields and episodes, save (the editor)")
        self.scrape_btn.clicked.connect(self.edit_selected)
        self.episodes_btn = QPushButton("SCRAPE EPISODES")
        self.episodes_btn.setToolTip("For the selected scraped shows: every episode's NFO and thumb from TMDB at once "
                                     "(and the name “Show - S01E02 - Title” when RENAME is ticked)")
        self.episodes_btn.clicked.connect(self.scrape_episodes)
        self.rename_box = QCheckBox("RENAME")
        self.rename_box.setToolTip("SCRAPE EPISODES also renames the episodes (Undo (Ctrl+Z) takes it back)")
        self.rename_box.setChecked(settings.get_bool("tv_rename", False))
        self.rename_box.toggled.connect(lambda on: settings.set("tv_rename", on))
        self.rename_btn = QPushButton("RENAME EPISODES")
        self.rename_btn.setToolTip("Name the selected shows' episodes “Show - S01E02 - Title” from their NFOs")
        self.rename_btn.clicked.connect(self.rename_selected)
        self.art_btn = QPushButton("DOWNLOAD MISSING ART")
        self.art_btn.clicked.connect(self.missing_art)
        self.folders_btn = QPushButton("FOLDERS")
        self.folders_btn.clicked.connect(self.settings)
        for b in (self.update_btn, self.scrape_btn, self.episodes_btn, self.rename_box, self.rename_btn, self.art_btn,
                  self.folders_btn):
            bar.addWidget(b)
        bar.addSpacing(12)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter shows")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _t: self.fill_tree())
        bar.addWidget(self.filter, 1)
        self.sort = QComboBox()
        for key, label in (("name", "Alphabetical"), ("date", "Date added"), ("year", "Year"), ("rating", "Rating")):
            self.sort.addItem(label, key)
        self.sort.setCurrentIndex(max(self.sort.findData(settings.get("library_sort", "name")), 0))
        self.sort.currentIndexChanged.connect(self._sort_changed)
        bar.addWidget(self.sort)
        lay.addLayout(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["TITLE", "EPISODES", "NFO", "POSTER", "FANART", "THUMB"])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        hh = self.tree.header()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setStretchLastSection(False)
        for c, w in ((1, 80), (2, 50), (3, 60), (4, 60), (5, 60)):
            self.tree.setColumnWidth(c, w)
        self.tree.itemSelectionChanged.connect(self.show_details)
        self.tree.currentItemChanged.connect(lambda *_: self.show_details())
        self.tree.itemDoubleClicked.connect(lambda _i, _c: self.edit_selected())
        split.addWidget(self.tree)
        split.addWidget(self._details())
        split.setSizes([640, 680])

    def _details(self):
        box = QFrame()
        box.setObjectName("panel")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)
        # as MOVIES: poster and details on top, then the landscape (an episode's thumb), then the fanart
        row = QHBoxLayout()
        self.d_poster = Picture(170, 250, "NO POSTER")
        row.addWidget(self.d_poster, 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        self.d_title = QLabel("NO SHOW SELECTED")
        self.d_title.setProperty("role", "heading")
        self.d_title.setWordWrap(True)
        self.d_meta = QLabel("")
        self.d_meta.setProperty("role", "dim")
        self.d_meta.setWordWrap(True)
        self.d_genres = QLabel("")
        self.d_genres.setStyleSheet(f"color: {theme.LED_ORANGE};")
        self.d_plot = QLabel("")
        self.d_plot.setProperty("content", "true")       # Inter: a plot's case matters (Bebas Neue has none)
        self.d_plot.setWordWrap(True)
        self.d_flags = QLabel("")
        self.d_flags.setWordWrap(True)
        self.d_path = QLabel("")
        self.d_path.setProperty("content", "true")
        self.d_path.setProperty("role", "dim")
        self.d_path.setWordWrap(True)
        for w in (self.d_title, self.d_meta, self.d_genres, self.d_plot):
            info.addWidget(w)
        info.addSpacing(10)
        info.addWidget(self.d_flags)
        info.addWidget(self.d_path)
        info.addStretch(1)
        row.addLayout(info, 1)
        lay.addLayout(row)
        self.d_art = WideArt()
        self.d_landscape, self.d_fanart = self.d_art.landscape, self.d_art.fanart
        lay.addWidget(self.d_art, 1)
        keys_row = QHBoxLayout()
        self.edit_btn = QPushButton("OPEN EDITOR")
        self.edit_btn.clicked.connect(self.edit_selected)
        self.open_btn = QPushButton("OPEN FOLDER")
        self.open_btn.clicked.connect(self.open_folder)
        self.rescan_btn = QPushButton("RESCAN SHOW")
        self.rescan_btn.clicked.connect(self.rescan_selected)
        self.renamer_btn = QPushButton("SEND TO RENAMER")
        self.renamer_btn.clicked.connect(self.send_to_renamer)
        for b in (self.edit_btn, self.open_btn, self.rescan_btn, self.renamer_btn):
            keys_row.addWidget(b)
        keys_row.addStretch(1)
        lay.addLayout(keys_row)
        return box

    # ---------------------------------------------------------------- the library
    def activate(self):
        if not self.shows and not self.loading:
            self.load()

    def load(self, force: bool = False):
        folders = library_folders("tv")
        if not folders:
            self.window.status("No TV library folders yet: add one in FOLDERS (or File > Media Settings).")
            self.shows = []
            self.fill_tree()
            return
        self.loading = True
        self.update_btn.setEnabled(False)
        self.window.status("Looking through the TV library…")
        work.run(lambda: tv.load_shows(folders, force), self._loaded, self._failed, owner=self)

    def _loaded(self, result):
        shows, cached = result
        self.loading = False
        self.update_btn.setEnabled(True)
        self.shows = shows
        self.fill_tree()
        eps = sum(s["episode_count"] for s in shows)
        self.window.status(f"{len(shows)} show(s), {eps} episode(s)" + (" (from the last scan: UPDATE SOURCES looks "
                                                                          "again)" if cached else ""))

    def _failed(self, msg):
        self.loading = False
        self.update_btn.setEnabled(True)
        self.window._ask("error", msg)

    def _sort_changed(self):
        settings.set("library_sort", self.sort.currentData())
        self.fill_tree()

    def fill_tree(self):
        text = self.filter.text().strip().lower()
        keep = {s["path"] for s in self.selected_shows()}
        self.tree.clear()
        shown = [s for s in self.shows if not text or text in f"{s['name']} {s.get('year', '')}".lower()]
        orange, red = QColor(theme.LED_ORANGE), QColor(theme.METER_RED)

        def flags(item, values):
            for c, on in values.items():
                if on is None:
                    continue
                item.setText(c, _flag(on))
                item.setForeground(c, orange if on else red)
                item.setTextAlignment(c, Qt.AlignmentFlag.AlignCenter)

        for s in media.sort_items(shown, self.sort.currentData()):
            top = QTreeWidgetItem([f"{s['name']} ({s['year']})" if s.get("year") else s["name"],
                                   f"{s['episodes_with_nfo']}/{s['episode_count']}"])
            top.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
            top.setData(0, ROLE, ("show", s["path"]))
            flags(top, {2: s["has_nfo"], 3: s["has_poster"], 4: s["has_fanart"]})
            for season in s["seasons"]:
                eps = [e for e in s["episodes"] if e["season"] == season]
                si = QTreeWidgetItem([("Specials" if season == 0 else f"Season {season}"), str(len(eps))])
                si.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
                si.setData(0, ROLE, ("season", s["path"], season))
                flags(si, {3: s["season_posters"].get(str(season), False)})
                for e in eps:
                    label = (f"E{e['episode']:02d}  " if e["episode"] else "") + (e["title"] or os.path.basename(e["file"]))
                    ei = QTreeWidgetItem([label])
                    ei.setData(0, ROLE, ("episode", s["path"], e["file"]))
                    ei.setToolTip(0, e["file"])
                    flags(ei, {2: e["has_nfo"], 5: e["has_thumb"]})
                    si.addChild(ei)
                top.addChild(si)
            self.tree.addTopLevelItem(top)
            if s["path"] in keep:
                top.setSelected(True)
        self.window.count_label.setText(f"{len(shown)} of {len(self.shows)} shows")
        self.show_details()

    def _show(self, path) -> dict | None:
        return next((s for s in self.shows if s["path"] == path), None)

    def selected_shows(self) -> list[dict]:
        out = []
        for it in self.tree.selectedItems():
            d = it.data(0, ROLE)
            s = self._show(d[1]) if d else None
            if s and s not in out:
                out.append(s)
        return out

    def select_show(self, path: str):
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, ROLE)[1] == path:
                self.tree.setCurrentItem(it)
                return

    def show_details(self):
        items = self.tree.selectedItems()
        cur = self.tree.currentItem()
        item = cur if cur is not None and cur.isSelected() else (items[0] if items else None)
        d = item.data(0, ROLE) if item is not None else None      # the one last clicked, with Ctrl-click too
        s = self._show(d[1]) if d else None
        for b in (self.edit_btn, self.open_btn, self.rescan_btn, self.renamer_btn):
            b.setEnabled(s is not None)
        if s is None:
            self.d_title.setText("NO SHOW SELECTED" if self.shows else "NO SHOWS")
            for w in (self.d_meta, self.d_genres, self.d_plot, self.d_flags, self.d_path):
                w.setText("")
            self.d_poster.clear_picture()
            self.d_art.clear()
            return
        if d[0] == "episode":
            e = next((e for e in s["episodes"] if e["file"] == d[2]), None)
            if e:
                self.d_title.setText(f"{s['name']}  S{e['season']:02d}E{e['episode']:02d}  {e['title']}")
                self.d_meta.setText(f"Aired {e['aired']}" if e.get("aired") else "")
                self.d_genres.setText("")
                self.d_plot.setText(e.get("plot", ""))
                self.d_flags.setText(f"{'✓' if e['has_nfo'] else '✗'} NFO   {'✓' if e['has_thumb'] else '✗'} THUMB")
                self.d_path.setText(e["file"])
                self.d_poster.show_file(s.get("poster_path"))
                self.d_landscape.show_file(e["thumb_path"] or s.get("landscape_path"))   # the episode's own still
                self.d_fanart.show_file(s.get("fanart_path"))
                return
        self.d_title.setText(f"{s['name']} ({s['year']})" if s.get("year") else s["name"])
        meta = [f"{s['episode_count']} episodes", f"{len(s['seasons'])} season(s)"]
        if s.get("status"):
            meta.append(s["status"])
        if float(s.get("rating") or 0):
            meta.append(f"★ {float(s['rating']):.1f}")
        if s.get("networks"):
            meta.append(", ".join(s["networks"]))
        if s.get("tmdb_id"):
            meta.append(f"TMDB {s['tmdb_id']}")
        if s.get("tvdb_id"):
            meta.append(f"TVDB {s['tvdb_id']}")
        self.d_meta.setText("   ·   ".join(meta))
        self.d_genres.setText(" / ".join(s.get("genres", [])))
        self.d_plot.setText(s.get("plot") or ("" if s["has_nfo"] else "No tvshow.nfo yet: SEARCH & SCRAPE finds the "
                                                                       "show on TMDB."))
        self.d_flags.setText("   ".join(f"{'✓' if s.get('has_' + k) else '✗'} {k.upper()}"
                                        for k in ("nfo", "poster", "fanart", "landscape", "logo", "banner",
                                                  "clearart")) +
                             f"\n{s['episodes_with_nfo']} of {s['episode_count']} episodes have an NFO")
        self.d_path.setText(s["path"])
        self.d_poster.show_file(s.get("poster_path"))
        self.d_landscape.show_file(s.get("landscape_path"))
        self.d_fanart.show_file(s.get("fanart_path"))

    # ---------------------------------------------------------------- actions
    def settings(self):
        dlg = MediaSettings(lambda title: self.window._ask("library_folder", title), self)
        if self.window._ask("dialog", dlg) is not False:
            media.clear_cache("tv")
            self.load(force=True)

    def _need_key(self) -> bool:
        if keys.get("tmdb"):
            return False
        self.window._ask("error", "TV shows come from TMDB: add your API key in FOLDERS (Media Settings). It's free "
                                  "at themoviedb.org.")
        return True

    def edit_selected(self):
        sel = self.selected_shows()
        if not sel or self._need_key():
            return
        dlg = TVEditor(sel[0], self.window, self)
        if self.window._ask("dialog", dlg) and dlg.saved:
            self.replace(sel[0])

    def replace(self, s: dict):
        new = tv.show_entry(s["path"]) or s
        self.shows = [new if x["path"] == s["path"] else x for x in self.shows]
        tv.save_show_caches(library_folders("tv"), self.shows)
        self.fill_tree()
        self.select_show(s["path"])

    def rescan_selected(self):
        for s in self.selected_shows():
            self.replace(s)

    def open_folder(self):
        sel = self.selected_shows()
        if sel:
            QDesktopServices.openUrl(QUrl.fromLocalFile(sel[0]["path"]))

    def send_to_renamer(self):
        files = []
        items = self.tree.selectedItems()
        for it in items:
            d = it.data(0, ROLE)
            s = self._show(d[1])
            if d[0] == "episode":
                files.append(d[2])
            elif d[0] == "season":
                files += [e["file"] for e in s["episodes"] if e["season"] == d[2]]
            else:
                files += [e["file"] for e in s["episodes"]]
        if files:
            self.window.open_paths(list(dict.fromkeys(files)))
            self.window.show_section("renamer")

    def _run_rename(self, pairs):
        batch = rename.run(pairs)
        return batch

    def scrape_episodes(self):
        sel = [s for s in self.selected_shows() if s.get("tmdb_id")]
        if not sel:
            self.window._ask("error", "Select shows that have been scraped (their tvshow.nfo has a TMDB id): SEARCH & "
                                      "SCRAPE first.")
            return
        if self._need_key():
            return
        do_rename = self.rename_box.isChecked()
        tmdb = keys.tmdb()
        self.episodes_btn.setEnabled(False)
        self.window.status(f"Scraping the episodes of {len(sel)} show(s)…")

        def job():
            out = []
            for s in sel:
                details = {"id": s["tmdb_id"], "title": s["name"]}
                out.append((s, tv.scrape_episodes(s, details, tmdb, do_rename, run_rename=rename.run)))
            return out

        work.run(job, self._episodes_done, self._episodes_failed, owner=self)

    def _episodes_failed(self, msg):
        self.episodes_btn.setEnabled(True)
        self.window._ask("error", msg)

    def _episodes_done(self, results):
        self.episodes_btn.setEnabled(True)
        lines, errors = [], []
        for s, r in results:
            if r["batch"] is not None:
                self.window.record_batch(r["batch"])
            lines.append(f"{s['name']}: {r['matched']} matched" + (f", {len(r['unmatched'])} not on TMDB"
                                                                  if r["unmatched"] else ""))
            errors += r["errors"]
            self.replace(s)
        self.window.status("  ·  ".join(lines))
        if errors:
            self.window._ask("error", "Some files couldn't be written:\n" + "\n".join(errors[:8]))

    def rename_selected(self):
        pairs = []
        for s in self.selected_shows():
            for e in s["episodes"]:
                if e["has_nfo"] and e["episode"]:
                    pairs += tv.episode_rename_pairs(e["file"], s["name"], e["season"], e["episode"], e["title"])
        if not pairs:
            self.window._ask("info", "Nothing to rename: the selected shows' episodes with NFOs already have their "
                                     "names.")
            return
        preview = "\n".join(f"{os.path.basename(a)}  →  {os.path.basename(b)}" for a, b in pairs[:12])
        more = f"\n… and {len(pairs) - 12} more" if len(pairs) > 12 else ""
        if not self.window._ask("confirm", f"Rename {len(pairs)} file(s)?\n\n{preview}{more}"):
            return
        batch = rename.run(pairs)
        self.window.record_batch(batch)
        for s in self.selected_shows():
            self.replace(s)
        if batch.errors:
            self.window._ask("error", "Some couldn't be renamed:\n" + "\n".join(f"{os.path.basename(o)}: {e}"
                                                                              for o, e in batch.errors[:8]))
        self.window.status(f"Renamed {len(batch.renamed)}: Undo (Ctrl+Z) takes it back.")

    def missing_art(self):
        sel = [s for s in self.selected_shows() if s.get("tmdb_id")]
        if not sel:
            self.window._ask("error", "Select shows that have been scraped (their tvshow.nfo has a TMDB id).")
            return
        if self._need_key():
            return
        tmdb, fanart = keys.tmdb(), keys.fanart()
        self.art_btn.setEnabled(False)

        def job():
            out = []
            for s in sel:
                missing = [k for k in tv.SHOW_KINDS if not s.get(f"has_{k}")]
                chosen = art.pick_all("tv", s["tmdb_id"], tmdb, fanart, missing, tvdb_id=s.get("tvdb_id"))
                season_art = {}
                need = [n for n in s["seasons"] if not s["season_posters"].get(str(n))]
                if need:
                    details = tmdb.tv(s["tmdb_id"])
                    season_art = {x["season_number"]: x["poster_path"] for x in details.get("seasons", [])
                                  if x["season_number"] in need and x.get("poster_path")}
                out.append((s, tv.save_show(s["path"], {}, chosen, season_art, write_nfo=False)))
            return out

        work.run(job, self._art_done, self._art_failed, owner=self)

    def _art_failed(self, msg):
        self.art_btn.setEnabled(True)
        self.window._ask("error", msg)

    def _art_done(self, results):
        self.art_btn.setEnabled(True)
        total, errors = 0, []
        for s, (written, errs) in results:
            total += len(written)
            errors += errs
            self.replace(s)
        self.window.status(f"Downloaded {total} picture(s).")
        if errors:
            self.window._ask("error", "Some pictures couldn't be downloaded:\n" + "\n".join(errors[:8]))


# ------------------------------------------------------------------------------------------------ the editor
EP_FIELDS = ("title", "season", "episode", "aired", "rating", "runtime", "directors", "writers", "guests", "plot")


class TVEditor(QDialog):
    """One show: search TMDB, the show's fields, artwork and season posters, and every episode (matched by season
    and episode, each one's fields to check), saved together."""

    def __init__(self, show: dict, window, parent=None):
        super().__init__(parent)
        self.show_entry, self.window = show, window
        self.details: dict = {}
        self.art: dict = {}
        self.season_art: dict = {}
        self.results: list[dict] = []
        self.tmdb_eps: dict[str, dict] = {}          # file -> TMDB episode (matched)
        self.eps: dict[str, dict] = {}               # file -> what the episode fields say
        self.current = None
        self.saved = False
        self.tmdb = keys.tmdb()
        for e in show["episodes"]:
            self.eps[e["file"]] = self._from_file(e)
        self.setWindowTitle(f"TV Show Editor - {show['name']}")
        self.resize(1440, 900)
        self._build()
        self._load_existing()

    @staticmethod
    def _from_file(e: dict) -> dict:
        d = {"title": e["title"], "season": e["season"], "episode": e["episode"], "aired": e.get("aired", ""),
             "rating": 0.0, "runtime": 0, "directors": "", "writers": "", "guests": "", "plot": e.get("plot", ""),
             "still_path": ""}
        if e.get("nfo_path"):
            p = nfo.parse_episode(e["nfo_path"]) or {}
            d.update({"rating": p.get("vote_average", 0.0), "runtime": p.get("runtime", 0),
                      "directors": ", ".join(p.get("directors", [])), "writers": ", ".join(p.get("writers", [])),
                      "guests": ", ".join(g["name"] for g in p.get("guest_stars", []))})
        return d

    # ---------------------------------------------------------------- building
    def _build(self):
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        head = QLabel("TV SHOW EDITOR")
        head.setProperty("role", "heading")
        top.addWidget(head)
        top.addSpacing(20)
        self.q = QLineEdit()
        self.q.setPlaceholderText("TV show title…")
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
        self.tabs.addTab(self._info_tab(), "SHOW")
        self.tabs.addTab(self._extended_tab(), "EXTENDED")
        self.tabs.addTab(self._episodes_tab(), "EPISODES")
        split.addWidget(self.tabs)
        split.addWidget(self._art_panel())
        split.setSizes([240, 840, 340])
        bottom = QHBoxLayout()
        self.status = QLabel("")
        self.status.setProperty("role", "dim")
        bottom.addWidget(self.status, 1)
        self.write_nfo = QCheckBox("TVSHOW.NFO")
        self.write_nfo.setChecked(True)
        self.write_eps = QCheckBox("EPISODE NFOS AND THUMBS")
        self.write_eps.setChecked(True)
        self.rename = QCheckBox("RENAME EPISODES")
        self.rename.setToolTip("“Show - S01E02 - Title”, with their NFOs, thumbs and subtitles. Undo (Ctrl+Z) takes it "
                               "back.")
        self.rename.setChecked(settings.get_bool("tv_rename", False))
        for w in (self.write_nfo, self.write_eps, self.rename):
            bottom.addWidget(w)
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

        folder = line("folder", "Folder", 0, 0, 4)
        folder.setReadOnly(True)
        line("title", "Title", 1, 0, 2)
        line("original_title", "Original title", 1, 2, 2)
        line("sort_title", "Sort title", 2, 0, 2)
        line("tagline", "Tagline", 2, 2, 2)
        line("first_air_date", "Premiered (YYYY-MM-DD)", 3, 0)
        line("year", "Year", 3, 1)
        self.f["status"] = QComboBox()
        self.f["status"].setEditable(True)
        self.f["status"].addItems(STATUSES)
        g.addWidget(field("Status"), 6, 2)
        g.addWidget(self.f["status"], 7, 2)
        self.f["certification"] = QComboBox()
        self.f["certification"].setEditable(True)
        self.f["certification"].addItems(CERTIFICATIONS)
        g.addWidget(field("Certification"), 6, 3)
        g.addWidget(self.f["certification"], 7, 3)
        line("id", "TMDB id", 4, 0)
        line("tvdb_id", "TVDB id", 4, 1)
        line("imdb_id", "IMDB id", 4, 2)
        self.rating = QLabel("")
        self.rating.setProperty("role", "dim")
        g.addWidget(field("Rating"), 8, 3)
        g.addWidget(self.rating, 9, 3)
        g.addWidget(field("Plot"), 10, 0, 1, 4)
        self.f["overview"] = QPlainTextEdit()
        self.f["overview"].setStyleSheet("font-family: \"Inter\"; font-size: 13px;")
        g.addWidget(self.f["overview"], 11, 0, 1, 4)
        g.setRowStretch(11, 1)
        for c in range(4):
            g.setColumnStretch(c, 1)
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
        lay.addWidget(field("Networks / studios"))
        self.networks = TagChips("New network or studio…", "No network yet: add one below")
        lay.addWidget(self.networks)
        lay.addSpacing(10)
        lay.addWidget(field("Created by"))
        self.creators = TagChips("New name…", "Nobody yet")
        lay.addWidget(self.creators)
        lay.addSpacing(10)
        lay.addWidget(field("Cast (from TMDB)"))
        self.cast = QLabel("")
        self.cast.setWordWrap(True)
        self.cast.setProperty("role", "dim")
        lay.addWidget(self.cast)
        lay.addStretch(1)
        scroll.setWidget(w)
        return scroll

    def _episodes_tab(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        self.ep_table = QTableWidget(0, 4)
        self.ep_table.setHorizontalHeaderLabels(["S", "E", "TITLE", "FILE"])
        self.ep_table.verticalHeader().hide()
        self.ep_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.ep_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.ep_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.ep_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.ep_table.setTextElideMode(Qt.TextElideMode.ElideLeft)      # the file's name, not its folder, stays
        for c, wd in ((0, 36), (1, 36), (2, 220)):
            self.ep_table.setColumnWidth(c, wd)
        self.ep_table.currentCellChanged.connect(lambda r, _c, _pr, _pc: self.pick_episode(r))
        left.addWidget(self.ep_table, 1)
        self.ep_note = QLabel("")
        self.ep_note.setProperty("role", "dim")
        self.ep_note.setWordWrap(True)
        left.addWidget(self.ep_note)
        lay.addLayout(left, 3)
        right = QVBoxLayout()
        self.thumb = Picture(320, 180, "NO THUMB")
        right.addWidget(self.thumb, 0, Qt.AlignmentFlag.AlignHCenter)
        keys_row = QHBoxLayout()
        self.fetch_btn = QPushButton("FETCH FROM TMDB")
        self.fetch_btn.setToolTip("This episode's details from TMDB, over what the fields say")
        self.fetch_btn.clicked.connect(self.fetch_episode)
        self.capture_btn = QPushButton("CAPTURE FRAME")
        self.capture_btn.setToolTip("A frame from the video as its thumb (FFmpeg); again for another")
        self.capture_btn.clicked.connect(self.capture)
        keys_row.addWidget(self.fetch_btn)
        keys_row.addWidget(self.capture_btn)
        right.addLayout(keys_row)
        g = QGridLayout()
        self.ef: dict[str, QWidget] = {}
        self.ef["title"] = QLineEdit()
        self.ef["season"] = QSpinBox()
        self.ef["season"].setRange(0, 999)
        self.ef["episode"] = QSpinBox()
        self.ef["episode"].setRange(0, 9999)
        self.ef["aired"] = QLineEdit()
        self.ef["rating"] = QDoubleSpinBox()
        self.ef["rating"].setRange(0, 10)
        self.ef["rating"].setDecimals(1)
        self.ef["runtime"] = QSpinBox()
        self.ef["runtime"].setRange(0, 1000)
        self.ef["runtime"].setSuffix(" min")
        for k in ("directors", "writers", "guests"):
            self.ef[k] = QLineEdit()
        self.ef["plot"] = QPlainTextEdit()
        self.ef["plot"].setStyleSheet("font-family: \"Inter\"; font-size: 13px;")
        rows = [("title", "Title", 0, 0, 3), ("season", "Season", 1, 0, 1), ("episode", "Episode", 1, 1, 1),
                ("aired", "Aired", 1, 2, 1), ("rating", "Rating", 2, 0, 1), ("runtime", "Runtime", 2, 1, 1),
                ("directors", "Directors (comma between)", 3, 0, 3), ("writers", "Writers", 4, 0, 3),
                ("guests", "Guest stars", 5, 0, 3), ("plot", "Plot", 6, 0, 3)]
        for key, label, r, c, span in rows:
            g.addWidget(field(label), r * 2, c, 1, span)
            g.addWidget(self.ef[key], r * 2 + 1, c, 1, span)
            w_ = self.ef[key]
            if isinstance(w_, QLineEdit):
                w_.textEdited.connect(lambda _t: self._store_episode())
            elif isinstance(w_, QPlainTextEdit):
                w_.textChanged.connect(self._store_episode)
            else:
                w_.valueChanged.connect(lambda _v: self._store_episode())
        g.setRowStretch(13, 1)
        right.addLayout(g, 1)
        lay.addLayout(right, 2)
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
                             ("characterart", (150, 150))):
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
        self.season_box = QCheckBox("SEASON POSTERS")
        self.season_box.setToolTip("season01-poster.jpg … for the seasons you have, from TMDB")
        self.season_box.setChecked(True)
        lay.addWidget(self.season_box)
        self.season_list = QListWidget()
        self.season_list.setMaximumHeight(120)
        self.season_list.itemDoubleClicked.connect(self.choose_season_art)
        self.season_list.setToolTip("Double-click a season to choose its poster")
        lay.addWidget(self.season_list)
        lay.addStretch(1)
        return scroll

    # ---------------------------------------------------------------- filling in
    def _load_existing(self):
        s = self.show_entry
        self.f["folder"].setText(s["path"])
        data = nfo.parse_tvshow(s["nfo_path"]) if s.get("nfo_path") else None
        if data and data.get("title"):
            self.details = data
            self.fill(data)
            self.result_list.addItem(QListWidgetItem(f"From the NFO: {data['title']}"))
            self.result_note.setText("Search to update it from TMDB.")
            self.q.setText(data["title"])
            self.q_year.setText(str(data.get("year") or ""))
            if data.get("id"):
                QTimer.singleShot(0, lambda: self._load_seasons(data["id"], overwrite=False))
        else:
            guess = media.parse_movie(os.path.basename(s["path"]))
            self.q.setText(guess["title"])
            self.q_year.setText(guess["year"])
            self.f["title"].setText(guess["title"])
            if guess["title"]:
                QTimer.singleShot(0, self.search)
        for kind, pic in self.pics.items():
            local = s.get(f"{kind}_path")
            if local:
                pic.show_file(local)
                self.get[kind].setChecked(False)
        self.fill_episodes()

    def fill(self, d: dict):
        f = self.f
        for key in ("title", "original_title", "tagline", "first_air_date", "imdb_id"):
            f[key].setText(str(d.get(key) or ""))
        f["sort_title"].setText(d.get("sort_title") or "")
        f["year"].setText(str(d.get("year") or (d.get("first_air_date") or "")[:4]))
        f["id"].setText(str(d.get("id") or ""))
        f["tvdb_id"].setText(str(d.get("tvdb_id") or ""))
        f["status"].setCurrentText(d.get("status") or "")
        f["certification"].setCurrentText(d.get("certification") or "")
        f["overview"].setPlainText(d.get("overview") or "")
        self.rating.setText(f"TMDB {float(d.get('vote_average') or 0):.1f}   ·   {int(d.get('vote_count') or 0)} votes")
        self.genres.set_selected(d.get("genres") or [])
        self.networks.set_names(d.get("networks") or [])
        self.creators.set_names(d.get("creators") or [])
        cast = d.get("cast") or d.get("actors") or []
        self.cast.setText(", ".join(f"{a['name']} ({a.get('character') or a.get('role') or ''})".replace(" ()", "")
                                    for a in cast[:15]) or "None")

    def collect(self) -> dict:
        d = dict(self.details)
        f = self.f
        for key in ("title", "original_title", "sort_title", "tagline", "first_air_date", "imdb_id"):
            d[key] = f[key].text().strip()
        d["year"] = f["year"].text().strip() or d["first_air_date"][:4]
        tmdb_id = f["id"].text().strip()
        d["id"] = int(tmdb_id) if tmdb_id.isdigit() else ""
        d["tvdb_id"] = f["tvdb_id"].text().strip()
        d["status"] = f["status"].currentText().strip()
        d["certification"] = f["certification"].currentText().strip()
        d["overview"] = f["overview"].toPlainText().strip()
        d["genres"] = self.genres.selected()
        d["networks"] = self.networks.names
        d["creators"] = self.creators.names
        if not d.get("cast") and d.get("actors"):
            d["cast"] = [{"name": a["name"], "character": a.get("role", ""), "thumb": a.get("thumb", "")}
                         for a in d["actors"]]
        seasons = self.show_entry["seasons"]
        d.setdefault("number_of_seasons", len([n for n in seasons if n]))
        d.setdefault("number_of_episodes", self.show_entry["episode_count"])
        return d

    def fill_episodes(self):
        files = sorted(self.eps, key=lambda f: (self.eps[f]["season"], self.eps[f]["episode"], f))
        self.ep_files = files
        self.ep_table.blockSignals(True)
        self.ep_table.setRowCount(len(files))
        for r, fpath in enumerate(files):
            e = self.eps[fpath]
            vals = [str(e["season"]), str(e["episode"]), e["title"], os.path.relpath(fpath, self.show_entry["path"])]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c < 2:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if fpath in self.tmdb_eps:
                    it.setForeground(QColor(theme.LED_ORANGE)) if c == 2 else None
                self.ep_table.setItem(r, c, it)
        self.ep_table.blockSignals(False)
        matched = sum(1 for f in files if f in self.tmdb_eps)
        self.ep_note.setText(f"{len(files)} episode file(s)" + (f", {matched} matched on TMDB (orange)"
                                                                if self.details.get("id") else ""))
        if files:
            row = files.index(self.current) if self.current in files else 0
            self.ep_table.setCurrentCell(row, 0)
            self.pick_episode(row)

    def pick_episode(self, row: int):
        if not (0 <= row < len(getattr(self, "ep_files", []))):
            return
        self.current = None
        fpath = self.ep_files[row]
        e = self.eps[fpath]
        for k in EP_FIELDS:
            w = self.ef[k]
            w.blockSignals(True)
            if isinstance(w, QLineEdit):
                w.setText(str(e.get(k) or ""))
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(e.get(k) or "")
            elif isinstance(w, QDoubleSpinBox):
                w.setValue(float(e.get(k) or 0))
            else:
                w.setValue(int(e.get(k) or 0))
            w.blockSignals(False)
        self.current = fpath
        base = os.path.splitext(fpath)[0]
        local = next((base + s for s in ("-thumb.jpg", "-thumb.png") if os.path.isfile(base + s)), "")
        if local:
            self.thumb.show_file(local)
        elif e.get("still_path"):
            self.thumb.show_url(art_url(e["still_path"], "w300"))
        else:
            self.thumb.clear_picture()

    def _store_episode(self):
        if not self.current:
            return
        e = self.eps[self.current]
        for k in EP_FIELDS:
            w = self.ef[k]
            if isinstance(w, QLineEdit):
                e[k] = w.text().strip()
            elif isinstance(w, QPlainTextEdit):
                e[k] = w.toPlainText().strip()
            else:
                e[k] = w.value()
        row = self.ep_files.index(self.current)
        for c, v in ((0, str(e["season"])), (1, str(e["episode"])), (2, e["title"])):
            if self.ep_table.item(row, c):
                self.ep_table.item(row, c).setText(v)

    # ---------------------------------------------------------------- TMDB
    def search(self):
        query = self.q.text().strip()
        if not query:
            return
        year = self.q_year.text().strip() or None
        self.result_note.setText("Searching TMDB…")
        self.search_btn.setEnabled(False)
        work.run(lambda: self.tmdb.search_tv(query, year), self._found, self._search_failed, owner=self)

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
        tv_id = self.results[row]["id"]
        self.status.setText("Getting the show's details from TMDB…")
        work.run(lambda: self.tmdb.tv(tv_id), self._chosen, lambda m: self.status.setText(m), owner=self)

    def _chosen(self, d: dict):
        self.details = d
        self.fill(d)
        self.status.setText(f"{d.get('title')}: matching the episodes…")
        for kind, key in (("poster", "poster_path"), ("fanart", "backdrop_path"), ("logo", "logo_path")):
            if d.get(key):
                self.set_art(kind, d[key])
        want = [k for k in tv.SHOW_KINDS if k not in self.art and not self.show_entry.get(f"has_{k}")]
        if want:
            tmdb, fanart, tv_id, tvdb = self.tmdb, keys.fanart(), d["id"], d.get("tvdb_id")
            work.run(lambda: art.pick_all("tv", tv_id, tmdb, fanart, want, tvdb_id=tvdb), self._picked,
                     lambda _m: None, owner=self)
        self._season_posters(d)
        self._load_seasons(d["id"], overwrite=False)

    def _picked(self, found: dict):
        for kind, src in found.items():
            if kind not in self.art and kind in self.pics:
                self.set_art(kind, src)

    def _season_posters(self, d: dict):
        have = set(self.show_entry["seasons"])
        self.season_art = {s["season_number"]: s["poster_path"] for s in d.get("seasons", [])
                           if s["season_number"] in have and s.get("poster_path")}
        self._fill_season_list()

    def _fill_season_list(self):
        self.season_list.clear()
        for n in self.show_entry["seasons"]:
            src = self.season_art.get(n)
            on_disk = self.show_entry["season_posters"].get(str(n))
            state = "chosen" if src else ("on disk" if on_disk else "none")
            it = QListWidgetItem(f"{'Specials' if n == 0 else f'Season {n}'}   ({state})")
            it.setData(ROLE, n)
            self.season_list.addItem(it)

    def _load_seasons(self, tv_id, overwrite: bool):
        numbers = [e["season"] for e in self.eps.values() if e["episode"]]
        if not numbers:
            return
        tmdb = self.tmdb
        work.run(lambda: tv.fetch_seasons(tmdb, tv_id, numbers), lambda s: self._seasons(s, overwrite),
                 lambda m: self.status.setText(m), owner=self)

    def _seasons(self, seasons: dict, overwrite: bool):
        entries = [{"file": f, "season": e["season"], "episode": e["episode"]} for f, e in self.eps.items()]
        self.tmdb_eps = tv.match(entries, seasons)
        for f, ep in self.tmdb_eps.items():
            self._apply_tmdb(f, ep, overwrite)
        self.fill_episodes()
        self.status.setText(f"{len(self.tmdb_eps)} of {len(self.eps)} episode(s) matched on TMDB: check, then SAVE.")

    def _apply_tmdb(self, f: str, ep: dict, overwrite: bool):
        """TMDB's episode into the fields: only empty ones (scraping), or all (FETCH FROM TMDB), as in the original."""
        e = self.eps[f]
        vals = {"title": ep.get("name", ""), "aired": ep.get("air_date", ""), "plot": ep.get("overview", ""),
                "rating": round(float(ep.get("vote_average") or 0), 1), "runtime": int(ep.get("runtime") or 0)}
        if "directors" in ep:
            vals["directors"] = ", ".join(ep.get("directors", []))
            vals["writers"] = ", ".join(ep.get("writers", []))
            vals["guests"] = ", ".join(g["name"] for g in ep.get("guest_stars", [])[:10])
        for k, v in vals.items():
            if overwrite or not e.get(k):
                e[k] = v
        e["still_path"] = ep.get("still_path", "") or e.get("still_path", "")

    def fetch_episode(self):
        if not self.current:
            return
        tv_id = self.collect().get("id")
        if not tv_id:
            self.window._ask("info", "Search and choose the show first (SHOW tab).")
            return
        e = self.eps[self.current]
        f, s, n = self.current, int(e["season"]), int(e["episode"])
        self.status.setText(f"Fetching S{s:02d}E{n:02d}…")
        tmdb = self.tmdb

        def got(ep):
            self.tmdb_eps[f] = ep
            self._apply_tmdb(f, ep, overwrite=True)
            self.fill_episodes()
            self.status.setText(f"Loaded: {ep.get('name', '')}")

        work.run(lambda: tmdb.episode(tv_id, s, n), got,
                 lambda m: self.status.setText(f"Episode not found: S{s:02d}E{n:02d} ({m})"), owner=self)

    def capture(self):
        if not self.current:
            return
        f = self.current
        work.run(lambda: tv.capture_frame(f), lambda p: (self.thumb.show_file(p), self.status.setText(
            "Frame captured: click again for another")), lambda m: self.window._ask("error", m), owner=self)

    def set_art(self, kind: str, src: str):
        self.art[kind] = src
        self.get[kind].setChecked(True)
        self.pics[kind].show_url(art_url(src, "w342" if kind == "poster" else "w500"))

    def choose_art(self, kind: str):
        d = self.collect()
        if not d.get("id"):
            self.window._ask("info", "Search and choose the show first: its pictures come from TMDB.")
            return
        from .artwork_ui import ImageChooser
        dlg = ImageChooser("tv", d["id"], kind, d.get("title", ""), self, tvdb_id=d.get("tvdb_id") or None)
        if self.window._ask("dialog", dlg) and dlg.chosen:
            self.set_art(kind, dlg.chosen)

    def choose_season_art(self, item):
        d = self.collect()
        if not d.get("id"):
            return
        n = item.data(ROLE)
        from .artwork_ui import ImageChooser
        dlg = ImageChooser("tv", d["id"], "seasonposter", f"{d.get('title', '')} season {n}", self,
                           tvdb_id=d.get("tvdb_id") or None, season=n)
        if self.window._ask("dialog", dlg) and dlg.chosen:
            self.season_art[n] = dlg.chosen
            self._fill_season_list()

    # ---------------------------------------------------------------- saving
    def save(self):
        self._store_episode()
        d = self.collect()
        if not d.get("title"):
            self.window._ask("error", "The show needs a title.")
            return
        settings.set("tv_rename", self.rename.isChecked())
        art_ = {k: v for k, v in self.art.items() if self.get[k].isChecked()}
        season_art = dict(self.season_art) if self.season_box.isChecked() else {}
        folder = self.show_entry["path"]
        write_nfo, write_eps, do_rename = self.write_nfo.isChecked(), self.write_eps.isChecked(), self.rename.isChecked()
        episodes = []
        for f, e in self.eps.items():
            if not e["episode"]:
                continue
            ep = tv.episode_details(self.tmdb_eps.get(f, {}), {
                "name": e["title"], "season_number": int(e["season"]), "episode_number": int(e["episode"]),
                "air_date": e["aired"], "overview": e["plot"], "vote_average": e["rating"], "runtime": e["runtime"],
                "directors": [x.strip() for x in str(e["directors"]).split(",") if x.strip()],
                "writers": [x.strip() for x in str(e["writers"]).split(",") if x.strip()]})
            guests = [x.strip() for x in str(e["guests"]).split(",") if x.strip()]
            tm_guests = {g["name"]: g for g in self.tmdb_eps.get(f, {}).get("guest_stars", [])}
            ep["guest_stars"] = [tm_guests.get(g, g) for g in guests]
            ep["still_path"] = e.get("still_path", "")
            episodes.append((f, ep))
        show_info = {"title": d["title"], "id": d.get("id")}
        self.save_btn.setEnabled(False)
        self.status.setText("Saving…")

        def job():
            written, errors = tv.save_show(folder, d, art_, season_art, write_nfo)
            batch = None
            where = {f: f for f, _ep in episodes}
            if do_rename:
                pairs = []
                for f, ep in episodes:
                    pairs += tv.episode_rename_pairs(f, d["title"], ep["season_number"], ep["episode_number"],
                                                     ep.get("name", ""))
                if pairs:
                    batch = rename.run(pairs)
                    moved = {os.path.normcase(a): b for a, b in batch.renamed}
                    where = {f: moved.get(os.path.normcase(f), f) for f in where}
                    errors += [f"{os.path.basename(o)}: {e}" for o, e in batch.errors]
            if write_eps:
                for f, ep in episodes:
                    w, errs = tv.save_episode(where[f], ep, show_info)
                    written += w
                    errors += errs
            return written, errors, batch

        work.run(job, lambda r: self._saved(d, r), self._save_failed, owner=self)

    def _save_failed(self, msg):
        self.save_btn.setEnabled(True)
        self.status.setText(msg)
        self.window._ask("error", msg)

    def _saved(self, d, result):
        written, errors, batch = result
        self.saved = True
        if batch is not None:
            self.window.record_batch(batch)
        if errors:
            self.window._ask("error", f"Saved {len(written)} file(s), but:\n" + "\n".join(errors[:8]))
        self.window.status(f"{d['title']}: saved {len(written)} file(s).")
        self.accept()
