"""The MUSIC section and the music dialogs, from the original: the Tag Editor (several files, one at a time or all
together; cover art; genres and record labels as chips), Tag <-> Filename, the MusicBrainz lookup for a song and
the MusicBrainz album lookup (tracks matched to files), and the music library (artists, albums, tracks).

From the original's Tags tab, the renamer's Tags menu opens the same dialogs on the files in its list. OPEN IN TAGS
hands the files to the TAGS section (PR7-L's Mp3tag-style editor, part of PR7-H since 0.8)."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QRadioButton, QScrollArea, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import media, music, musicbrainz, rename, settings, tags, theme, work
from .files import human_size
from .media_ui import GenreChips, MediaSettings, Picture, TagChips, WideArt, field, library_folders

ROLE = Qt.ItemDataRole.UserRole
TEXT_FIELDS = [("title", 0, 0), ("artist", 1, 0), ("album", 2, 0), ("albumartist", 3, 0), ("composer", 4, 0),
               ("date", 0, 1), ("tracknumber", 1, 1), ("discnumber", 2, 1), ("bpm", 3, 1), ("mood", 4, 1),
               ("conductor", 5, 0), ("copyright", 5, 1), ("encodedby", 6, 0)]


def audio_only(files: list[str]) -> list[str]:
    return [f for f in files if tags.is_audio(f)]


# ------------------------------------------------------------------------------------------------ tag editor
class TagEditor(QDialog):
    """The original's Tag Editor: one file at a time (◀ ▶), or APPLY CHANGES TO ALL FILES; SAVE TO ALL… to choose
    which fields go to every file."""

    def __init__(self, files: list[str], window, parent=None):
        super().__init__(parent)
        self.files, self.window = files, window
        self.index = 0
        self.loaded: dict = {}
        self.cover: bytes | None = None
        self.cover_changed = False
        self.dirty: set[str] = set()
        self.saved = False
        self.setWindowTitle("Tag Editor")
        self.resize(1100, 760)
        self._build()
        self.load(0)

    def _build(self):
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.name = QLabel("")
        self.name.setProperty("role", "heading")
        top.addWidget(self.name, 1)
        self.prev_btn = QPushButton("◀ PREV")
        self.prev_btn.clicked.connect(lambda: self.go(-1))
        self.pos = QLabel("")
        self.next_btn = QPushButton("NEXT ▶")
        self.next_btn.clicked.connect(lambda: self.go(1))
        self.all_box = QCheckBox("APPLY CHANGES TO ALL FILES")
        self.all_box.setToolTip("SAVE writes the fields you changed (and the cover) to every file")
        for w in (self.prev_btn, self.pos, self.next_btn, self.all_box):
            top.addWidget(w)
            w.setVisible(len(self.files) > 1)
        lay.addLayout(top)
        body = QHBoxLayout()
        lay.addLayout(body, 1)
        left = QVBoxLayout()
        self.pic = Picture(220, 220, "NO COVER")
        left.addWidget(self.pic)
        row = QHBoxLayout()
        for text, slot in (("ADD", self.add_cover), ("REMOVE", self.remove_cover), ("SAVE", self.export_cover)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        left.addLayout(row)
        self.info = QLabel("")
        self.info.setProperty("role", "dim")
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        left.addStretch(1)
        body.addLayout(left)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        scroll.setWidget(host)
        form = QVBoxLayout(host)
        g = QGridLayout()
        self.f: dict[str, QLineEdit] = {}
        for key, r, c in TEXT_FIELDS:
            e = QLineEdit()
            e.textEdited.connect(lambda _t, k=key: self.dirty.add(k))
            g.addWidget(field(tags.LABELS[key]), r * 2, c)
            g.addWidget(e, r * 2 + 1, c)
            self.f[key] = e
        g.addWidget(field("Comment"), 14, 0, 1, 2)
        self.f["comment"] = QLineEdit()
        self.f["comment"].textEdited.connect(lambda _t: self.dirty.add("comment"))
        g.addWidget(self.f["comment"], 15, 0, 1, 2)
        g.setColumnStretch(0, 2)
        g.setColumnStretch(1, 1)
        form.addLayout(g)
        form.addWidget(field("Genre"))
        self.genres = GenreChips()
        self.genres.changed.connect(lambda: self.dirty.add("genre"))
        form.addWidget(self.genres)
        form.addWidget(field("Record label"))
        self.labels = TagChips("New record label…", "No record label yet: add one below")
        self.labels.changed.connect(lambda: self.dirty.add("publisher"))
        form.addWidget(self.labels)
        form.addStretch(1)
        body.addWidget(scroll, 1)
        bottom = QHBoxLayout()
        mb = QPushButton("MUSICBRAINZ LOOKUP")
        mb.clicked.connect(self.lookup)
        revert = QPushButton("REVERT")
        revert.clicked.connect(lambda: self.load(self.index))
        clear = QPushButton("REMOVE ALL TAGS")
        clear.clicked.connect(self.clear_tags)
        bottom.addWidget(mb)
        bottom.addWidget(revert)
        bottom.addWidget(clear)
        self.tags_btn = QPushButton("OPEN IN TAGS")
        self.tags_btn.setToolTip("Every file in the TAGS section: actions, converters, Discogs, export")
        self.tags_btn.clicked.connect(self.open_in_tags)
        bottom.addWidget(self.tags_btn)
        bottom.addStretch(1)
        self.status = QLabel("")
        self.status.setProperty("role", "dim")
        bottom.addWidget(self.status)
        self.to_all = QPushButton("SAVE TO ALL…")
        self.to_all.clicked.connect(self.save_to_all)
        self.to_all.setVisible(len(self.files) > 1)
        close = QPushButton("CLOSE")
        close.clicked.connect(self.accept)
        self.save_btn = QPushButton("SAVE TAGS")
        self.save_btn.setObjectName("start")
        self.save_btn.clicked.connect(self.save)
        bottom.addWidget(self.to_all)
        bottom.addWidget(close)
        bottom.addWidget(self.save_btn)
        lay.addLayout(bottom)

    @property
    def current(self) -> str:
        return self.files[self.index]

    def load(self, index: int):
        self.index = max(0, min(index, len(self.files) - 1))
        path = self.current
        self.name.setText(os.path.basename(path))
        self.pos.setText(f"{self.index + 1} / {len(self.files)}")
        self.prev_btn.setEnabled(self.index > 0)
        self.next_btn.setEnabled(self.index < len(self.files) - 1)
        try:
            t = tags.read_tags(path)
        except tags.TagError as e:
            self.status.setText(str(e))
            t = {}
        self.loaded = t
        for key, e in self.f.items():
            e.setText(t.get(key, ""))
        self.genres.set_selected(tags.split_multi(t.get("genre", "")))
        self.labels.set_names(tags.split_multi(t.get("publisher", "")))
        try:
            self.cover = tags.read_cover(path)
        except tags.TagError:
            self.cover = None
        self.cover_changed = False
        self.pic.show_bytes(self.cover)
        dur = int(t.get("_duration", 0))
        size = os.path.getsize(path) if os.path.isfile(path) else 0
        self.info.setText(f"{human_size(size)}   {dur // 60}:{dur % 60:02d}   {t.get('_bitrate', 0) // 1000} kbps")
        self.dirty = set()

    def go(self, step: int):
        self.load(self.index + step)

    def values(self) -> dict:
        v = {k: e.text().strip() for k, e in self.f.items()}
        v["genre"] = "; ".join(self.genres.selected())
        v["publisher"] = "; ".join(self.labels.names)
        return v

    def _write(self, files: list[str], values: dict, cover: bool) -> list[str]:
        errors, snaps = [], []
        for f in files:
            try:
                if cover:
                    tags.write_cover(f, self.cover or None, snaps)
                skipped = tags.write_tags(f, values, snaps)
                if skipped:
                    errors.append(f"{os.path.basename(f)}: can't hold {', '.join(tags.LABELS[s] for s in skipped)}")
            except tags.TagError as e:
                errors.append(str(e))
        self.window.record_tag_step(snaps)          # Undo (Ctrl+Z) puts the tags back
        return errors

    def save(self):
        everything = self.values()
        if self.all_box.isChecked() and len(self.files) > 1:
            # only what was changed goes to every file: the original wrote every field, the title too, to all
            files, values = self.files, {k: everything[k] for k in self.dirty}
        else:
            files, values = [self.current], everything
        errors = self._write(files, values, self.cover_changed)
        self.saved = True
        self.status.setText(f"Saved {len(files)} file(s)." if not errors else f"{len(errors)} problem(s)")
        if errors:
            self.window._ask("error", "\n".join(errors[:8]))
        self.load(self.index)

    def save_to_all(self):
        values = self.values()
        dlg = QDialog(self)
        dlg.setWindowTitle("Save to All Files")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(f"Write these to all {len(self.files)} files:"))
        boxes = {}
        for key in [k for k, _r, _c in TEXT_FIELDS] + ["comment", "genre", "publisher"]:
            v = values.get(key, "")
            cb = QCheckBox(f"{tags.LABELS[key]}   " + (f"= {v}" if v else "(empty: takes it away)"))
            lay.addWidget(cb)
            boxes[key] = cb
        cover_box = QCheckBox("Cover   " + ("(loaded)" if self.cover else "(none: takes it away)"))
        lay.addWidget(cover_box)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        self._save_all_dialog = (dlg, boxes, cover_box)
        if not self.window._ask("dialog", dlg):
            return
        chosen = {k: values[k] for k, cb in boxes.items() if cb.isChecked()}
        if not chosen and not cover_box.isChecked():
            self.window._ask("error", "Choose at least one field.")
            return
        errors = self._write(self.files, chosen, cover_box.isChecked())
        self.saved = True
        self.status.setText(f"Saved {len(chosen) + cover_box.isChecked()} field(s) to {len(self.files)} file(s).")
        if errors:
            self.window._ask("error", "\n".join(errors[:8]))
        self.load(self.index)

    def add_cover(self):
        path = self.window._ask("image_file")
        if path:
            with open(path, "rb") as fh:
                self.set_cover(fh.read())

    def set_cover(self, data: bytes | None):
        self.cover = data
        self.cover_changed = True
        self.pic.show_bytes(data)
        self.status.setText("SAVE TAGS puts the cover in.")

    def remove_cover(self):
        self.set_cover(None)

    def export_cover(self):
        if not self.cover:
            return
        ext = ".png" if tags.mime_of(self.cover) == "image/png" else ".jpg"
        path = self.window._ask("save_image", os.path.splitext(self.current)[0] + "_cover" + ext)
        if path:
            with open(path, "wb") as fh:
                fh.write(self.cover)

    def clear_tags(self):
        targets = self.files if self.all_box.isChecked() else [self.current]
        if not self.window._ask("confirm", f"Take every tag and the cover out of {len(targets)} file(s)?"):
            return
        snaps = []
        for f in targets:
            try:
                tags.remove_all_tags(f, snaps)
            except tags.TagError as e:
                self.window._ask("error", str(e))
        self.window.record_tag_step(snaps)
        self.saved = True
        self.load(self.index)

    def open_in_tags(self):
        """The files go to TAGS and this dialog closes (edits not yet saved are asked about first)."""
        if (self.dirty or self.cover_changed) and not self.window._ask(
                "confirm", "Your changes here aren't saved. Open the files in TAGS anyway?"):
            return
        self.accept()
        self.window.open_tags(self.files)

    def lookup(self):
        v = self.values()
        dlg = MusicBrainzDialog({"title": v["title"], "artist": v["artist"], "album": v["album"]}, self.window, self)
        if self.window._ask("dialog", dlg) and dlg.result_tags:
            for k, val in dlg.result_tags.items():
                if k in self.f and val:
                    self.f[k].setText(val)
                    self.dirty.add(k)
            if dlg.result_cover:
                self.set_cover(dlg.result_cover)


# ------------------------------------------------------------------------------------------------ tag <-> filename
class TagFilenameDialog(QDialog):
    """Tag -> Filename (rename from the tags: a batch, Undo (Ctrl+Z) takes it back) or Filename -> Tag (tags read out of
    the names), with a pattern and a preview."""

    def __init__(self, mode: str, files: list[str], window, parent=None):
        super().__init__(parent)
        self.mode, self.files, self.window = mode, files, window
        self.done_count = 0
        self.batch = None
        self.setWindowTitle("Tag → Filename" if mode == "tag_to_filename" else "Filename → Tag")
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(field("Pattern"))
        self.pattern = QComboBox()
        self.pattern.setEditable(True)
        self.pattern.addItems([p for p, _l in tags.PRESETS])
        self.pattern.setCurrentText(settings.get(f"pattern_{mode}", "%artist% - %title%"))
        self.pattern.currentTextChanged.connect(lambda _t: self.timer.start())
        row.addWidget(self.pattern, 1)
        lay.addLayout(row)
        hint = QLabel("Placeholders: " + "  ".join(f"%{p}%" for p in tags.PLACEHOLDERS) +
                      ("   (%track% is two digits)" if mode == "tag_to_filename" else ""))
        hint.setProperty("role", "dim")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["FILE", "NEW NAME" if mode == "tag_to_filename" else "TAGS"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)
        bottom = QHBoxLayout()
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        bottom.addWidget(self.note, 1)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        self.apply_btn = QPushButton("RENAME FILES" if mode == "tag_to_filename" else "WRITE TAGS")
        self.apply_btn.setObjectName("start")
        self.apply_btn.clicked.connect(self.apply)
        bottom.addWidget(cancel)
        bottom.addWidget(self.apply_btn)
        lay.addLayout(bottom)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.preview)
        self.preview()

    def preview(self):
        pattern = self.pattern.currentText()
        rows = []
        if self.mode == "tag_to_filename":
            pairs = dict(tags.rename_pairs(self.files, pattern))
            for f in self.files:
                rows.append((os.path.basename(f), os.path.basename(pairs[f]) if f in pairs else "(stays)"))
            self.pairs = list(pairs.items())
            names = [os.path.basename(b).lower() for _a, b in self.pairs]
            dupes = len(names) - len(set(names))
            self.note.setText(f"{len(self.pairs)} to rename" + (f"  ·  {dupes} would get a name another has: those "
                                                                 "stay as they are" if dupes else ""))
        else:
            self.found = {}
            for f in self.files:
                t = tags.name_to_tags(f, pattern)
                if t:
                    self.found[f] = t
                rows.append((os.path.basename(f), ", ".join(f"{k}={v}" for k, v in t.items()) if t else "(doesn't fit)"))
            self.note.setText(f"{len(self.found)} of {len(self.files)} fit the pattern")
        self.table.setRowCount(len(rows))
        for r, (a, b) in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(a))
            self.table.setItem(r, 1, QTableWidgetItem(b))

    def apply(self):
        self.timer.stop()
        self.preview()
        settings.set(f"pattern_{self.mode}", self.pattern.currentText())
        if self.mode == "tag_to_filename":
            batch = rename.run(self.pairs)
            self.window.record_batch(batch)
            self.batch = batch
            self.done_count = len(batch.renamed)
            if batch.errors:
                self.window._ask("error", "Some weren't renamed:\n" + "\n".join(f"{os.path.basename(o)}: {e}"
                                                                              for o, e in batch.errors[:8]))
            self.window.status(f"Renamed {self.done_count} from their tags: Undo (Ctrl+Z) takes it back.")
        else:
            errors, snaps = [], []
            for f, t in self.found.items():
                try:
                    tags.write_tags(f, t, snaps)
                    self.done_count += 1
                except tags.TagError as e:
                    errors.append(str(e))
            self.window.record_tag_step(snaps)
            if errors:
                self.window._ask("error", "\n".join(errors[:8]))
            self.window.status(f"Tags written to {self.done_count} file(s).")
        self.accept()


# ------------------------------------------------------------------------------------------------ MusicBrainz
class MusicBrainzDialog(QDialog):
    """One song or album on MusicBrainz: `result_tags` and `result_cover` when APPLY is pressed."""

    def __init__(self, initial: dict, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.results: list[dict] = []
        self.result_tags: dict = {}
        self.result_cover: bytes | None = None
        self.preview_cover: bytes | None = None
        self.setWindowTitle("MusicBrainz Lookup")
        self.resize(950, 640)
        lay = QVBoxLayout(self)
        kind = QHBoxLayout()
        self.song = QRadioButton("SONG")
        self.album = QRadioButton("ALBUM")
        self.song.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.song)
        grp.addButton(self.album)
        kind.addWidget(self.song)
        kind.addWidget(self.album)
        self.q = QLineEdit(initial.get("title") or initial.get("album", ""))
        self.q.setPlaceholderText("Title or album…")
        self.q.returnPressed.connect(self.search)
        self.artist = QLineEdit(initial.get("artist", ""))
        self.artist.setPlaceholderText("Artist…")
        self.artist.returnPressed.connect(self.search)
        go = QPushButton("SEARCH")
        go.clicked.connect(self.search)
        kind.addWidget(self.q, 2)
        kind.addWidget(self.artist, 1)
        kind.addWidget(go)
        lay.addLayout(kind)
        split = QHBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.pick)
        split.addWidget(self.list, 3)
        right = QVBoxLayout()
        self.cover_pic = Picture(160, 160, "NO COVER")
        right.addWidget(self.cover_pic)
        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        right.addWidget(self.preview)
        self.fetch_cover = QCheckBox("FETCH COVER ART")
        self.fetch_cover.setChecked(True)
        right.addWidget(self.fetch_cover)
        right.addStretch(1)
        split.addLayout(right, 2)
        lay.addLayout(split, 1)
        bottom = QHBoxLayout()
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        bottom.addWidget(self.note, 1)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        self.apply_btn = QPushButton("APPLY TAGS")
        self.apply_btn.setObjectName("start")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.apply)
        bottom.addWidget(cancel)
        bottom.addWidget(self.apply_btn)
        lay.addLayout(bottom)
        if self.q.text() or self.artist.text():
            QTimer.singleShot(0, self.search)

    def search(self):
        q, a = self.q.text().strip(), self.artist.text().strip()
        if not q and not a:
            self.note.setText("Type a title or an artist.")
            return
        songs = self.song.isChecked()
        self.note.setText("Searching MusicBrainz…")
        fn = musicbrainz.search_recording if songs else musicbrainz.search_release
        work.run(lambda: fn(q, a), self._found, lambda m: self.note.setText(m), owner=self)

    def _found(self, results):
        self.results = results
        self.list.blockSignals(True)
        self.list.clear()
        for r in results:
            if "title" in r:
                text = f"{r['title']}   by {r['artist']} • {r['album']} ({r['year']})"
            else:
                text = f"{r['album']}   by {r['artist']} • {r['year']} • {r['tracks']} tracks"
            it = QListWidgetItem(f"{r['score']:>3}%   {text}")
            it.setForeground(Qt.GlobalColor.white if r["score"] >= 90 else Qt.GlobalColor.lightGray)
            self.list.addItem(it)
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)
        self.note.setText(f"{len(results)} found" if results else "Nothing found.")

    def pick(self, row):
        if not (0 <= row < len(self.results)):
            return
        r = self.results[row]
        self.apply_btn.setEnabled(True)
        if "title" in r:
            self.preview.setText(f"TITLE   {r['title']}\nARTIST   {r['artist']}\nALBUM   {r['album']}\n"
                                 f"YEAR   {r['year']}\nTRACK   {r['track']}")
        else:
            self.preview.setText(f"ALBUM   {r['album']}\nARTIST   {r['artist']}\nYEAR   {r['year']}\n"
                                 f"TRACKS   {r['tracks']}\nCOUNTRY   {r['country']}")
        self.preview_cover = None
        self.cover_pic.clear_picture("LOADING…" if self.fetch_cover.isChecked() else "NO COVER")
        if self.fetch_cover.isChecked():
            rid = r.get("release_id") or r["id"]

            def got(data, wanted=row):
                if self.list.currentRow() == wanted:
                    self.preview_cover = data
                    self.cover_pic.show_bytes(data)

            work.run(lambda: musicbrainz.cover(rid), got, lambda _m: None, owner=self)

    def apply(self):
        r = self.results[self.list.currentRow()]
        if "title" in r:
            self.result_tags = {"title": r["title"], "artist": r["artist"], "album": r["album"], "date": r["year"],
                                "tracknumber": r["track"]}
        else:
            self.result_tags = {"album": r["album"], "artist": r["artist"], "albumartist": r["artist"],
                                "date": r["year"]}
        self.result_cover = self.preview_cover if self.fetch_cover.isChecked() else None
        self.accept()


class AlbumLookup(QDialog):
    """The original's MusicBrainz Album Lookup: find the album, match its tracks to the files (AUTO-MATCH, or choose
    per track), APPLY TO FILES writes every track's tags (and the cover)."""

    def __init__(self, files: list[str], window, parent=None):
        super().__init__(parent)
        self.files, self.window = files, window
        self.releases: list[dict] = []
        self.tracks: list[dict] = []
        self.cover: bytes | None = None
        self.applied = 0
        self.file_tags = {}
        for f in files:
            try:
                self.file_tags[f] = tags.read_tags(f)
            except tags.TagError:
                self.file_tags[f] = {}
        first = self.file_tags.get(files[0], {}) if files else {}
        self.setWindowTitle("MusicBrainz Album Lookup")
        self.resize(1150, 760)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.artist = QLineEdit(first.get("albumartist") or first.get("artist", ""))
        self.artist.setPlaceholderText("Artist…")
        self.album = QLineEdit(first.get("album", ""))
        self.album.setPlaceholderText("Album…")
        for e in (self.artist, self.album):
            e.returnPressed.connect(self.search)
        go = QPushButton("SEARCH")
        go.clicked.connect(self.search)
        row.addWidget(self.artist, 1)
        row.addWidget(self.album, 1)
        row.addWidget(go)
        lay.addLayout(row)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.pick)
        split.addWidget(self.list)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        self.cover_pic = Picture(100, 100, "NO COVER")
        head.addWidget(self.cover_pic)
        self.album_label = QLabel("Search, then choose the album.")
        self.album_label.setWordWrap(True)
        head.addWidget(self.album_label, 1)
        match_btn = QPushButton("AUTO-MATCH")
        match_btn.clicked.connect(self.auto_match)
        head.addWidget(match_btn)
        rl.addLayout(head)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["#", "TRACK ON MUSICBRAINZ", "FILE"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 40)
        rl.addWidget(self.table, 1)
        split.addWidget(right)
        split.setSizes([380, 760])
        lay.addWidget(split, 1)
        bottom = QHBoxLayout()
        self.with_cover = QCheckBox("INCLUDE COVER ART")
        self.with_cover.setChecked(True)
        self.folder_cover = QCheckBox("ALSO COVER.JPG IN THE FOLDER")
        self.folder_cover.setChecked(True)
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        bottom.addWidget(self.with_cover)
        bottom.addWidget(self.folder_cover)
        bottom.addWidget(self.note, 1)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        self.apply_btn = QPushButton("APPLY TO FILES")
        self.apply_btn.setObjectName("start")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.apply)
        bottom.addWidget(cancel)
        bottom.addWidget(self.apply_btn)
        lay.addLayout(bottom)
        if self.album.text() or self.artist.text():
            QTimer.singleShot(0, self.search)

    def search(self):
        album, artist = self.album.text().strip(), self.artist.text().strip()
        if not album and not artist:
            return
        self.note.setText("Searching MusicBrainz…")
        work.run(lambda: musicbrainz.search_release(album, artist), self._found, lambda m: self.note.setText(m),
                 owner=self)

    def _found(self, releases):
        self.releases = releases
        self.list.blockSignals(True)
        self.list.clear()
        for r in releases:
            self.list.addItem(f"{r['score']:>3}%   {r['album']}\n        {r['artist']} • {r['year']} • "
                              f"{r['tracks']} tracks {r['country']}")
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)
        self.note.setText(f"{len(releases)} found" if releases else "Nothing found.")

    def pick(self, row):
        if not (0 <= row < len(self.releases)):
            return
        r = self.releases[row]
        self.album_label.setText(f"{r['album']}\n{r['artist']} • {r['year']}")
        self.note.setText("Getting the tracks…")
        with_cover = self.with_cover.isChecked()

        def job():
            return musicbrainz.release_tracks(r["id"]), (musicbrainz.cover(r["id"]) if with_cover else None)

        work.run(job, self._tracks, lambda m: self.note.setText(m), owner=self)

    def _tracks(self, result):
        self.tracks, self.cover = result
        self.cover_pic.show_bytes(self.cover)
        self.table.setRowCount(len(self.tracks))
        self.combos = []
        names = ["(not matched)"] + [os.path.basename(f) for f in self.files]
        for r, t in enumerate(self.tracks):
            self.table.setItem(r, 0, QTableWidgetItem(t["track"]))
            self.table.setItem(r, 1, QTableWidgetItem(t["title"] + (f"   ({t['artist']})" if t["artist"] !=
                                                                    t.get("albumartist") else "")))
            cb = QComboBox()
            cb.addItems(names)
            self.table.setCellWidget(r, 2, cb)
            self.combos.append(cb)
        self.apply_btn.setEnabled(bool(self.tracks))
        self.auto_match()

    def auto_match(self):
        if not self.tracks:
            return
        m = musicbrainz.auto_match(self.tracks, self.files, self.file_tags)
        for ti, cb in enumerate(self.combos):
            cb.setCurrentIndex(m[ti] + 1 if ti in m else 0)
        self.note.setText(f"{len(m)} of {len(self.tracks)} tracks matched to files: check, then APPLY TO FILES.")

    def mapping(self) -> dict[int, str]:
        return {ti: self.files[cb.currentIndex() - 1] for ti, cb in enumerate(self.combos) if cb.currentIndex() > 0}

    def apply(self):
        errors, snaps = [], []
        cover = self.cover if self.with_cover.isChecked() else None
        for ti, f in self.mapping().items():
            try:
                if cover:
                    tags.write_cover(f, cover, snaps)
                tags.write_tags(f, musicbrainz.tags_for(self.tracks[ti]), snaps)
                self.applied += 1
            except tags.TagError as e:
                errors.append(str(e))
        self.window.record_tag_step(snaps)
        if cover and self.folder_cover.isChecked() and self.files:
            try:
                music.save_folder_cover(os.path.dirname(self.files[0]), cover)
            except OSError as e:
                errors.append(f"cover: {e}")
        if errors:
            self.window._ask("error", "\n".join(errors[:8]))
        self.window.status(f"Tags written to {self.applied} file(s) from MusicBrainz.")
        self.accept()


# ------------------------------------------------------------------------------------------------ the library
class MusicPage(QWidget):
    """Artists, their albums, the album's tracks (with their tags), as the original's Music Library showed them."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.artists: list[dict] = []
        self.loading = False
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(10)
        bar = QHBoxLayout()
        self.update_btn = QPushButton("UPDATE SOURCES")
        self.update_btn.clicked.connect(lambda: self.load(force=True))
        self.editor_btn = QPushButton("TAG EDITOR")
        self.editor_btn.setObjectName("start")
        self.editor_btn.clicked.connect(lambda: self.window.tag_editor(self.album_files()))
        self.lookup_btn = QPushButton("ALBUM LOOKUP")
        self.lookup_btn.setToolTip("MusicBrainz: the album's tags and cover for every track")
        self.lookup_btn.clicked.connect(lambda: self.window.album_lookup(self.album_files()))
        self.t2f_btn = QPushButton("TAG → FILENAME")
        self.t2f_btn.clicked.connect(lambda: self.window.tag_filename("tag_to_filename", self.album_files()))
        self.f2t_btn = QPushButton("FILENAME → TAG")
        self.f2t_btn.clicked.connect(lambda: self.window.tag_filename("filename_to_tag", self.album_files()))
        self.folders_btn = QPushButton("FOLDERS")
        self.folders_btn.clicked.connect(self.settings)
        for b in (self.update_btn, self.editor_btn, self.lookup_btn, self.t2f_btn, self.f2t_btn, self.folders_btn):
            bar.addWidget(b)
        self.tags_btn = QPushButton("OPEN IN TAGS")
        self.tags_btn.setToolTip("The album in the TAGS section: actions, converters, Discogs, export")
        self.tags_btn.clicked.connect(lambda: self.window.open_tags(self.album_files()))
        bar.addWidget(self.tags_btn)
        bar.addSpacing(12)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter artists")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _t: self.fill_artists())
        bar.addWidget(self.filter, 1)
        self.sort = QComboBox()
        for key, label in (("name", "Alphabetical"), ("date", "Date added")):
            self.sort.addItem(label, key)
        self.sort.setCurrentIndex(max(self.sort.findData(settings.get("library_sort", "name")), 0))
        self.sort.currentIndexChanged.connect(lambda _i: (settings.set("library_sort", self.sort.currentData()),
                                                           self.fill_artists()))
        bar.addWidget(self.sort)
        lay.addLayout(bar)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.artist_list = QListWidget()
        self.artist_list.currentRowChanged.connect(lambda _r: self.fill_albums())
        self.album_list = QListWidget()
        self.album_list.currentRowChanged.connect(lambda _r: self.show_album())
        split.addWidget(self.artist_list)
        split.addWidget(self.album_list)
        right = QFrame()
        right.setObjectName("panel")
        rl = QVBoxLayout(right)
        head = QHBoxLayout()
        self.cover = Picture(160, 160, "NO COVER")
        head.addWidget(self.cover)
        info = QVBoxLayout()
        self.a_title = QLabel("NO ALBUM SELECTED")
        self.a_title.setProperty("role", "heading")
        self.a_title.setWordWrap(True)
        self.a_meta = QLabel("")
        self.a_meta.setProperty("content", "true")       # the album's artist and folder: Inter
        self.a_meta.setProperty("role", "dim")
        self.a_meta.setWordWrap(True)
        info.addWidget(self.a_title)
        info.addWidget(self.a_meta)
        info.addStretch(1)
        row = QHBoxLayout()
        self.open_btn = QPushButton("OPEN FOLDER")
        self.open_btn.clicked.connect(self.open_folder)
        self.rescan_btn = QPushButton("RESCAN ALBUM")
        self.rescan_btn.clicked.connect(self.rescan_album)
        self.renamer_btn = QPushButton("SEND TO RENAMER")
        self.renamer_btn.clicked.connect(self.send_to_renamer)
        for b in (self.open_btn, self.rescan_btn, self.renamer_btn):
            row.addWidget(b)
        info.addLayout(row)
        head.addLayout(info, 1)
        rl.addLayout(head)
        # As in MOVIES and TV SHOWS: cover and album on top, then the landscape, then the fanart (the album
        # folder's own, else the artist's); the tracks share the rest through a splitter.
        self.art = WideArt()
        self.landscape, self.fanart = self.art.landscape, self.art.fanart
        self.art_split = QSplitter(Qt.Orientation.Vertical)
        self.art_split.setChildrenCollapsible(False)
        self.art_split.addWidget(self.art)
        self.tracks = QTableWidget(0, 5)
        self.tracks.setHorizontalHeaderLabels(["#", "TITLE", "ARTIST", "TIME", "FILE"])
        self.tracks.verticalHeader().hide()
        self.tracks.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tracks.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tracks.setAlternatingRowColors(True)
        hh = self.tracks.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for c, w in ((0, 40), (2, 160), (3, 60)):
            self.tracks.setColumnWidth(c, w)
        self.tracks.doubleClicked.connect(lambda _i: self.window.tag_editor(self.album_files()))
        self.art_split.addWidget(self.tracks)
        self.art_split.setStretchFactor(0, 1)
        self.art_split.setStretchFactor(1, 1)
        rl.addWidget(self.art_split, 1)
        split.addWidget(right)
        split.setSizes([260, 300, 760])
        lay.addWidget(split, 1)

    def activate(self):
        if not self.artists and not self.loading:
            self.load()

    def load(self, force: bool = False):
        folders = library_folders("music")
        if not folders:
            self.window.status("No music library folders yet: add one in FOLDERS (or File > Media Settings).")
            self.artists = []
            self.fill_artists()
            return
        self.loading = True
        self.update_btn.setEnabled(False)
        work.run(lambda: music.load_music(folders, force), self._loaded, self._failed, owner=self)

    def _loaded(self, result):
        self.artists, cached = result
        self.loading = False
        self.update_btn.setEnabled(True)
        self.fill_artists()
        albums = sum(a["album_count"] for a in self.artists)
        tracks = sum(a["track_count"] for a in self.artists)
        self.window.status(f"{len(self.artists)} artists, {albums} albums, {tracks} tracks"
                           + (" (from the last scan)" if cached else ""))

    def _failed(self, msg):
        self.loading = False
        self.update_btn.setEnabled(True)
        self.window._ask("error", msg)

    def fill_artists(self):
        text = self.filter.text().strip().lower()
        current = self.current_artist()
        shown = media.sort_items([a for a in self.artists if not text or text in a["name"].lower()],
                                 self.sort.currentData())
        self.shown = shown
        self.artist_list.blockSignals(True)
        self.artist_list.clear()
        for a in shown:
            n_al, n_tr = a["album_count"], a["track_count"]
            it = QListWidgetItem(f"{a['name']}\n{n_al} album{'s' if n_al != 1 else ''} • "
                                 f"{n_tr} track{'s' if n_tr != 1 else ''}")
            it.setData(ROLE, a["path"])
            self.artist_list.addItem(it)
        self.artist_list.blockSignals(False)
        row = next((i for i, a in enumerate(shown) if current and a["path"] == current["path"]), 0 if shown else -1)
        self.artist_list.setCurrentRow(row)
        self.window.count_label.setText(f"{len(shown)} of {len(self.artists)} artists")
        self.fill_albums()

    def current_artist(self) -> dict | None:
        row = self.artist_list.currentRow()
        return self.shown[row] if 0 <= row < len(getattr(self, "shown", [])) else None

    def current_album(self) -> dict | None:
        a = self.current_artist()
        row = self.album_list.currentRow()
        return a["albums"][row] if a and 0 <= row < len(a["albums"]) else None

    def fill_albums(self):
        a = self.current_artist()
        self.album_list.blockSignals(True)
        self.album_list.clear()
        for al in (a["albums"] if a else []):
            it = QListWidgetItem(f"{al['name']}\n{al['track_count']} tracks" + ("" if al["has_cover"] else "   · no cover"))
            self.album_list.addItem(it)
        self.album_list.blockSignals(False)
        self.album_list.setCurrentRow(0 if a and a["albums"] else -1)
        self.show_album()

    def album_files(self) -> list[str]:
        al = self.current_album()
        if not al:
            return []
        rows = sorted({i.row() for i in self.tracks.selectedIndexes()})
        files = al["tracks"]
        return [files[r] for r in rows if r < len(files)] if len(rows) > 1 else list(files)

    def show_album(self):
        al = self.current_album()
        for b in (self.editor_btn, self.lookup_btn, self.t2f_btn, self.f2t_btn, self.open_btn, self.rescan_btn,
                  self.renamer_btn):
            b.setEnabled(al is not None)
        self.tracks.setRowCount(0)
        if al is None:
            self.a_title.setText("NO ALBUM SELECTED")
            self.a_meta.setText("")
            self.cover.clear_picture()
            self.art.clear()
            return
        artist = self.current_artist()
        for pic, key in ((self.landscape, "landscape_path"), (self.fanart, "fanart_path")):
            path = al.get(key) or artist.get(key)          # .get: entries from before 0.9.3 have neither
            if path:
                pic.show_file(path)
            else:
                pic.clear_picture()
        self.a_title.setText(al["name"])
        self.a_meta.setText(f"{artist['name']}   ·   {al['track_count']} tracks\n{al['path']}")
        if al["cover_path"]:
            self.cover.show_file(al["cover_path"])
        else:
            self.cover.clear_picture()
        files = list(al["tracks"])
        self.tracks.setRowCount(len(files))
        for r, f in enumerate(files):
            self.tracks.setItem(r, 4, QTableWidgetItem(os.path.basename(f)))

        def read():
            out = []
            for f in files:
                try:
                    out.append(tags.read_tags(f))
                except tags.TagError:
                    out.append({})
            cover = None
            if not al["cover_path"] and files:
                try:
                    cover = tags.read_cover(files[0])
                except tags.TagError:
                    pass
            return out, cover

        def got(result, wanted=al["path"]):
            cur = self.current_album()
            if not cur or cur["path"] != wanted:
                return
            rows, cover = result
            for r, t in enumerate(rows):
                dur = int(t.get("_duration", 0))
                for c, v in ((0, t.get("track", "")), (1, t.get("title", "")), (2, t.get("artist", "")),
                             (3, f"{dur // 60}:{dur % 60:02d}" if dur else "")):
                    self.tracks.setItem(r, c, QTableWidgetItem(v))
            if cover:
                self.cover.show_bytes(cover)

        work.run(read, got, lambda _m: None, owner=self)

    def settings(self):
        dlg = MediaSettings(lambda title: self.window._ask("library_folder", title), self)
        if self.window._ask("dialog", dlg) is not False:
            media.clear_cache("music")
            self.load(force=True)

    def open_folder(self):
        al = self.current_album()
        if al:
            QDesktopServices.openUrl(QUrl.fromLocalFile(al["path"]))

    def tags_changed(self, paths: list[str]) -> None:
        """Undo put tags back: the album shown reads its tracks again if it holds any of them."""
        al = self.current_album()
        if al and {os.path.normcase(p) for p in paths} & {os.path.normcase(t) for t in al["tracks"]}:
            self.show_album()

    def rescan_album(self):
        """The album again, and the cache with it (the original's RESCAN ALBUM left the cache as it was)."""
        artist = self.current_artist()
        if not artist:
            return
        new = music.artist_entry(artist["path"]) or artist
        self.artists = [new if a["path"] == artist["path"] else a for a in self.artists]
        music.save_music_caches(library_folders("music"), self.artists)
        row = self.album_list.currentRow()
        self.fill_artists()
        self.album_list.setCurrentRow(row)

    def send_to_renamer(self):
        files = self.album_files()
        if files:
            self.window.open_paths(files)
            self.window.show_section("renamer")
