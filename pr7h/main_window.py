"""PR7-H's window, laid out the way Advanced Renamer's is: the renaming methods on the left (the list, then the
selected method's settings), the files on the right (name, new name, path, size, date, problem), START BATCH.

Every question to the user goes through `_ask(kind, ...)`; tests answer through `window.answers`."""

from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QFont, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QStyledItemDelegate, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                               QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QScrollArea,
                               QPushButton, QSpinBox, QSplitter, QStackedWidget, QStatusBar, QTableView, QVBoxLayout, QWidget)

from . import __version__, finish, rename, settings, theme
from .files import FileItem, human_size, natural_key, scan
from .widgets import Header, SmallKey


SECTIONS = [("renamer", "RENAMER"), ("movies", "MOVIES"), ("tv", "TV SHOWS"), ("music", "MUSIC"), ("tags", "TAGS"),
            ("files", "FILES"), ("harvester", "HARVESTER")]


# The owner's choice (0.9.1): PR7-H's own words (labels, buttons, menus, headings, column headings, the status line)
# are in Bebas Neue. Text whose case means something stays in Inter, Bebas Neue having no lowercase: file names, what
# you type or edit, the rows of every list, table and tree (names, tag values, the methods' find text), and labels
# marked content="true" (plots, paths).
LABEL_FONT = "Bebas Neue"
TEXT_FONT = "Inter"


def mark_content(label: QLabel) -> QLabel:
    """A label showing text where case matters (a plot, a path): Inter, not Bebas Neue."""
    label.setProperty("content", "true")
    return label


def font_rules() -> str:
    b, i = LABEL_FONT, TEXT_FONT
    return f"""
* {{ font-family: "{b}"; font-size: 15px; }}
QPushButton {{ font-size: 15px; font-weight: 400; letter-spacing: 0.8px; }}
QCheckBox, QRadioButton {{ font-size: 15px; }}
QHeaderView::section {{ font-size: 14px; font-weight: 400; letter-spacing: 0.8px; }}
QGroupBox {{ font-size: 16px; font-weight: 400; }}
QLabel[role="field"] {{ font-size: 14px; font-weight: 400; letter-spacing: 0.8px; }}
QLabel[role="heading"] {{ font-size: 22px; font-weight: 400; letter-spacing: 0.6px; }}
QLabel[role="ok"] {{ font-weight: 400; }}
QStatusBar, QStatusBar QLabel {{ font-size: 15px; }}
QMenuBar, QMenu {{ font-size: 15px; letter-spacing: 0.5px; }}
QLineEdit, QSpinBox, QTextEdit, QComboBox[editable="true"], QTableView, QListView, QTreeView, QListWidget,
QComboBox[editable="true"] QAbstractItemView, QLabel[content="true"] {{ font-family: "{i}"; font-size: 13px; }}
QComboBox QAbstractItemView {{ font-family: "{b}"; font-size: 15px; }}
QComboBox[editable="true"] QAbstractItemView {{ font-family: "{i}"; font-size: 13px; }}
"""


def stylesheet() -> str:
    return theme.stylesheet() + font_rules() + f"""
QListWidget#methods {{ background: {theme.BACKGROUND}; border: 1px solid {theme.PANEL_EDGE}; border-radius: 6px; }}
QListWidget#methods::item {{ padding: 6px 4px; border-bottom: 1px solid {theme.PANEL_EDGE}; }}
QListWidget#methods::item:selected {{ background: {theme.qss_gradient(theme.LIT, 0.22)};
    color: {'#FFFFFF' if theme.FINISH == 'obsidian' else theme.TEXT}; }}
QPushButton#start {{ background: {theme.qss_gradient(theme.LIT)}; color: #FFFFFF; border: 1px solid #000000;
    padding: 8px 22px; font-weight: 400; font-size: 17px; letter-spacing: 1.2px; }}
QPushButton#start:hover {{ background: {theme.qss_gradient(theme.LIT * 1.08)}; }}
QPushButton#start:disabled {{ background: {theme.BUTTON}; color: rgba(232,232,234,0.4); border: 1px solid {theme.PANEL_EDGE}; }}
QPushButton#section {{ padding: 6px 16px; border-radius: 4px; letter-spacing: 1px; }}
QPushButton#section:checked {{ background: {theme.qss_gradient(theme.LIT, 0.9)}; color: #FFFFFF; border: 1px solid #000000; }}
QFrame#panel {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {theme.DOCK_TOP}, stop:1 {theme.DOCK_BOTTOM});
    border: 1px solid {theme.PANEL_EDGE}; border-radius: 8px; }}
"""


def apply_look(app: QApplication) -> None:
    app.setPalette(theme.palette())
    app.setStyleSheet(stylesheet())


def field_label(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setProperty("role", "field")
    return lab


# ------------------------------------------------------------------------------------------- method settings
# Each method's settings as (field, label, kind[, choices]): "text", "int", "check", "choice" {value: label} or
# "lines" (a box of lines, with FROM A TEXT FILE…).
SPEC: dict[str, list[tuple]] = {
    "replace": [("find", "Text to find", "text"), ("replace", "Replace with", "text"),
                ("occurrence", "Occurrence", "choice", {"all": "All", "first": "First", "last": "Last"}),
                ("case_sensitive", "Case sensitive", "check"), ("regex", "Use regular expressions", "check")],
    "remove": [("start", "From position", "int"), ("count", "Number of characters", "int"),
               ("from_end", "Count from the end", "check"), ("digits", "Digits", "check"),
               ("spaces", "Spaces", "check"), ("illegal", "Illegal characters  \\ / : * ? \" < > |", "check"),
               ("brackets", "Brackets  ( ) [ ] { }", "check"), ("punctuation", "Punctuation  ! @ # $ % ^ & ~ ; ' , .", "check"),
               ("all_special", "Every special character", "check")],
    "insert": [("text", "Text to insert", "text"), ("position", "Position", "int"),
               ("from_end", "Count from the end", "check")],
    "case": [("case", "New case", "choice", rename.CASES)],
    "number": [("start", "Start at", "int"), ("step", "Step", "int"), ("padding", "Digits (zero padded)", "int"),
               ("position", "Where", "choice", rename.POSITIONS), ("separator", "Separator", "text")],
    "tv": [("show_name", "Show name (optional)", "text"), ("season", "Season", "int"),
           ("episode_start", "First episode", "int"), ("episode_step", "Episode step", "int"),
           ("max_episodes", "Episodes per season (0: one season)", "int"),
           ("format", "Format", "choice", {f: f for f in rename.TV_FORMATS}),
           ("position", "Where", "choice", rename.POSITIONS), ("separator", "Separator", "text")],
    "datetime": [("source", "Date", "choice", rename.DATE_SOURCES), ("format", "Format (strftime)", "text"),
                 ("position", "Where", "choice", {k: v for k, v in rename.POSITIONS.items()}),
                 ("separator", "Separator", "text")],
    "metadata": [("template", "New name", "text"), ("fallback", "When a tag is missing", "text")],
    "trim": [("chars", "Characters to trim", "text"), ("where", "From", "choice", rename.TRIM_WHERE),
             ("collapse", "Make double spaces single", "check"), ("max_length", "Longest name (0: any)", "int")],
    "renumber": [("which", "Which number (0: every one)", "int"), ("from_end", "Count from the end", "check"),
                 ("change", "Add (or take away)", "int"), ("padding", "Digits (zero padded; 0: as it is)", "int")],
    "list": [("names", "New names, one a line", "lines")],
    "list_replace": [("pairs", "One a line:  find | replace with", "lines"),
                     ("case_sensitive", "Case sensitive", "check")],
    "timestamp": [("source", "Date", "choice", rename.TIME_SOURCES), ("custom", "This date (YYYY-MM-DD HH:MM)", "text"),
                  ("shift_minutes", "Shift by minutes (-60: an hour earlier)", "int"),
                  ("set_modified", "Set the modified date", "check"),
                  ("set_created", "Set the created date (Windows)", "check")],
    "attributes": [("read_only", "Read-only", "choice", rename.ATTR_CHOICES),
                   ("hidden", "Hidden (Windows)", "choice", rename.ATTR_CHOICES)],
    "swap": [("delimiter", "Separator", "text"), ("only_selected", "Only the selected files", "check")],
}
HINTS = {
    "metadata": "Any of: {original} {ext} {n} {n:3} {folder} {folder2} {size}; dates {taken} {modified} {created} "
                "{today}, formatted {taken:%Y-%m-%d}; music {artist} {title} {album} {albumartist} {track:2} {year} "
                "{genre} {composer} {discnumber}; photos {model} {make} {width} {height}",
    "trim": "Takes these characters off the ends; a longest name cuts the rest off",
    "renumber": "Changes a number already in the name: “Episode 7” with 2 digits becomes “Episode 07”",
    "list": "The first line names the first file in the list, and so on; a blank line leaves that file's name",
    "list_replace": "Every line is a Replace; “ - | _” turns “ - ” into “_”. Text, not regular expressions",
    "timestamp": "Changes the file's dates, not its name. Batch > Undo puts the old dates back",
    "attributes": "Changes the file's attributes, not its name. Batch > Undo puts them back",
    "datetime": "%Y year, %m month, %d day, %H hour, %M minute, %S second (a colon becomes a dash)",
    "replace": "With regular expressions, \\1 in the replacement is the first group",
    "swap": "“Artist - Title” becomes “Title - Artist”",
}


class MethodEditor(QWidget):
    """The selected method's settings; every change goes straight into the method and calls `changed`."""

    def __init__(self, changed, parent=None, ask=None):
        super().__init__(parent)
        self.changed = changed
        self.ask = ask or (lambda *a: None)          # the window's _ask, for FROM A TEXT FILE…
        self.method: rename.Method | None = None
        self.inputs: dict[str, QWidget] = {}
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(12, 10, 12, 12)
        self.title = QLabel("")
        self.title.setProperty("role", "heading")
        self.lay.addWidget(self.title)
        self.form_host = QWidget()
        self.lay.addWidget(self.form_host)
        self.hint = QLabel("")
        self.hint.setProperty("role", "dim")
        self.hint.setWordWrap(True)
        self.lay.addWidget(self.hint)
        self.lay.addStretch(1)
        self.show_method(None)

    def show_method(self, m: rename.Method | None):
        self.method = m
        self.inputs = {}
        old = self.form_host.layout()
        if old is not None:
            QWidget().setLayout(old)                 # drop the old form (re-parented to a throwaway widget)
        form = QFormLayout(self.form_host)
        form.setContentsMargins(0, 8, 0, 0)
        form.setVerticalSpacing(6)
        # labels above their fields: the panel is narrow, and a field beside a long label would be cut off
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        if m is None:
            self.title.setText("NO METHOD SELECTED")
            self.hint.setText("Add a renaming method with ADD METHOD, then pick it in the list to change its settings.")
            return
        self.title.setText(m.TITLE.upper())
        self.hint.setText(HINTS.get(m.KIND, ""))
        for spec in SPEC.get(m.KIND, []):
            name, label, kind = spec[:3]
            w = self._input(name, label, kind, spec[3] if len(spec) > 3 else None)
            self.inputs[name] = w
            if kind == "check":
                form.addRow(w)
            else:
                form.addRow(field_label(label), w)
        if isinstance(m, rename.FILE_METHODS):
            return                                   # they change the file, not its name: nothing to apply to
        apply = QComboBox()
        for k, v in rename.APPLY_LABELS.items():
            apply.addItem(v, k)
        apply.setCurrentIndex(rename.APPLY_TO.index(m.apply_to))
        apply.currentIndexChanged.connect(lambda _i: self._set("apply_to", apply.currentData()))
        self.inputs["apply_to"] = apply
        form.addRow(field_label("Apply to"), apply)

    def _input(self, name, label, kind, choices):
        m = self.method
        value = getattr(m, name)
        if kind == "text":
            w = QLineEdit(str(value))
            w.textChanged.connect(lambda t: self._set(name, t))
        elif kind == "int":
            w = QSpinBox()
            w.setRange(-99999, 99999)
            w.setValue(int(value))
            w.valueChanged.connect(lambda v: self._set(name, int(v)))
        elif kind == "lines":
            w = QWidget()
            col = QVBoxLayout(w)
            col.setContentsMargins(0, 0, 0, 0)
            box = QPlainTextEdit(str(value))
            box.setMinimumHeight(140)
            box.textChanged.connect(lambda b=box: self._set(name, b.toPlainText()))
            load = QPushButton("FROM A TEXT FILE…")
            load.clicked.connect(lambda _c=False, b=box: self._load_lines(b))
            col.addWidget(box)
            col.addWidget(load, 0, Qt.AlignmentFlag.AlignLeft)
            w.box = box
        elif kind == "check":
            w = QCheckBox(label)
            w.setChecked(bool(value))
            w.toggled.connect(lambda on: self._set(name, bool(on)))
        else:
            w = QComboBox()
            for k, v in choices.items():
                w.addItem(v, k)
            keys = list(choices)
            w.setCurrentIndex(keys.index(value) if value in keys else 0)
            w.currentIndexChanged.connect(lambda _i, w=w: self._set(name, w.currentData()))
        return w

    def _load_lines(self, box: QPlainTextEdit):
        path = self.ask("text_file")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                box.setPlainText(f.read().rstrip("\n"))
        except OSError as e:
            self.ask("error", f"Couldn't read {os.path.basename(path)}: {e.strerror or e}")

    def _set(self, name, value):
        if self.method is not None:
            setattr(self.method, name, value)
            self.changed()


# ------------------------------------------------------------------------------------------- the file list
COLUMNS = ["FILENAME", "NEW FILENAME", "PATH", "SIZE", "MODIFIED", "PROBLEM"]


class FileModel(QAbstractTableModel):
    """The files shown (plain Python lists: the family never uses QStandardItemModel)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[FileItem] = []
        self.names: list[str] = []
        self.problems: list[str | None] = []
        self.steps: list[rename.Step] = []           # where each file goes, its new dates (Copy / Move, Set Dates)

    def set_rows(self, items, names, problems, steps=None):
        steps = steps or []
        same = len(items) == len(self.items)
        if same:
            self.items, self.names, self.problems, self.steps = items, names, problems, steps
            if items:
                self.dataChanged.emit(self.index(0, 0), self.index(len(items) - 1, len(COLUMNS) - 1))
        else:
            self.beginResetModel()
            self.items, self.names, self.problems, self.steps = items, names, problems, steps
            self.endResetModel()

    def new_folder(self, r: int) -> str | None:
        """The folder a Copy / Move puts row r in, when that isn't where it is."""
        if r < len(self.steps):
            folder = os.path.dirname(self.steps[r].target)
            if os.path.normcase(os.path.normpath(folder)) != os.path.normcase(os.path.normpath(self.items[r].folder)):
                return folder
        return None

    def new_date(self, r: int) -> datetime | None:
        return self.steps[r].times.get("modified") if r < len(self.steps) else None

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        it = self.items[r]
        new = self.names[r] if r < len(self.names) else it.name
        prob = self.problems[r] if r < len(self.problems) else None
        if role == Qt.ItemDataRole.DisplayRole:
            if c == 0:
                return it.name
            if c == 1:
                return new
            if c == 2:
                return self.new_folder(r) or it.folder
            if c == 3:
                return "" if it.is_dir else human_size(it.metadata.get("size", 0))
            if c == 4:
                d = self.new_date(r) or it.metadata.get("modified_date")
                return d.strftime("%Y-%m-%d %H:%M") if isinstance(d, datetime) else ""
            if c == 5:
                return prob or ""
        if role == Qt.ItemDataRole.ForegroundRole:
            if c == 5 or (c == 1 and prob):
                return QColor(theme.METER_RED)
            if (c == 1 and new != it.name) or (c == 2 and self.new_folder(r)) or (c == 4 and self.new_date(r)):
                return QColor(theme.LED_ORANGE)
            if c in (2, 3, 4):
                return QColor(theme.TEXT_DIM)
        if role == Qt.ItemDataRole.FontRole and c == 1 and new != it.name:
            f = QFont("Inter")
            f.setWeight(QFont.Weight.DemiBold)
            return f
        if role == Qt.ItemDataRole.ToolTipRole:
            if prob:
                return prob
            if c == 2 and self.new_folder(r):
                return f"Now in {it.folder}"
            if c == 4 and self.new_date(r):
                d = it.metadata.get("modified_date")
                return f"Now {d.strftime('%Y-%m-%d %H:%M')}" if isinstance(d, datetime) else None
            return it.path
        if role == Qt.ItemDataRole.TextAlignmentRole and c == 3:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None


class ElideStart(QStyledItemDelegate):
    """A folder too long for its column loses its start, not its end: the end is where a Copy / Move puts it."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.textElideMode = Qt.TextElideMode.ElideLeft


class FileTable(QTableView):
    """Takes files and folders dropped from Explorer."""

    def __init__(self, drop, parent=None):
        super().__init__(parent)
        self.drop = drop
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            e.acceptProposedAction()
            self.drop(paths)
        else:
            super().dropEvent(e)


# ------------------------------------------------------------------------------------------- the window
class MainWindow(QMainWindow):
    def __init__(self, paths: list[str] | None = None):
        super().__init__()
        self.setWindowTitle("Paragon PR7-H")
        self.resize(1360, 820)
        self.answers: dict = {}                      # tests: kind -> answer (or a function of the question)
        self.items: list[FileItem] = []
        self.methods: list[rename.Method] = []
        self.history = rename.History()
        self.last_batch: rename.Batch | None = None
        # Undo (Ctrl+Z) takes back the newest of everything done this session, rename batch or tag save: undo_order
        # says which ("batch" / "tags"). Tag saves are kept here (the files' whole tags as they were, in memory: a
        # mutagen tag can't be kept on disk); batches in the history, which outlives the session.
        self.undo_order: list[str] = []
        self.tag_steps: list[list] = []
        self.acts: dict[str, QAction] = {}
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)          # typing in a field previews once it pauses, not per key
        self._preview_timer.timeout.connect(self.refresh)
        self._build()
        self._menus()
        self._window_keys()
        self.setAcceptDrops(True)
        self.methods_changed()
        if paths:
            self.open_paths(paths)

    # ---------------------------------------------------------------- building
    def _build(self):
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = Header("RENAMER")
        outer.addWidget(self.header)
        # the sections, as tinyMediaManager's sidebar: the renamer, then the media libraries
        nav = QHBoxLayout()
        nav.setContentsMargins(14, 8, 14, 0)
        nav.setSpacing(4)
        self.section_buttons: dict[str, QPushButton] = {}
        self.sections: dict[str, QWidget] = {}
        self.stack = QStackedWidget()
        for key, label in SECTIONS:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setObjectName("section")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self.show_section(k))
            nav.addWidget(b)
            self.section_buttons[key] = b
        nav.addStretch(1)
        outer.addLayout(nav)
        outer.addWidget(self.stack, 1)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14, 12, 14, 10)
        bl.setSpacing(10)
        self.add_section("renamer", body)

        # toolbar: what's in the list on the left, the batch on the right
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.add_files_btn = SmallKey("addfile", "Add files (Ctrl+O)")
        self.add_folder_btn = SmallKey("addfolder", "Add a folder's files (Ctrl+Shift+O)")
        self.remove_btn = SmallKey("remove", "Remove the selected files from the list (Delete)")
        self.clear_btn = SmallKey("clear", "Clear the list")
        self.undo_btn = SmallKey("undo", "Undo the last batch or tag save (Ctrl+Z)")
        self.add_files_btn.clicked.connect(self.add_files)
        self.add_folder_btn.clicked.connect(self.add_folder)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.clear_btn.clicked.connect(self.clear)
        self.undo_btn.clicked.connect(self.undo)
        for b in (self.add_files_btn, self.add_folder_btn, self.remove_btn, self.clear_btn):
            bar.addWidget(b)
        bar.addSpacing(10)
        self.recursive = QCheckBox("SUBFOLDERS")
        self.recursive.setToolTip("Adding a folder also adds the files in the folders inside it")
        self.recursive.setChecked(settings.get_bool("recursive", False))
        self.recursive.toggled.connect(lambda on: settings.set("recursive", on))
        self.with_folders = QCheckBox("FOLDERS TOO")
        self.with_folders.setToolTip("Adding a folder also adds the folders inside it, to rename them")
        self.with_folders.setChecked(settings.get_bool("include_folders", False))
        self.with_folders.toggled.connect(lambda on: settings.set("include_folders", on))
        bar.addWidget(self.recursive)
        bar.addWidget(self.with_folders)
        bar.addSpacing(10)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter: part of a name, or extensions like .mkv,.mp4")
        self.filter.setClearButtonEnabled(True)
        self.filter.setMinimumWidth(260)
        self.filter.textChanged.connect(lambda _t: self.schedule())
        bar.addWidget(self.filter, 1)
        bar.addWidget(self.undo_btn)
        self.start_btn = QPushButton("START BATCH")
        self.start_btn.setObjectName("start")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.start_batch)
        bar.addWidget(self.start_btn)
        bl.addLayout(bar)

        # Advanced Renamer's batch mode: rename in place, or copy / move into an output folder (a pattern: the tags of
        # New Name make folders, e.g. D:\Photos\{taken:%Y}\{taken:%m})
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        mode_row.addWidget(field_label("Batch mode"))
        self.mode = QComboBox()
        for k, v in rename.MODES.items():
            self.mode.addItem(v.upper(), k)
        saved = settings.get("batch_mode", "rename")
        self.mode.setCurrentIndex(max(0, list(rename.MODES).index(saved) if saved in rename.MODES else 0))
        self.mode.setToolTip("Rename the files where they are, or copy or move them (with their new names) "
                             "into the output folder")
        self.mode.currentIndexChanged.connect(self._mode_changed)
        mode_row.addWidget(self.mode)
        mode_row.addSpacing(10)
        self.output_label = field_label("Output folder")
        mode_row.addWidget(self.output_label)
        self.output = QLineEdit(settings.get("output_folder", ""))
        self.output.setPlaceholderText("A folder, or a pattern like D:\\Music\\{artist}\\{album} "
                                       "(empty: each file's own folder; no drive: inside it)")
        self.output.setClearButtonEnabled(True)
        self.output.textChanged.connect(lambda t: (settings.set("output_folder", t), self.schedule()))
        mode_row.addWidget(self.output, 1)
        self.browse_btn = QPushButton("BROWSE…")
        self.browse_btn.clicked.connect(self.choose_output)
        mode_row.addWidget(self.browse_btn)
        bl.addLayout(mode_row)
        self._mode_changed()

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        bl.addWidget(split, 1)

        # left: the methods
        left = QFrame()
        left.setObjectName("panel")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(10, 10, 10, 10)
        ll.setSpacing(8)
        top = QHBoxLayout()
        title = QLabel("RENAMING METHODS")
        title.setProperty("role", "field")
        top.addWidget(title)
        top.addStretch(1)
        self.add_method_btn = QPushButton("ADD METHOD")
        self.add_method_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.method_menu = QMenu(self)
        for kind, cls in rename.METHODS.items():
            a = self.method_menu.addAction(cls.TITLE)
            a.triggered.connect(lambda _c=False, k=kind: self.add_method(k))
        self.add_method_btn.setMenu(self.method_menu)
        top.addWidget(self.add_method_btn)
        ll.addLayout(top)
        self.method_list = QListWidget()
        self.method_list.setObjectName("methods")
        self.method_list.setMinimumHeight(250)  # five methods without scrolling
        self.method_list.currentRowChanged.connect(self._method_selected)
        self.method_list.itemChanged.connect(self._method_toggled)
        ll.addWidget(self.method_list, 2)
        keys = QHBoxLayout()
        self.up_btn = SmallKey("up", "Move the method up (it runs earlier)")
        self.down_btn = SmallKey("down", "Move the method down (it runs later)")
        self.del_btn = SmallKey("close", "Remove the method")
        self.up_btn.clicked.connect(lambda: self.move_method(-1))
        self.down_btn.clicked.connect(lambda: self.move_method(1))
        self.del_btn.clicked.connect(self.remove_method)
        for b in (self.up_btn, self.down_btn, self.del_btn):
            keys.addWidget(b)
        keys.addStretch(1)
        self.preset_btn = QPushButton("PRESETS")
        self.preset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preset_menu = QMenu(self)
        self.preset_menu.aboutToShow.connect(lambda: self._fill_preset_menu(self.preset_menu))
        self.preset_btn.setMenu(self.preset_menu)
        keys.addWidget(self.preset_btn)
        ll.addLayout(keys)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.PANEL_EDGE};")
        line.setObjectName("gap")
        ll.addWidget(line)
        self.editor = MethodEditor(self._method_edited, ask=self._ask)
        # in a scroll area: a long method (TV Episode has nine settings) scrolls here instead of making the window
        # taller than the screen
        self.editor_scroll = QScrollArea()
        self.editor_scroll.setWidget(self.editor)
        self.editor_scroll.setWidgetResizable(True)
        self.editor_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        ll.addWidget(self.editor_scroll, 3)
        left.setMinimumWidth(340)
        split.addWidget(left)
        self.methods_panel = left

        # right: the files
        self.model = FileModel(self)
        self.table = FileTable(self.open_paths)
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.path_delegate = ElideStart(self.table)
        self.table.setItemDelegateForColumn(2, self.path_delegate)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        hh = self.table.horizontalHeader()
        hh.setSectionsClickable(True)
        hh.sectionClicked.connect(self.sort_by)
        hh.setStretchLastSection(True)
        for col, wdt in enumerate((300, 340, 200, 80, 130, 200)):
            self.table.setColumnWidth(col, wdt)
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._selection_changed())
        self.table.doubleClicked.connect(self._open_row)
        split.addWidget(self.table)
        split.setStretchFactor(1, 1)
        split.setSizes([380, 980])
        self.setCentralWidget(central)
        from .movies_ui import MoviesPage
        self.movies = MoviesPage(self)
        self.add_section("movies", self.movies)
        from .tv_ui import TVPage
        self.tv = TVPage(self)
        self.add_section("tv", self.tv)
        from .music_ui import MusicPage
        self.music = MusicPage(self)
        self.add_section("music", self.music)
        from .tagger.page import TagsPage
        from .tagger.settings import migrate_from_pr7l
        self.pr7l_settings = migrate_from_pr7l()        # once: PR7-L's settings become TAGS' (PR7-L retired in 0.8)
        self.tags = TagsPage(self)
        self.add_section("tags", self.tags)
        from .library_ui import FilesPage
        self.files = FilesPage(self)
        self.add_section("files", self.files)
        from .harvester_ui import HarvesterPage
        self.harvester = HarvesterPage(self)
        self.add_section("harvester", self.harvester)

        sb = QStatusBar()
        self.count_label = QLabel("")
        self.status_label = QLabel("")
        self.progress = QProgressBar()
        self.progress.setFixedWidth(180)
        self.progress.setTextVisible(False)
        self.progress.hide()
        sb.addWidget(self.count_label)
        sb.addWidget(self.status_label, 1)
        sb.addPermanentWidget(self.progress)
        self.setStatusBar(sb)
        self.show_section(settings.get("section", "renamer"))

    def add_section(self, key: str, page: QWidget):
        self.sections[key] = page
        self.stack.addWidget(page)

    def show_section(self, key: str):
        if key not in self.sections:
            key = "renamer"
        for k, b in self.section_buttons.items():
            b.setChecked(k == key)
            b.setVisible(k in self.sections)
        self.stack.setCurrentWidget(self.sections[key])
        self.header.subtitle = dict(SECTIONS)[key]
        self.header.update()
        settings.set("section", key)
        self.current_section = key
        self.status("")                                   # the last section's message doesn't belong here
        self._window_keys()
        page = self.sections[key]
        if hasattr(page, "activate"):
            page.activate()
        elif key == "renamer":
            self.refresh()

    def _window_keys(self):
        """In TAGS its own menus use Ctrl+O, Ctrl+R and Del (as Mp3tag's): the window's actions with those keys rest
        there, since Qt fires neither of two shortcuts that clash."""
        from .tagger.page import WINDOW_KEYS_TAKEN
        in_tags = getattr(self, "current_section", "") == "tags"
        for k in WINDOW_KEYS_TAKEN:
            if k in self.acts:
                self.acts[k].setEnabled(not in_tags)

    def _menus(self):
        mb = self.menuBar()

        def act(menu, key, text, slot, shortcut=None, checkable=False):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            a.setCheckable(checkable)
            a.triggered.connect(slot)
            menu.addAction(a)
            self.acts[key] = a
            return a

        f = mb.addMenu("&File")
        act(f, "add_files", "Add Files…", self.add_files, "Ctrl+O")
        act(f, "add_folder", "Add Folder…", self.add_folder, "Ctrl+Shift+O")
        act(f, "remove", "Remove Selected from List", self.remove_selected, "Delete")
        act(f, "clear", "Clear List", self.clear, "Ctrl+Shift+Delete")
        f.addSeparator()
        act(f, "media_settings", "Media Settings…", self.media_settings)
        f.addSeparator()
        act(f, "export_log", "Export Log…", self.export_log)
        f.addSeparator()
        act(f, "exit", "Exit", self.close, "Alt+F4")

        m = mb.addMenu("&Methods")
        add = m.addMenu("Add Method")
        for kind, cls in rename.METHODS.items():
            a = add.addAction(cls.TITLE)
            a.triggered.connect(lambda _c=False, k=kind: self.add_method(k))
        act(m, "method_up", "Move Up", lambda: self.move_method(-1), "Ctrl+Up")
        act(m, "method_down", "Move Down", lambda: self.move_method(1), "Ctrl+Down")
        act(m, "method_remove", "Remove Method", self.remove_method)
        act(m, "methods_clear", "Remove All Methods", self.clear_methods)

        p = mb.addMenu("&Presets")
        self.presets_menu = p
        p.aboutToShow.connect(lambda: self._fill_preset_menu(p))
        self._fill_preset_menu(p)

        t = mb.addMenu("&Tags")
        act(t, "tag_editor", "Tag Editor…", lambda: self.tag_editor(self.renamer_audio()), "Ctrl+T")
        act(t, "album_lookup", "MusicBrainz Album Lookup…", lambda: self.album_lookup(self.renamer_audio()))
        t.addSeparator()
        act(t, "tag_to_filename", "Tag → Filename…", lambda: self.tag_filename("tag_to_filename", self.renamer_audio()))
        act(t, "filename_to_tag", "Filename → Tag…", lambda: self.tag_filename("filename_to_tag", self.renamer_audio()))

        b = mb.addMenu("&Batch")
        act(b, "start", "Start Batch", self.start_batch, "Ctrl+R")
        act(b, "undo", "Undo", self.undo, "Ctrl+Z")

        v = mb.addMenu("&View")
        group = QActionGroup(self)
        for name in finish.NAMES:
            a = act(v, f"finish_{name}", name.upper(), lambda _c=False, n=name: self.set_finish(n), checkable=True)
            group.addAction(a)
        self.acts[f"finish_{theme.FINISH}"].setChecked(True)
        v.addSeparator()
        act(v, "files_only", "Files Only", self.set_files_only, "F11", checkable=True)

        h = mb.addMenu("&Help")
        act(h, "updates", "Check for Updates…", self.check_updates)
        act(h, "about", "About Paragon PR7-H", self.about)

    def set_files_only(self, on: bool):
        """The original's Files pop-out: the renamer's list alone, as large as the window (F11 again brings the
        methods back)."""
        self.methods_panel.setVisible(not on)
        self.acts["files_only"].setChecked(on)
        if on:
            self.show_section("renamer")

    def manage_presets(self):
        """The original's Preset Manager: every saved preset with its date; LOAD and DELETE."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Manage Presets")
        dlg.resize(520, 420)
        lay = QVBoxLayout(dlg)
        lst = QListWidget()
        lay.addWidget(lst, 1)

        def fill():
            lst.clear()
            for name, path in rename.list_presets():
                try:
                    when = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
                except OSError:
                    when = ""
                it = QListWidgetItem(f"{name}    {when}")
                it.setData(Qt.ItemDataRole.UserRole, str(path))
                lst.addItem(it)
            if not lst.count():
                lst.addItem("No presets saved")

        def current():
            it = lst.currentItem()
            return it.data(Qt.ItemDataRole.UserRole) if it else None

        def delete():
            p = current()
            if p and self._ask("confirm", f"Delete the preset “{lst.currentItem().text().split('    ')[0]}”?"):
                try:
                    os.remove(p)
                except OSError as e:
                    self._ask("error", f"It couldn't be deleted: {e}")
                fill()

        def load():
            p = current()
            if p:
                self.load_preset(p)
                dlg.accept()
        row = QHBoxLayout()
        for text, slot in (("LOAD", load), ("DELETE", delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("CLOSE")
        close.clicked.connect(dlg.reject)
        row.addWidget(close)
        lay.addLayout(row)
        lst.itemDoubleClicked.connect(lambda _i: load())
        fill()
        dlg.list, dlg.fill, dlg.delete, dlg.load = lst, fill, delete, load
        self._ask("dialog", dlg)

    def _fill_preset_menu(self, menu: QMenu):
        menu.clear()
        a = menu.addAction("Save Preset…")
        a.triggered.connect(self.save_preset)
        self.acts["save_preset"] = a
        presets = rename.list_presets()
        if presets:
            menu.addSeparator()
            for name, path in presets:
                a = menu.addAction(name)
                a.triggered.connect(lambda _c=False, p=path: self.load_preset(p))
        menu.addSeparator()
        a = menu.addAction("Load Preset File…")
        a.triggered.connect(lambda: self.load_preset(None))
        a = menu.addAction("Import PyRenamer Presets")
        a.triggered.connect(self.import_pyrenamer)
        self.acts["import_pyrenamer"] = a
        a = menu.addAction("Manage Presets…")
        a.triggered.connect(self.manage_presets)
        self.acts["manage_presets"] = a
        a = menu.addAction("Open Presets Folder")
        a.triggered.connect(lambda: self._open_folder(rename.presets_dir()))

    # ---------------------------------------------------------------- questions
    def _ask(self, kind: str, *args):
        if kind in self.answers:
            a = self.answers[kind]
            return a(*args) if callable(a) else a
        last = settings.get("last_dir", os.path.expanduser("~"))
        if kind == "files":
            files, _ = QFileDialog.getOpenFileNames(self, "Add Files", last)
            return files
        if kind == "folder":
            return QFileDialog.getExistingDirectory(self, "Add Folder", last) or None
        if kind == "confirm":
            return QMessageBox.question(self, "Start Batch", args[0]) == QMessageBox.StandardButton.Yes
        if kind == "preset_name":
            text, ok = QInputDialog.getText(self, "Save Preset", "Preset name:")
            return text.strip() if ok and text.strip() else None
        if kind == "preset_file":
            path, _ = QFileDialog.getOpenFileName(self, "Load Preset", str(rename.presets_dir()),
                                                  "Presets (*.json);;All files (*)")
            return path or None
        if kind == "log_file":
            path, _ = QFileDialog.getSaveFileName(self, "Export Log", os.path.join(last, "PR7-H log.txt"),
                                                  "Text (*.txt);;CSV (*.csv);;JSON (*.json)")
            return path or None
        if kind == "library_folder":
            return QFileDialog.getExistingDirectory(self, args[0] if args else "Select a Folder", last) or None
        if kind == "cookies_file":
            path, _ = QFileDialog.getOpenFileName(self, "Choose a cookies.txt", last,
                                                  "Cookies (*.txt);;All files (*)")
            return path or None
        if kind == "image_file":
            path, _ = QFileDialog.getOpenFileName(self, "Choose a Picture", last, "Pictures (*.jpg *.jpeg *.png)")
            return path or None
        if kind == "save_image":
            path, _ = QFileDialog.getSaveFileName(self, "Save the Cover", args[0], "Pictures (*.jpg *.png)")
            return path or None
        if kind == "choose":
            text, ok = QInputDialog.getItem(self, args[0], args[1], args[2], 0, False)
            return text if ok else None
        if kind == "text_file":
            path, _ = QFileDialog.getOpenFileName(self, "Lines From a Text File", last, "Text (*.txt *.csv);;All files (*)")
            return path or None
        if kind == "output_folder":
            return QFileDialog.getExistingDirectory(self, "Output Folder", last) or None
        if kind == "json_file":
            path, _ = QFileDialog.getOpenFileName(self, args[0], last, "JSON (*.json)")
            return path or None
        if kind == "dialog":
            return args[0].exec() == QDialog.DialogCode.Accepted
        if kind == "save_tags":
            return QMessageBox.question(self, "Paragon PR7-H", f"Save the changes to {args[0]} file(s)?",
                                        QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard,
                                        QMessageBox.StandardButton.Save) == QMessageBox.StandardButton.Save
        if kind == "discogs_token":
            text, ok = QInputDialog.getText(
                self, "Discogs token",
                "Searching Discogs needs your personal access token (free):\n"
                "discogs.com > Settings > Developers > Generate new token.\n\n"
                "Paste it here. PR7-H keeps it with your other keys (TAGS > File > Options to change it).",
                QLineEdit.EchoMode.Password)
            return text.strip() if ok else None
        if kind == "info":
            QMessageBox.information(self, "Paragon PR7-H", args[0])
            return None
        if kind == "error":
            QMessageBox.warning(self, "Paragon PR7-H", args[0])
            return None
        return None

    def open_tags(self, paths: list[str]):
        """Explorer's "Tag with PR7-H" (PR7-L's entry): the files and folders become TAGS' list."""
        self.tags._restored = True
        self.show_section("tags")
        self.tags.open_paths(paths)
        if self.isMinimized():
            self.showNormal()

    # ---------------------------------------------------------------- the list
    def open_paths(self, paths: list[str]):
        """Add files, and folders' contents (with the SUBFOLDERS / FOLDERS TOO choices); files already in the list
        aren't added twice."""
        found = scan([p for p in paths if p], self.recursive.isChecked(), self.with_folders.isChecked())
        have = {os.path.normcase(it.path) for it in self.items}
        added = 0
        for p in found:
            k = os.path.normcase(p)
            if k not in have:
                have.add(k)
                self.items.append(FileItem.of(p))
                added += 1
        if paths:
            first = paths[0]
            settings.set("last_dir", first if os.path.isdir(first) else os.path.dirname(first))
        self.refresh()
        self.status(f"Added {added} item{'s' if added != 1 else ''}" if added else "Nothing new to add")
        return added

    def add_files(self):
        files = self._ask("files")
        if files:
            self.open_paths(list(files))

    def add_folder(self):
        folder = self._ask("folder")
        if folder:
            self.open_paths([folder])

    def clear(self):
        self.items.clear()
        self.refresh()

    def remove_selected(self):
        rows = self._selected_rows()
        if not rows:
            return
        gone = {id(self.model.items[r]) for r in rows}
        self.items = [it for it in self.items if id(it) not in gone]
        self.table.clearSelection()
        self.refresh()

    def sort_by(self, column: int):
        """Click a heading to sort (numbering follows the list's order, as in Advanced Renamer); again to reverse."""
        keys = {0: lambda it: natural_key(it.name), 1: lambda it: natural_key(it.name),
                2: lambda it: natural_key(it.folder), 3: lambda it: it.metadata.get("size", 0),
                4: lambda it: it.metadata.get("modified_date") or datetime.min}
        if column not in keys:
            return
        reverse = getattr(self, "_sorted", None) == (column, False)
        self.items.sort(key=keys[column], reverse=reverse)
        self._sorted = (column, reverse)
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().setSortIndicator(
            column, Qt.SortOrder.DescendingOrder if reverse else Qt.SortOrder.AscendingOrder)
        self.refresh()

    def shown(self) -> list[FileItem]:
        """The files that pass the filter: the ones previewed, numbered and renamed."""
        text = self.filter.text().strip().lower()
        if not text:
            return list(self.items)
        parts = [t.strip() for t in text.split(",") if t.strip()]
        if parts and all(p.startswith(".") for p in parts):
            return [it for it in self.items if os.path.splitext(it.name)[1].lower() in parts]
        return [it for it in self.items if text in it.name.lower()]

    def _selected_rows(self) -> list[int]:
        return sorted({i.row() for i in self.table.selectionModel().selectedRows()})

    def _selection_changed(self):
        if any(isinstance(m, rename.Swap) and m.only_selected and m.enabled for m in self.methods):
            self.schedule()

    def _open_row(self, index):
        if index.isValid() and index.row() < len(self.model.items):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.model.items[index.row()].path))

    # ---------------------------------------------------------------- methods
    def add_method(self, kind: str):
        m = rename.METHODS[kind]()
        self.methods.append(m)
        self.methods_changed(select=len(self.methods) - 1)
        return m

    def remove_method(self):
        r = self.method_list.currentRow()
        if 0 <= r < len(self.methods):
            del self.methods[r]
            self.methods_changed(select=min(r, len(self.methods) - 1))

    def clear_methods(self):
        self.methods.clear()
        self.methods_changed()

    def move_method(self, step: int):
        r = self.method_list.currentRow()
        t = r + step
        if 0 <= r < len(self.methods) and 0 <= t < len(self.methods):
            self.methods[r], self.methods[t] = self.methods[t], self.methods[r]
            self.methods_changed(select=t)

    def methods_changed(self, select: int | None = None):
        """Redraw the method list (numbered, as Advanced Renamer numbers them) and preview."""
        self.method_list.blockSignals(True)
        self.method_list.clear()
        for i, m in enumerate(self.methods):
            item = QListWidgetItem(self._method_text(i, m))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if m.enabled else Qt.CheckState.Unchecked)
            item.setSizeHint(QSize(0, 46))
            self.method_list.addItem(item)
        self.method_list.blockSignals(False)
        if select is not None and 0 <= select < len(self.methods):
            self.method_list.setCurrentRow(select)
        else:
            self.editor.show_method(None)
        for b in (self.up_btn, self.down_btn, self.del_btn):
            b.setEnabled(bool(self.methods))
        self.schedule()

    @staticmethod
    def _method_text(i: int, m: rename.Method) -> str:
        where = "" if m.apply_to == "name" else f"  ·  {rename.APPLY_LABELS[m.apply_to].lower()}"
        return f"{i + 1}. {m.TITLE.upper()}\n{m.summary()}{where}"

    def _method_selected(self, row: int):
        self.editor.show_method(self.methods[row] if 0 <= row < len(self.methods) else None)

    def _method_toggled(self, item: QListWidgetItem):
        r = self.method_list.row(item)
        if 0 <= r < len(self.methods):
            self.methods[r].enabled = item.checkState() == Qt.CheckState.Checked
            self.schedule()

    def _method_edited(self):
        r = self.method_list.currentRow()
        if 0 <= r < len(self.methods):
            item = self.method_list.item(r)
            self.method_list.blockSignals(True)
            item.setText(self._method_text(r, self.methods[r]))
            self.method_list.blockSignals(False)
        self.schedule()

    # ---------------------------------------------------------------- batch mode
    def batch_mode(self) -> str:
        return self.mode.currentData() or "rename"

    def _mode_changed(self, _i=None):
        mode = self.batch_mode()
        settings.set("batch_mode", mode)
        for w in (self.output_label, self.output, self.browse_btn):
            w.setEnabled(mode != "rename")           # Rename leaves files where they are
        self.schedule()

    def choose_output(self):
        folder = self._ask("output_folder")
        if folder:
            self.output.setText(os.path.normpath(folder))

    # ---------------------------------------------------------------- preview
    def schedule(self):
        self._preview_timer.start()

    def refresh(self):
        """Work out every shown file's new name and its problem, and show them."""
        self._preview_timer.stop()
        items = self.shown()
        selected = set()
        if any(isinstance(m, rename.Swap) and m.only_selected for m in self.methods):
            current = {id(self.model.items[r]) for r in self._selected_rows() if r < len(self.model.items)}
            selected = {i for i, it in enumerate(items) if id(it) in current}
        mode = self.batch_mode()
        steps = rename.plan(items, self.methods, mode, self.output.text().strip(), selected)
        names = [st.name for st in steps]
        probs = rename.check(steps, mode)
        self.model.set_rows(items, names, probs, steps)
        changing = sum(1 for st in steps if st.moves or st.changes_file)
        placed = sum(1 for st in steps if st.moves)
        touched = sum(1 for st in steps if st.changes_file)
        bad = sum(1 for p in probs if p)
        hidden = len(self.items) - len(items)
        text = f"{len(items)} item{'s' if len(items) != 1 else ''}"
        if hidden:
            text += f" shown ({hidden} filtered out)"
        text += f"  ·  {placed} to {mode}"
        if touched:
            text += f"  ·  {touched} with new dates or attributes"
        if bad:
            text += f"  ·  {bad} with problems"
        if getattr(self, "current_section", "renamer") == "renamer":
            self.count_label.setText(text)
        self.start_btn.setEnabled(changing > 0 and not bad)
        can_undo = self.history.last_undoable() is not None or bool(self.tag_steps)
        self.undo_btn.setEnabled(can_undo)
        if "undo" in self.acts:
            self.acts["undo"].setEnabled(can_undo)

    def status(self, text: str):
        self.status_label.setText(text)

    # ---------------------------------------------------------------- the batch
    def start_batch(self):
        self.refresh()
        mode = self.batch_mode()
        items, probs = self.model.items, self.model.problems
        steps = [st for st in self.model.steps if st.moves or st.changes_file]
        if not steps:
            self.status("Nothing to do")
            return None
        if any(probs):
            self._ask("error", "Some new names have problems (the PROBLEM column says why). Nothing was done.")
            return None
        placed = sum(1 for st in steps if st.moves)
        touched = sum(1 for st in steps if st.changes_file)
        s = lambda n: "s" if n != 1 else ""  # noqa: E731
        lines = []
        if placed:
            verb = {"copy": "Copy", "move": "Move"}.get(mode, "Rename")
            where = {"copy": " into the output folder", "move": " into the output folder"}.get(mode, "")
            if mode != "rename" and not self.output.text().strip():
                where = ""
            lines.append(f"{verb} {placed} item{s(placed)}{where}?")
        if touched:
            what = "the copies" if mode == "copy" else f"{touched} item{s(touched)}"
            lines.append(f"{'Then change' if placed else 'Change'} the dates or attributes of {what}"
                         f"{'.' if placed else '?'}")
        hidden = len(self.items) - len(items)
        if hidden:
            lines.append(f"\n{hidden} filtered-out item{'s are' if hidden != 1 else ' is'} left as they are.")
        lines.append("\nBatch > Undo (Ctrl+Z) " + ("deletes the copies again." if mode == "copy" and placed
                                                   else "puts them back."))
        if not self._ask("confirm", "\n".join(lines)):
            return None
        batch = self._run(lambda progress: rename.execute(steps, mode, progress))
        self._after_batch(batch, mode)
        self._report(batch, {"copy": "Copied", "move": "Moved"}.get(mode, "Renamed"))
        return batch

    def _after_batch(self, batch: rename.Batch, mode: str):
        """The list follows renamed and moved files (copies leave the originals where they are); dates and attributes
        changed are read again; the batch goes into the history for Undo."""
        by_path = {os.path.normcase(it.path): it for it in self.items}
        for old, new in batch.renamed:
            it = by_path.get(os.path.normcase(old))
            if it is not None:
                it.moved_to(new)
        if batch.changed:
            for it in self.items:
                it.forget_metadata()
        self.history.add(batch)
        if batch.did_something:
            self.undo_order.append("batch")
        self.last_batch = batch
        self.files_moved(batch.renamed)
        self.refresh()

    # ---------------------------------------------------------------- music (the renamer's Tags menu and MUSIC)
    def renamer_audio(self) -> list[str]:
        """The renamer's selected music files, or every shown one when none is selected."""
        from .tags import is_audio
        rows = self._selected_rows()
        items = [self.model.items[r] for r in rows if r < len(self.model.items)] if rows else self.shown()
        return [it.path for it in items if not it.is_dir and is_audio(it.path)]

    def _music_files(self, files: list[str]) -> list[str] | None:
        if not files:
            self._ask("error", "No music files: select some in the list (MP3, FLAC, M4A, OGG, Opus …).")
            return None
        return files

    def _after_tags(self):
        for it in self.items:
            it.forget_metadata()
        self.refresh()
        if self.current_section == "music":
            self.music.show_album()

    def tag_editor(self, files: list[str]):
        if self._music_files(files):
            from .music_ui import TagEditor
            self._ask("dialog", TagEditor(files, self, self))
            self._after_tags()

    def album_lookup(self, files: list[str]):
        if self._music_files(files):
            from .music_ui import AlbumLookup
            self._ask("dialog", AlbumLookup(files, self, self))
            self._after_tags()

    def tag_filename(self, mode: str, files: list[str]):
        if self._music_files(files):
            from .music_ui import TagFilenameDialog
            dlg = TagFilenameDialog(mode, files, self, self)
            if self._ask("dialog", dlg) and dlg.batch is not None and self.current_section == "music":
                self.music.rescan_album()
            self._after_tags()

    def record_batch(self, batch: rename.Batch):
        """A batch the media sections ran (movie, episode, tag -> filename renames): into the history, so Undo Batch
        takes it back, and the renamer's list follows the files."""
        by_path = {os.path.normcase(it.path): it for it in self.items}
        for old, new in batch.renamed:
            it = by_path.get(os.path.normcase(old))
            if it is not None:
                it.moved_to(new)
        self.history.add(batch)
        if batch.did_something:
            self.undo_order.append("batch")
        self.last_batch = batch
        self.files_moved(batch.renamed)
        self.refresh()

    def record_tag_step(self, step: list) -> None:
        """A tag save (the MUSIC section's or TAGS'): the files' tags as they were, and any renames that came with it
        (tagger.convert.Rename), so Undo puts it all back."""
        if step:
            self.tag_steps.append(list(step))
            del self.tag_steps[:-rename.History.KEEP]
            self.undo_order.append("tags")
            self.refresh()

    def undo(self):
        """Ctrl+Z: the newest thing done this session; when the session has nothing left, the history's batches
        (from earlier sessions too)."""
        while self.undo_order:
            kind = self.undo_order.pop()
            if kind == "tags" and self.tag_steps:
                return self.undo_tags()
            if kind == "batch" and self.history.last_undoable() is not None:
                return self.undo_batch()
        return self.undo_batch()

    def undo_tags(self):
        from .tagger import convert
        from .tagger import tags as engine
        from .tags import options
        step = self.tag_steps.pop()
        renames = [r for r in step if isinstance(r, convert.Rename)]
        snaps = [s for s in step if not isinstance(s, convert.Rename)]
        errors = convert.undo_renames(renames)
        self.files_moved([(r.new, r.old) for r in renames])
        for s in snaps:
            try:
                engine.restore(s, options())
            except Exception as e:  # noqa: BLE001 - every file's own error is listed
                errors.append(f"{os.path.basename(s.path)}: {e}")
        self.files_changed([s.path for s in snaps])
        self.refresh()
        self.status(f"Put back the tags of {len(snaps)} file(s)" + (f" and {len(renames)} name(s)" if renames else ""))
        if errors:
            self._ask("error", "These couldn't be put back:\n\n" + "\n".join(errors[:12]))
        return step

    def files_changed(self, paths: list[str]) -> None:
        """Files whose tags changed outside a section (Undo): every section showing them reads them again."""
        for page in self.sections.values():
            if page is not self and hasattr(page, "tags_changed"):
                page.tags_changed(list(paths))

    def files_moved(self, pairs, source=None) -> None:
        """Files renamed (a batch, its undo, a tag rename): the renamer's list and the sections that list files follow
        them (but `source`, which already has)."""
        pairs = [(o, n) for o, n in pairs]
        if not pairs:
            return
        by_path = {os.path.normcase(it.path): it for it in self.items}
        for old, new in pairs:
            it = by_path.get(os.path.normcase(old))
            if it is not None:
                it.moved_to(new)
        for page in self.sections.values():
            if page is not source and hasattr(page, "files_moved"):
                page.files_moved(pairs)

    def files_moved_elsewhere(self, source, pairs) -> None:
        self.files_moved(pairs, source)
        self.refresh()

    def files_changed_elsewhere(self, source, paths) -> None:
        """A section saved tags: the others showing those files read them again."""
        for page in self.sections.values():
            if page is not source and page is not self and hasattr(page, "tags_changed"):
                page.tags_changed([p for p in paths if p])

    def undo_batch(self):
        batch = self.history.last_undoable()
        if batch is None:
            self.status("Nothing to undo")
            return None
        back = self._run(lambda progress: rename.undo(batch, progress))
        self.history.save()
        if batch.mode != "copy":                     # a copy's undo deletes the copies: the originals never moved
            by_path = {os.path.normcase(it.path): it for it in self.items}
            for now, original in back.renamed:
                it = by_path.get(os.path.normcase(now))
                if it is not None:
                    it.moved_to(original)
            self.files_moved(back.renamed)
        if batch.changed:
            for it in self.items:
                it.forget_metadata()
        self.refresh()
        self._report(back, "Deleted the copies of" if batch.mode == "copy" else "Put back")
        return back

    def _run(self, work):
        self.progress.setValue(0)
        self.progress.show()
        self.start_btn.setEnabled(False)

        def progress(done, total):
            self.progress.setMaximum(max(1, total))
            self.progress.setValue(done)
            if done % 25 == 0:
                QApplication.processEvents()
        try:
            return work(progress)
        finally:
            self.progress.hide()

    def _report(self, batch: rename.Batch, verb: str):
        n = len(batch.copied if batch.mode == "copy" and verb == "Copied" else batch.renamed)
        text = f"{verb} {n} item{'s' if n != 1 else ''}"
        if batch.changed:
            text += f"; new dates or attributes on {len(batch.changed)}"
        self.status(text)
        if batch.errors:
            lines = "\n".join(f"{os.path.basename(p)}: {why}" for p, why in batch.errors[:12])
            more = f"\n… and {len(batch.errors) - 12} more" if len(batch.errors) > 12 else ""
            self._ask("error", f"{text}. These couldn’t be done:\n\n{lines}{more}")

    def export_log(self):
        if not self.history.batches:
            self._ask("info", "No batches have run yet: there's nothing to export.")
            return
        path = self._ask("log_file")
        if path:
            rename.export_log(self.history.batches, path)
            self.status(f"Log saved: {os.path.basename(path)}")

    # ---------------------------------------------------------------- presets
    def save_preset(self):
        if not self.methods:
            self._ask("info", "Add renaming methods first: a preset is the method list.")
            return None
        name = self._ask("preset_name")
        if not name:
            return None
        path = rename.save_preset(name, self.methods)
        self.status(f"Preset “{name}” saved")
        return path

    def load_preset(self, path):
        path = path or self._ask("preset_file")
        if not path:
            return
        try:
            self.methods = rename.load_preset(path)
        except (OSError, ValueError) as e:
            self._ask("error", f"That preset couldn't be read ({e}).")
            return
        self.methods_changed(select=0 if self.methods else None)
        self.status(f"Preset loaded: {os.path.splitext(os.path.basename(str(path)))[0]}")

    def import_pyrenamer(self):
        """Copy the original PyRenamer's presets (~/.pyrenamer/presets) into PR7-H's, converted."""
        src = rename.pyrenamer_presets_dir()
        found = sorted(src.glob("*.json")) if src.is_dir() else []
        done = 0
        for p in found:
            try:
                methods = rename.load_preset(p)
                import json
                name = json.loads(p.read_text(encoding="utf-8")).get("name") or p.stem
            except (OSError, ValueError, AttributeError):
                continue
            rename.save_preset(str(name), methods)
            done += 1
        self._ask("info", f"Imported {done} PyRenamer preset{'s' if done != 1 else ''}." if done else
                  f"No PyRenamer presets were found in {src}.")
        return done

    # ---------------------------------------------------------------- the rest
    def media_settings(self):
        from .media_ui import MediaSettings
        dlg = MediaSettings(lambda title: self._ask("library_folder", title), self)
        if self._ask("dialog", dlg) is not False:
            from . import media
            media.clear_cache()
            for key, page in self.sections.items():
                if key != "renamer" and hasattr(page, "load"):
                    page.load(force=True)

    def closeEvent(self, e):
        """TAGS offers its unsaved edits and closes its file cache."""
        self.tags.shutdown()
        super().closeEvent(e)

    def set_finish(self, name: str):
        theme.set_finish(name)
        finish.set(theme.FINISH)                 # every family app follows (finish.py)
        settings.set("finish", name)
        apply_look(QApplication.instance())
        for gap in self.findChildren(QFrame, "gap"):
            gap.setStyleSheet(f"background: {theme.PANEL_EDGE};")
        if f"finish_{theme.FINISH}" in self.acts:
            self.acts[f"finish_{theme.FINISH}"].setChecked(True)
        self.header.update()
        self.table.viewport().update()
        self.tags.restyle()

    def check_updates(self):
        from . import update_ui
        update_ui.check(self, manual=True)

    def about(self):
        self._ask("info", f"Paragon PR7-H {__version__}\n\nA batch renamer and media manager that works the way "
                          "Advanced Renamer and tinyMediaManager work, in the Paragon family look.\n\n"
                          "Python, PySide6, mutagen and Pillow.")

    def _open_folder(self, folder):
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.open_paths(paths)
