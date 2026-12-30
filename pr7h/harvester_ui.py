"""The HARVESTER section, from the original's Harvester window: download videos with yt-dlp (one link, a playlist, a
channel, or every subscription's new videos), organize a folder of videos into Kodi TV show folders, watch a folder,
and the fixes (titles, genre, plots, prune by length, movie NFOs).

The work runs on a thread of its own (yt-dlp can take hours); its log lines come back to the window through a
signal, and its questions (a new show's summary / genre / channel, "is this the right video?") are asked on the
window's thread while the work waits for the answer."""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import QObject, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget, QAbstractItemView, QHeaderView)

from . import harvester, keys, nfo, settings, work
from .media_ui import all_genres
from .scrapers import TMDB

ROLE = Qt.ItemDataRole.UserRole
QUALITIES = [("Best", ""), ("2160p", "2160"), ("1440p", "1440"), ("1080p", "1080"), ("720p", "720"), ("480p", "480")]
BROWSERS = ["", "chrome", "edge", "firefox", "brave", "opera", "vivaldi"]


def import_old_settings() -> list[str]:
    """The original Harvester's sign-in settings (~/.pyrenamer_config.json: "Cookie file", "Cookies from", extra
    yt-dlp arguments), once, where PR7-H has none of its own: they're what made YouTube work there."""
    from . import media
    if settings.get_bool("harvester_imported_old", False):
        return []
    settings.set("harvester_imported_old", True)
    cfg = media.pyrenamer_config()
    took = []
    for old, new, label in (("harvester_cookies_file", "harvester_cookies", "cookie file"),
                            ("harvester_cookies", "harvester_browser", "cookies browser"),
                            ("harvester_extra_args", "harvester_extra", "extra yt-dlp arguments")):
        value = cfg.get(old)
        if isinstance(value, str) and value.strip() and value.strip() != "none" and not settings.get(new, ""):
            if new == "harvester_browser" and value.strip() not in BROWSERS:
                continue
            settings.set(new, value.strip())
            took.append(label)
    return took
AUDIO_FORMATS = ["mp3", "m4a", "opus", "flac", "wav"]


# ------------------------------------------------------------------------------------------------ subscriptions
def subscriptions() -> list[dict]:
    return [s for s in settings.get_list("harvester_subscriptions") if isinstance(s, dict) and s.get("url")]


def set_subscriptions(subs: list[dict]) -> None:
    settings.set("harvester_subscriptions", subs)


def archive_path(source: str) -> str:
    """The download archive (yt-dlp's list of videos already downloaded), in the source folder as the original."""
    return os.path.join(source, ".paragon_archive.txt")


# ------------------------------------------------------------------------------------------------ at startup
def startup_ytdlp_check(window, delay_ms: int = 4000, latest=None) -> None:
    """The original's: a few seconds after PR7-H starts, if yt-dlp is installed and has a newer version, offer to
    update it (YouTube changes often break older yt-dlps). Once a day; "harvester_ytdlp_check" off turns it off."""
    import time
    from PySide6.QtCore import QTimer
    if not settings.get_bool("harvester_ytdlp_check", True) or not harvester.ytdlp():
        return
    if time.time() - settings.get_float("harvester_ytdlp_checked", 0) < 86400:
        return

    def found(info):
        settings.set("harvester_ytdlp_checked", time.time())
        if not info.get("update_available"):
            return
        if window._ask("confirm", f"yt-dlp {info['latest']} is out (you have {info['current']}). Update it now?"):
            work.run(lambda: harvester.update_ytdlp(lambda _l: None), lambda ok: window._ask(
                "info", f"yt-dlp updated to {info['latest']}." if ok else
                "yt-dlp couldn't update itself: HARVESTER > YT-DLP tries again, or run: pip install -U yt-dlp"),
                lambda m: window._ask("error", m), owner=window)

    def go():
        fn = (lambda: harvester.check_ytdlp_update(latest)) if latest else harvester.check_ytdlp_update
        work.run(fn, found, lambda _m: None, owner=window)
    QTimer.singleShot(delay_ms, go)


# ------------------------------------------------------------------------------------------------ the thread bridge
class _Bridge(QObject):
    """Lives on the window's thread: log lines from the work thread, and questions it waits on."""
    line = Signal(str)
    ask = Signal(object)

    def __init__(self):
        super().__init__()
        self.ask.connect(self._ask, Qt.ConnectionType.QueuedConnection)

    def _ask(self, job):
        fn, box, event = job
        try:
            box.append(fn())
        except Exception:  # noqa: BLE001 - a failed question answers "no"
            box.append(None)
        event.set()

    def call(self, fn):
        """fn() on the window's thread; the work thread waits for its answer."""
        if QThread.currentThread() is self.thread():
            return fn()
        box, event = [], threading.Event()
        self.ask.emit((fn, box, event))
        event.wait()
        return box[0] if box else None


# ------------------------------------------------------------------------------------------------ dialogs
class NewShowDialog(QDialog):
    """A show the Harvester hasn't seen: its summary (tvshow.nfo's plot), genre and YouTube channel."""

    def __init__(self, show_key, suggested, genre, channel, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"New Show: {show_key}")
        self.resize(560, 360)
        lay = QVBoxLayout(self)
        head = QLabel(f"NEW SHOW: {show_key}")
        head.setProperty("role", "heading")
        lay.addWidget(head)
        form = QFormLayout()
        self.summary = QPlainTextEdit(suggested)
        self.genre = QComboBox()
        self.genre.setEditable(True)
        self.genre.addItems(all_genres())
        self.genre.setCurrentText(genre or "")
        self.channel = QLineEdit(channel or "")
        self.channel.setPlaceholderText("@handle, channel link or UC… id (finds plots by title)")
        form.addRow("SUMMARY", self.summary)
        form.addRow("GENRE", self.genre)
        form.addRow("CHANNEL", self.channel)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Use the suggestion")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def answer(self) -> dict:
        return {"summary": self.summary.toPlainText().strip(), "genre": self.genre.currentText().strip(),
                "channel": self.channel.text().strip()}


class SubscriptionsDialog(QDialog):
    """Channels and playlists PULL NEW downloads from (only what the archive hasn't got)."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.setWindowTitle("Subscriptions")
        self.resize(640, 420)
        lay = QVBoxLayout(self)
        self.info = QLabel("")
        self.info.setProperty("role", "dim")
        lay.addWidget(self.info)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name")
        self.url = QLineEdit()
        self.url.setPlaceholderText("Channel or playlist link")
        add = QPushButton("ADD")
        add.clicked.connect(self.add)
        row.addWidget(self.name, 1)
        row.addWidget(self.url, 2)
        row.addWidget(add)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.remove_btn = QPushButton("REMOVE")
        self.remove_btn.clicked.connect(self.remove)
        self.reset_btn = QPushButton("RESET ARCHIVE")
        self.reset_btn.setToolTip("Take this channel's videos out of the archive, so PULL NEW gets them all again")
        self.reset_btn.clicked.connect(self.reset)
        row2.addWidget(self.remove_btn)
        row2.addWidget(self.reset_btn)
        row2.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.accept)
        row2.addWidget(bb)
        lay.addLayout(row2)
        self.subs = subscriptions()
        self.fill()

    def fill(self):
        self.info.setText(f"{len(self.subs)} channel(s) · last pulled: {settings.get('harvester_last_pulled', 'never')}")
        self.list.clear()
        for s in self.subs:
            it = QListWidgetItem(f"{s.get('name') or s['url']}   —   {s['url']}")
            it.setData(ROLE, s["url"])
            self.list.addItem(it)

    def add(self):
        url = self.url.text().strip()
        if not url:
            return
        if any(s["url"] == url for s in self.subs):
            self.window._ask("error", "That link is subscribed already.")
            return
        self.subs.append({"name": self.name.text().strip() or url, "url": url})
        set_subscriptions(self.subs)
        self.name.clear()
        self.url.clear()
        self.fill()

    def remove(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.subs):
            del self.subs[row]
            set_subscriptions(self.subs)
            self.fill()

    def reset(self):
        row = self.list.currentRow()
        page = self.window.harvester
        if 0 <= row < len(self.subs) and page.source.text().strip():
            url = self.subs[row]["url"]
            if self.window._ask("confirm", f"Take {url}'s videos out of the download archive?"):
                page.start(lambda: harvester.reset_channel_archive(archive_path(page.source.text().strip()), url,
                                                                     *page.cookies()), "Archive reset")


class PruneDialog(QDialog):
    """Episodes shorter / longer than a length, ticked for deleting (video, NFO, thumb)."""

    def __init__(self, matches, unknown, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Prune by Length")
        self.resize(720, 460)
        lay = QVBoxLayout(self)
        note = QLabel(f"{len(matches)} episode(s) outside the length" + (f"; {unknown} of unknown length (left alone)"
                                                                         if unknown else ""))
        note.setProperty("role", "dim")
        lay.addWidget(note)
        self.table = QTableWidget(len(matches), 2)
        self.table.setHorizontalHeaderLabels(["EPISODE", "LENGTH"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for r, (name, path, secs) in enumerate(matches):
            it = QTableWidgetItem(name)
            it.setData(ROLE, path)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(f"{secs // 60}:{secs % 60:02d}"))
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("DELETE TICKED")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def ticked(self) -> list[str]:
        return [self.table.item(r, 0).data(ROLE) for r in range(self.table.rowCount())
                if self.table.item(r, 0).checkState() == Qt.CheckState.Checked]


# ------------------------------------------------------------------------------------------------ the page
class HarvesterPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.imported = import_old_settings()   # before the controls read the settings
        self.bridge = _Bridge()
        self.bridge.line.connect(self._line)
        self.stop_event = threading.Event()
        self.busy = False
        self._build()
        harvester.set_logger(self.bridge.line.emit)

    # ---------------------------------------------------------------- layout
    def _folder_row(self, key, placeholder):
        edit = QLineEdit(settings.get(key, ""))
        edit.setPlaceholderText(placeholder)
        edit.editingFinished.connect(lambda: settings.set(key, edit.text().strip()))
        btn = QPushButton("BROWSE")

        def browse():
            path = self.window._ask("library_folder", placeholder)
            if path:
                edit.setText(path)
                settings.set(key, path)
        btn.clicked.connect(browse)
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        row.addWidget(btn)
        return edit, row

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(8)
        top = QHBoxLayout()
        left = QFrame()
        left.setObjectName("panel")
        form = QFormLayout(left)
        self.source, r = self._folder_row("harvester_source", "Download / source folder")
        form.addRow("SOURCE", r)
        self.dest, r = self._folder_row("harvester_dest", "TV library folder (shows go here)")
        form.addRow("DESTINATION", r)
        self.genre = QComboBox()
        self.genre.setEditable(True)
        self.genre.addItems([""] + all_genres())
        self.genre.setCurrentText(settings.get("harvester_genre", "Music"))
        self.genre.currentTextChanged.connect(lambda t: settings.set("harvester_genre", t))
        form.addRow("GENRE", self.genre)
        self.channel = QLineEdit(settings.get("harvester_channel", ""))
        self.channel.setPlaceholderText("@handle or channel link: plots are searched there by title")
        self.channel.editingFinished.connect(lambda: settings.set("harvester_channel", self.channel.text().strip()))
        form.addRow("CHANNEL", self.channel)
        self.playlist = QLineEdit(settings.get("harvester_playlist", ""))
        self.playlist.setPlaceholderText("Playlist / channel link to match files' titles against (optional)")
        self.playlist.editingFinished.connect(lambda: settings.set("harvester_playlist",
                                                                   self.playlist.text().strip()))
        form.addRow("MATCH PLAYLIST", self.playlist)
        nrow = QHBoxLayout()
        self.nfo_mode = QComboBox()
        self.nfo_mode.addItem("Keep existing NFOs", "skip")
        self.nfo_mode.addItem("Overwrite NFOs", "overwrite")
        self.nfo_mode.setCurrentIndex(max(0, self.nfo_mode.findData(settings.get("harvester_nfo", "skip"))))
        self.nfo_mode.currentIndexChanged.connect(lambda _i: settings.set("harvester_nfo",
                                                                          self.nfo_mode.currentData()))
        self.ask_new = QCheckBox("ASK FOR EACH NEW SHOW")
        self.ask_new.setChecked(settings.get_bool("harvester_ask_new", True))
        self.ask_new.toggled.connect(lambda v: settings.set("harvester_ask_new", v))
        nrow.addWidget(self.nfo_mode)
        nrow.addWidget(self.ask_new)
        nrow.addStretch(1)
        form.addRow("NFO", nrow)
        top.addWidget(left, 3)

        right = QFrame()
        right.setObjectName("panel")
        grid = QGridLayout(right)
        self.urls = QPlainTextEdit()
        self.urls.setPlaceholderText("Video, playlist or channel links, one a line")
        self.urls.setMaximumHeight(90)
        grid.addWidget(self.urls, 0, 0, 1, 4)
        self.mode = QComboBox()
        self.mode.addItem("Video", "video")
        self.mode.addItem("Audio only", "audio")
        self.quality = QComboBox()
        for label, v in QUALITIES:
            self.quality.addItem(label, v)
        self.container = QComboBox()
        self.container.addItems(["mkv", "mp4"])
        self.audio_format = QComboBox()
        self.audio_format.addItems(AUDIO_FORMATS)
        for i, (label, w) in enumerate((("MODE", self.mode), ("QUALITY", self.quality), ("CONTAINER", self.container),
                                        ("AUDIO", self.audio_format))):
            grid.addWidget(QLabel(label), 1 + i // 2, (i % 2) * 2)
            grid.addWidget(w, 1 + i // 2, (i % 2) * 2 + 1)
        self.limit = QLineEdit()
        self.limit.setPlaceholderText("e.g. 1-20")
        self.date_after = QLineEdit()
        self.date_after.setPlaceholderText("YYYYMMDD")
        self.min_len = QSpinBox()
        self.max_len = QSpinBox()
        for s in (self.min_len, self.max_len):
            s.setRange(0, 600)
            s.setSuffix(" min")
            s.setSpecialValueText("—")
        grid.addWidget(QLabel("ITEMS"), 3, 0)
        grid.addWidget(self.limit, 3, 1)
        grid.addWidget(QLabel("AFTER"), 3, 2)
        grid.addWidget(self.date_after, 3, 3)
        grid.addWidget(QLabel("MIN LENGTH"), 4, 0)
        grid.addWidget(self.min_len, 4, 1)
        grid.addWidget(QLabel("MAX LENGTH"), 4, 2)
        grid.addWidget(self.max_len, 4, 3)
        checks = QHBoxLayout()
        self.use_archive = QCheckBox("SKIP DOWNLOADED")
        self.use_archive.setToolTip("Keep a download archive in the source folder (.paragon_archive.txt)")
        self.use_archive.setChecked(settings.get_bool("harvester_archive", True))
        self.use_archive.toggled.connect(lambda v: settings.set("harvester_archive", v))
        self.whole = QCheckBox("WHOLE PLAYLIST")
        self.h264 = QCheckBox("PREFER H.264")
        self.h264.setToolTip("Plays everywhere (older TVs and Kodi boxes can't decode VP9 / AV1)")
        self.h264.setChecked(settings.get_bool("harvester_h264", True))
        self.h264.toggled.connect(lambda v: settings.set("harvester_h264", v))
        for c in (self.use_archive, self.whole, self.h264):
            checks.addWidget(c)
        checks.addStretch(1)
        grid.addLayout(checks, 5, 0, 1, 4)
        self.browser = QComboBox()
        self.browser.addItems(BROWSERS)
        self.browser.setCurrentText(settings.get("harvester_browser", ""))
        self.browser.currentTextChanged.connect(lambda t: settings.set("harvester_browser", t))
        self.cookies_file = QLineEdit(settings.get("harvester_cookies", ""))
        self.cookies_file.setPlaceholderText("cookies.txt file")
        self.cookies_file.editingFinished.connect(lambda: settings.set("harvester_cookies",
                                                                       self.cookies_file.text().strip()))
        self.cookies_file.setToolTip("A cookies.txt exported from the browser you're signed in to YouTube with (a "
                                     "\"Get cookies.txt LOCALLY\" extension). It wins over the browser: Chrome and "
                                     "Edge lock their cookies on Windows, so this is the way that works with them.")
        browse = QPushButton("BROWSE")
        browse.clicked.connect(self.choose_cookies)
        grid.addWidget(QLabel("COOKIES"), 6, 0)
        grid.addWidget(self.browser, 6, 1)
        row = QHBoxLayout()
        row.addWidget(self.cookies_file, 1)
        row.addWidget(browse)
        grid.addLayout(row, 6, 2, 1, 2)
        self.extra = QLineEdit(settings.get("harvester_extra", ""))
        self.extra.setPlaceholderText("Extra yt-dlp arguments")
        self.extra.editingFinished.connect(lambda: settings.set("harvester_extra", self.extra.text().strip()))
        grid.addWidget(self.extra, 7, 0, 1, 4)
        top.addWidget(right, 2)
        lay.addLayout(top)

        bar = QHBoxLayout()
        self.buttons = {}
        for key, text, slot, tip in (
                ("download", "DOWNLOAD", self.download, "Download the links into the source folder"),
                ("download_organize", "DOWNLOAD + ORGANIZE", lambda: self.download(organize=True),
                 "Download, then organize the source folder into the destination"),
                ("pull", "PULL NEW", self.pull_new, "Every subscription's videos the archive hasn't got"),
                ("subs", "SUBSCRIPTIONS", self.edit_subscriptions, ""),
                ("process", "PROCESS ONCE", self.process, "Organize the source folder's videos into show folders"),
                ("monitor", "MONITOR", self.monitor, "Organize every video that lands in the source folder")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            self.buttons[key] = b
            bar.addWidget(b)
        self.buttons["download_organize"].setObjectName("start")
        bar.addStretch(1)
        self.stop_btn = QPushButton("STOP")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        bar.addWidget(self.stop_btn)
        lay.addLayout(bar)
        bar2 = QHBoxLayout()
        for key, text, slot, tip in (
                ("reset", "RESET SHOW", self.reset_show, "The next file of a show becomes 01x01"),
                ("titles", "FIX TITLES", self.fix_titles, "Clean the episode titles in the destination again"),
                ("genre", "FIX GENRE", self.fix_genre, "Put the GENRE in every name and NFO of a folder"),
                ("plots", "FIX PLOTS", self.fix_plots, "Episode plots from the videos' YouTube descriptions again"),
                ("prune", "PRUNE", self.prune, "Delete episodes shorter / longer than the lengths"),
                ("movies", "FIX MOVIES", self.fix_movies, "Missing stream details and taglines in movie NFOs"),
                ("import", "IMPORT SHOWS", self.import_summaries, "The script's summaries.json (its shows' counters)"),
                ("ytdlp", "YT-DLP", self.ytdlp_menu, "Get or update yt-dlp")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            self.buttons[key] = b
            bar2.addWidget(b)
        bar2.addStretch(1)
        self.env_label = QLabel("")
        self.env_label.setProperty("role", "dim")
        bar2.addWidget(self.env_label)
        lay.addLayout(bar2)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setPlaceholderText("The log")
        lay.addWidget(self.log, 1)

    def activate(self):
        if not self.env_label.text():
            work.run(harvester.check_environment, self._env, lambda _m: None, owner=self)

    def _env(self, env):
        self.env = env
        if self.imported:
            self._line("Took the old Harvester's " + ", ".join(self.imported) + " (from PyRenamer's settings).")
            self.imported = []
        self.env_label.setText(harvester.environment_warning(env)
                               + (f" · yt-dlp {env['yt_dlp']}" if env.get("yt_dlp") else ""))

    # ---------------------------------------------------------------- running
    def _line(self, text: str):
        if text.startswith("[PHPROGRESS]"):
            try:
                self.bar.setValue(int(float(text.split()[1].rstrip("%")) * 10))
            except (IndexError, ValueError):
                pass
            return
        self.log.appendPlainText(text)
        self.log.moveCursor(QTextCursor.MoveOperation.End)

    def set_busy(self, busy: bool):
        self.busy = busy
        for k, b in self.buttons.items():
            b.setEnabled(not busy or k == "subs")
        self.stop_btn.setEnabled(busy)

    def start(self, fn, label: str, done=None):
        """fn on a work thread; STOP sets stop_event. done(result) back on the window's thread."""
        if self.busy:
            return
        self.stop_event.clear()
        harvester.set_logger(self.bridge.line.emit)      # module-wide: the page running the job gets the lines
        self.set_busy(True)
        self.bar.setValue(0)
        self.window.status(f"{label}…")

        def ok(result):
            self.set_busy(False)
            self.window.status(f"{label}: finished")
            if done:
                done(result)

        def bad(msg):
            self.set_busy(False)
            self._line(f"Failed: {msg}")
            self.window.status(f"{label}: failed")
        work.run(fn, ok, bad, owner=self)

    def notify(self, text: str):
        """The original's: a long job's end with a sound and a message (it may have run for an hour unwatched)."""
        self._line(text)
        from PySide6.QtWidgets import QApplication
        QApplication.beep()
        self.window._ask("info", text)

    def stop(self):
        self.stop_event.set()
        self._line("Stopping…")

    def choose_cookies(self):
        path = self.window._ask("cookies_file")
        if path:
            self.cookies_file.setText(path)
            settings.set("harvester_cookies", path)

    def cookies(self) -> tuple[str | None, str | None]:
        return (self.cookies_file.text().strip() or None, self.browser.currentText() or None)

    def folders(self, need_dest=True) -> tuple[str, str] | None:
        src, dst = self.source.text().strip(), self.dest.text().strip()
        if not src or not os.path.isdir(src):
            self.window._ask("error", "Choose the SOURCE folder first.")
            return None
        if need_dest and (not dst or not os.path.isdir(dst)):
            self.window._ask("error", "Choose the DESTINATION folder (your TV library) first.")
            return None
        return src, dst

    def download_options(self, source) -> dict:
        audio = self.mode.currentData() == "audio"
        return {"resolution": self.quality.currentData() or None, "container": self.container.currentText(),
                "archive_file": archive_path(source) if self.use_archive.isChecked() else None,
                "whole_playlist": self.whole.isChecked(), "cookies_from_browser": self.browser.currentText() or None,
                "cookies_file": self.cookies_file.text().strip() or None, "prefer_h264": self.h264.isChecked(),
                "extra_args": self.extra.text().split() if self.extra.text().strip() else None,
                "audio_only": audio, "audio_format": self.audio_format.currentText(),
                "playlist_items": self.limit.text().strip() or None,
                "date_after": self.date_after.text().strip() or None,
                "min_duration": self.min_len.value() * 60 or None, "max_duration": self.max_len.value() * 60 or None}

    def organize_options(self) -> dict:
        return {"default_genre": self.genre.currentText().strip() or None, "nfo_handling": self.nfo_mode.currentData(),
                "channel": self.channel.text().strip() or None, "new_show_cb": self._new_show_cb(),
                "cookies_file": self.cookies()[0], "cookies_from_browser": self.cookies()[1],
                "playlist_url": self.playlist.text().strip() or None, "confirm_match_cb": self._confirm_cb}

    def _new_show_cb(self):
        if not self.ask_new.isChecked():
            return None

        def ask(show_key, show_name, suggested, genre):
            def on_gui():
                dlg = NewShowDialog(show_key, suggested, genre, self.channel.text().strip(), self)
                return dlg.answer() if self.window._ask("dialog", dlg) else None
            return self.bridge.call(on_gui)
        return ask

    def _confirm_cb(self, fragment, title, score):
        return self.bridge.call(lambda: self.window._ask(
            "confirm", f"Is “{title}” the video for “{fragment}”? ({score:.0%} alike)"))

    # ---------------------------------------------------------------- downloading and organizing
    def _urls(self) -> list[str]:
        return [u.strip() for u in self.urls.toPlainText().splitlines() if u.strip()]

    def download(self, organize=False):
        urls = self._urls()
        if not urls:
            self.window._ask("error", "Paste a video, playlist or channel link first.")
            return
        f = self.folders(need_dest=organize)
        if not f:
            return
        src, dst = f
        opts = self.download_options(src)
        org = self.organize_options() if organize else None

        def job():
            ok, fail = harvester.download_urls(urls, src, should_stop=self.stop_event.is_set, **opts)
            harvester.log(f"Downloaded {ok}, failed {fail}.")
            if org is not None and not self.stop_event.is_set():
                return ok, fail, harvester.run_harvest(src, dst, should_stop=self.stop_event.is_set, **org)
            return ok, fail, None
        self.start(job, "Download", lambda r: self.notify(
            f"Done: {r[0]} downloaded, {r[1]} failed" + (f", {r[2]} organized" if r[2] is not None else "")))

    def pull_new(self):
        subs = subscriptions()
        if not subs:
            self.window._ask("error", "No subscriptions yet: add channels or playlists in SUBSCRIPTIONS.")
            return
        f = self.folders(need_dest=False)
        if not f:
            return
        src = f[0]
        opts = self.download_options(src)
        opts["archive_file"] = archive_path(src)          # PULL NEW only makes sense with the archive
        opts["whole_playlist"] = True

        def job():
            total_ok = total_fail = 0
            for s in subs:
                if self.stop_event.is_set():
                    break
                harvester.log(f"— {s.get('name') or s['url']}")
                ok, fail = harvester.download_urls([s["url"]], src, should_stop=self.stop_event.is_set, **opts)
                total_ok += ok
                total_fail += fail
            return total_ok, total_fail
        def done(r):
            from datetime import datetime
            settings.set("harvester_last_pulled", datetime.now().strftime("%Y-%m-%d %H:%M"))
            self.notify(f"Done: {r[0]} new, {r[1]} failed")
        self.start(job, "Pull new", done)

    def edit_subscriptions(self):
        self.window._ask("dialog", SubscriptionsDialog(self.window, self))

    def process(self):
        f = self.folders()
        if not f:
            return
        src, dst = f
        opts = self.organize_options()
        self.start(lambda: harvester.run_harvest(src, dst, should_stop=self.stop_event.is_set, **opts),
                   "Organize", lambda n: self.notify(f"Done: {n} video(s) organized."))

    def monitor(self):
        f = self.folders()
        if not f:
            return
        src, dst = f
        o = self.organize_options()
        self.start(lambda: harvester.run_monitor(src, dst, o["default_genre"], o["nfo_handling"], o["channel"],
                                                 o["new_show_cb"], self.stop_event), "Monitor")

    # ---------------------------------------------------------------- fixes
    def _folder(self, title) -> str | None:
        return self.window._ask("library_folder", title)

    def reset_show(self):
        shows = sorted(harvester.list_saved_shows())
        if not shows:
            self.window._ask("info", "No saved shows yet: PROCESS ONCE makes them.")
            return
        key = self.window._ask("choose", "Reset Show", "The next file of this show becomes 01x01:", shows)
        if key:
            ok, msg = harvester.reset_show_counter(key)
            self._line(msg)

    def _preview_then_apply(self, label, fn, describe):
        folder = self._folder(label)
        if not folder:
            return

        def done(preview):
            text = describe(preview)
            if text is None:
                self.window._ask("info", "Nothing to change.")
                return
            if self.window._ask("confirm", text):
                self.start(lambda: fn(folder, True), label, lambda r: self._line(f"{label}: done ({describe(r)})"))
        self.start(lambda: fn(folder, False), label + " (preview)", done)

    def fix_titles(self):
        def describe(r):
            n = len(r["renames"]) + len(r["nfos"]) + len(r["plots"])
            if not n:
                return None
            sample = "\n".join(f"{a}\n  → {b}" for a, b in r["renames"][:6])
            return (f"{len(r['renames'])} rename(s), {len(r['nfos'])} NFO title(s), {len(r['plots'])} plot(s) to "
                    f"clean.\n\n{sample}\n\nApply?")
        self._preview_then_apply("Fix Titles", harvester.retitle_extended_files, describe)

    def fix_genre(self):
        genre = self.genre.currentText().strip()
        if not genre:
            self.window._ask("error", "Choose the GENRE to put in first.")
            return

        def describe(r):
            if not r["renames"] and not r["tvshows"]:
                return None
            return (f"Genre “{genre}”: {len(r['renames'])} episode(s) renamed, {len(r['tvshows'])} tvshow.nfo "
                    f"changed. Apply?")
        self._preview_then_apply("Fix Genre", lambda folder, apply: harvester.retitle_genre_in_folder(
            folder, genre, apply), describe)

    def fix_plots(self):
        folder = self._folder("Fix Plots")
        if not folder:
            return
        o = self.organize_options()
        self.start(lambda: harvester.refetch_plots_in_folder(folder, o["playlist_url"], o["cookies_file"],
                                                             o["cookies_from_browser"], self._confirm_cb,
                                                             self.stop_event.is_set),
                   "Fix plots", lambda r: self.notify(f"Done: {len(r)} plot(s) updated."))

    def prune(self):
        folder = self._folder("Prune by Length")
        if not folder:
            return
        lo, hi = self.min_len.value() * 60, self.max_len.value() * 60
        if not lo and not hi:
            self.window._ask("error", "Set MIN LENGTH and / or MAX LENGTH first.")
            return

        def found(result):
            matches, unknown = result
            if not matches:
                self.window._ask("info", "No episodes outside those lengths."
                                 + (f" ({unknown} of unknown length.)" if unknown else ""))
                return
            dlg = PruneDialog(matches, unknown, self)
            if self.window._ask("dialog", dlg):
                gone = [p for p in dlg.ticked() if harvester.delete_episode_files(p)]
                self._line(f"Deleted {len(gone)} episode(s).")
        self.start(lambda: harvester.find_episodes_by_duration(folder, lo or None, hi or None), "Prune", found)

    def fix_movies(self):
        folder = self._folder("Fix Movie NFOs")
        if not folder:
            return
        key = keys.tmdb()
        tmdb = TMDB(key) if key else None
        if tmdb is None:
            self._line("No TMDB key (File > Media Settings): only stream details are filled in.")
        self.start(lambda: nfo.fix_movie_nfos(folder, tmdb, log=harvester.log), "Fix movies",
                   lambda r: self._line(f"Done: {len(r['streams'])} stream details, {len(r['taglines'])} taglines, "
                                        f"{len(r['skipped'])} skipped."))

    def import_summaries(self):
        path = self.window._ask("json_file", "The Harvester's summaries.json")
        if path:
            try:
                n = harvester.import_script_summaries(path)
            except (OSError, ValueError) as e:
                self.window._ask("error", f"That file couldn't be read: {e}")
                return
            self._line(f"{n} show(s) imported.")

    def ytdlp_menu(self):
        missing = harvester.missing_tools()
        if missing:
            why = {"yt-dlp": "yt-dlp (the downloader)",
                   "Deno": "Deno (the JavaScript runtime yt-dlp needs for YouTube)",
                   "FFmpeg": "FFmpeg (joins video and audio, so downloads keep their full quality; about 200 MB)"}
            if self.window._ask("confirm", "Download " + ", ".join(why[m] for m in missing) + " from their GitHub "
                                           "releases into PR7-H's data folder" +
                                           (", and update yt-dlp?" if "yt-dlp" not in missing else "?")):
                update = "yt-dlp" not in missing
                self.start(lambda: (harvester.get_tools(), update and harvester.update_ytdlp(),
                                    harvester.check_environment())[2], "Get tools", self._env)
            return
        self.start(lambda: (harvester.update_ytdlp(), harvester.check_environment())[1], "Update yt-dlp", self._env)

    def open_folder(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
