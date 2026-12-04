"""Batch renaming (no Qt), the way Advanced Renamer does it: a list of renaming methods, applied top to bottom to
every file's name, previewed live, then run as one batch that can be undone.

The methods are the original PyRenamer's (Replace, Remove, Insert, Case, Number, TV Show, Date/Time, Metadata,
Swap) and the rest of Advanced Renamer's (List Replace, Trim, Renumber, List, and Set Dates / Set Attributes, which
change the file instead of its name), each a separate entry in the list: any number of each, in any order, each switched on or off and applied to
the name, the extension or both (Advanced Renamer's "Apply to").

Running a batch is safe for swaps and chains (A -> B while B -> C, or two files trading names): files whose new name
is held by another file of the batch move to a temporary name first, then to their new name. A file whose new name
belongs to a file outside the batch is never overwritten: it's a problem, shown before anything is renamed."""

from __future__ import annotations

import errno
import os
import re
import shutil
import stat
import sys
import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from .files import FileItem, data_dir, join_name, split_name, write_json

APPLY_TO = ("name", "ext", "both")
APPLY_LABELS = {"name": "Name", "ext": "Extension", "both": "Name and extension"}


@dataclass
class Context:
    """What a method knows about the file it's renaming, besides the text."""
    index: int                      # position in the batch (0 for the first file)
    total: int
    item: FileItem
    selected: bool = False

    @property
    def metadata(self) -> dict[str, Any]:
        return self.item.metadata


# --------------------------------------------------------------------------------------------------- the methods
@dataclass
class Method:
    KIND: ClassVar[str] = ""
    TITLE: ClassVar[str] = ""
    enabled: bool = True
    apply_to: str = "name"

    def transform(self, text: str, ctx: Context) -> str:
        raise NotImplementedError

    def summary(self) -> str:
        """One line for the method list (Advanced Renamer shows each method's settings in its list)."""
        return ""

    def to_dict(self) -> dict:
        return {"kind": self.KIND, **asdict(self)}


@dataclass
class Replace(Method):
    KIND: ClassVar[str] = "replace"
    TITLE: ClassVar[str] = "Replace"
    find: str = ""
    replace: str = ""
    occurrence: str = "all"         # all | first | last
    case_sensitive: bool = False
    regex: bool = False

    def transform(self, text, ctx):
        if not self.find:
            return text
        flags = 0 if self.case_sensitive else re.IGNORECASE
        try:
            pattern = re.compile(self.find if self.regex else re.escape(self.find), flags)
        except re.error:
            return text
        repl = self.replace if self.regex else self.replace.replace("\\", "\\\\")
        try:
            if self.occurrence == "first":
                return pattern.sub(repl, text, count=1)
            if self.occurrence == "last":
                matches = list(pattern.finditer(text))
                if not matches:
                    return text
                m = matches[-1]
                return text[:m.start()] + m.expand(repl) + text[m.end():]
            return pattern.sub(repl, text)
        except (re.error, IndexError):      # a bad group reference in the replacement
            return text

    def summary(self):
        if not self.find:
            return "Nothing to find yet"
        mode = " (regular expression)" if self.regex else ""
        return f"“{self.find}” with “{self.replace}”{mode}"


ILLEGAL = r'[\\/:*?"<>|]'


@dataclass
class Remove(Method):
    KIND: ClassVar[str] = "remove"
    TITLE: ClassVar[str] = "Remove"
    start: int = 0                  # characters from the start (or the end) where removing begins
    count: int = 0
    from_end: bool = False
    digits: bool = False
    spaces: bool = False
    illegal: bool = False           # \ / : * ? " < > |
    brackets: bool = False          # ( ) [ ] { }
    punctuation: bool = False       # ! @ # $ % ^ & ~ ` ; ' , .
    all_special: bool = False       # everything but letters, digits, spaces and dashes

    def transform(self, text, ctx):
        r = text
        if self.count > 0:
            n = len(r)
            if self.from_end:
                end = max(0, n - max(0, self.start))
                begin = max(0, end - self.count)
            else:
                begin = min(n, max(0, self.start))
                end = min(n, begin + self.count)
            r = r[:begin] + r[end:]
        if self.digits:
            r = re.sub(r"\d", "", r)
        if self.spaces:
            r = r.replace(" ", "")
        cleaned = False
        if self.illegal:
            r, cleaned = re.sub(ILLEGAL, "", r), True
        if self.brackets:
            r, cleaned = re.sub(r"[()\[\]{}]", "", r), True
        if self.punctuation:
            r, cleaned = re.sub(r"[!@#$%^&~`;',.]+", "", r), True
        if self.all_special:
            r, cleaned = re.sub(r"[^\w\s\-]", "", r), True
        if cleaned:                         # what was between two removed characters shouldn't leave double spaces
            r = re.sub(r"\s+", " ", r).strip()
        return r

    def summary(self):
        parts = []
        if self.count:
            parts.append(f"{self.count} from {'the end' if self.from_end else 'position'} {self.start}"
                         if not (self.from_end and self.start == 0) else f"the last {self.count}")
        for flag, word in ((self.digits, "digits"), (self.spaces, "spaces"), (self.illegal, "illegal characters"),
                           (self.brackets, "brackets"), (self.punctuation, "punctuation"),
                           (self.all_special, "special characters")):
            if flag:
                parts.append(word)
        return ", ".join(parts) if parts else "Nothing to remove yet"


@dataclass
class Insert(Method):
    KIND: ClassVar[str] = "insert"
    TITLE: ClassVar[str] = "Insert"
    text: str = ""
    position: int = 0
    from_end: bool = False

    def transform(self, text, ctx):
        if not self.text:
            return text
        pos = len(text) - self.position if self.from_end else self.position
        pos = max(0, min(pos, len(text)))
        return text[:pos] + self.text + text[pos:]

    def summary(self):
        if not self.text:
            return "Nothing to insert yet"
        where = "the end" if self.from_end and not self.position else (
            f"{self.position} from the end" if self.from_end else
            ("the start" if not self.position else f"position {self.position}"))
        return f"“{self.text}” at {where}"


def smart_title_case(text: str) -> str:
    """Title case that leaves contractions alone: "it's" -> "It's", never Python's "It'S"."""
    return re.sub(r"[^\W\d_]+(?:'[^\W\d_]+)*", lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(), text)


CASES = {"lower": "lower case", "upper": "UPPER CASE", "title": "Title Case", "sentence": "Sentence case",
         "swap": "sWAP cASE"}


@dataclass
class Case(Method):
    KIND: ClassVar[str] = "case"
    TITLE: ClassVar[str] = "New Case"
    case: str = "title"

    def transform(self, text, ctx):
        return {"lower": str.lower, "upper": str.upper, "title": smart_title_case,
                "sentence": lambda t: t[:1].upper() + t[1:].lower(), "swap": str.swapcase}.get(self.case,
                                                                                         lambda t: t)(text)

    def summary(self):
        return CASES.get(self.case, self.case)


def _place(text: str, piece: str, position: str, separator: str) -> str:
    if position == "prefix":
        return f"{piece}{separator}{text}"
    if position == "suffix":
        return f"{text}{separator}{piece}"
    if position == "replace":
        return piece
    return text


POSITIONS = {"prefix": "Before the name", "suffix": "After the name", "replace": "Instead of the name"}


@dataclass
class Number(Method):
    KIND: ClassVar[str] = "number"
    TITLE: ClassVar[str] = "Add Number"
    start: int = 1
    step: int = 1
    padding: int = 2
    position: str = "suffix"
    separator: str = "_"

    def transform(self, text, ctx):
        n = self.start + ctx.index * self.step
        digits = str(abs(n)).zfill(max(0, self.padding))
        return _place(text, ("-" if n < 0 else "") + digits, self.position, self.separator)

    def summary(self):
        return f"{str(self.start).zfill(max(0, self.padding))}, step {self.step}, {POSITIONS.get(self.position, '').lower()}"


TV_FORMATS = ("S00E00", "00x00", "0x00", "Season 0 Episode 0", "s0e0")


@dataclass
class TVShow(Method):
    KIND: ClassVar[str] = "tv"
    TITLE: ClassVar[str] = "TV Episode"
    season: int = 1
    episode_start: int = 1
    episode_step: int = 1
    max_episodes: int = 0           # episodes per season; 0 = one season for the whole batch
    format: str = "S00E00"
    separator: str = " - "
    position: str = "prefix"
    show_name: str = ""             # put before the episode number when set

    def numbers(self, index: int) -> tuple[int, int]:
        episode = self.episode_start + index * self.episode_step
        season = self.season
        if self.max_episodes > 0:   # the next season starts after max_episodes
            passed = self.episode_start - 1 + index * self.episode_step
            season = self.season + passed // self.max_episodes
            episode = passed % self.max_episodes + 1
        return season, episode

    def tag(self, index: int) -> str:
        """The episode's number in the chosen format: S01E05, 01x05, 1x05, Season 1 Episode 5, s1e5."""
        s, e = self.numbers(index)
        return {"S00E00": f"S{s:02d}E{e:02d}", "00x00": f"{s:02d}x{e:02d}", "0x00": f"{s}x{e:02d}",
                "Season 0 Episode 0": f"Season {s} Episode {e}", "s0e0": f"s{s}e{e}"}.get(self.format,
                                                                                       f"S{s:02d}E{e:02d}")

    def transform(self, text, ctx):
        tag = self.tag(ctx.index)
        if self.show_name:
            tag = f"{self.show_name}{self.separator}{tag}"
        return _place(text, tag, self.position, self.separator)

    def summary(self):
        show = f"{self.show_name} " if self.show_name else ""
        return f"{show}{self.tag(0)} onwards, {POSITIONS.get(self.position, '').lower()}"


DATE_SOURCES = {"modified": "File modified date", "created": "File created date", "taken": "Date taken (photos)",
                "now": "Today"}


@dataclass
class DateTime(Method):
    KIND: ClassVar[str] = "datetime"
    TITLE: ClassVar[str] = "Date and Time"
    format: str = "%Y-%m-%d"
    source: str = "modified"
    position: str = "prefix"
    separator: str = "_"

    def when(self, ctx: Context) -> datetime:
        return date_of(self.source, ctx.metadata)

    def transform(self, text, ctx):
        dt = self.when(ctx)
        try:
            stamp = dt.strftime(self.format or "%Y-%m-%d")
        except ValueError:
            stamp = dt.strftime("%Y-%m-%d")
        stamp = re.sub(ILLEGAL, "-", stamp)    # "%H:%M" would make a name Windows refuses
        return _place(text, stamp, self.position, self.separator)

    def summary(self):
        return f"{DATE_SOURCES.get(self.source, self.source)} as {self.format}, {POSITIONS.get(self.position, '').lower()}"


# ------------------------------------------------------------------------------------------- the pattern engine
# {tag} or {tag:arg}: arg is a number to zero-pad to ({track:2}) or, for a date, its format ({taken:%Y-%m}). New Name
# and the Copy / Move folder pattern both use it, so a tag means the same thing everywhere.
TAG_RE = re.compile(r"\{(\w+)(?::([^{}]*))?\}")
DATE_TAGS = ("taken", "modified", "created", "today")
VALUE_ILLEGAL = r'[\\/:*?"<>|\x00-\x1f]'


def taken_date(meta: dict[str, Any]) -> datetime | None:
    """A photo's EXIF DateTimeOriginal (else its DateTime), or None."""
    raw = meta.get("datetimeoriginal") or meta.get("datetime")
    if isinstance(raw, str):
        try:
            return datetime.strptime(raw.strip()[:19], "%Y:%m:%d %H:%M:%S")
        except ValueError:
            return None
    return None


def date_of(source: str, meta: dict[str, Any]) -> datetime:
    """The date a method or tag asks for: taken (no EXIF date: the file's, as Advanced Renamer), modified, created,
    else today."""
    if source == "taken":
        return taken_date(meta) or meta.get("modified_date") or datetime.now()
    if source in ("modified", "created"):
        return meta.get(f"{source}_date") or datetime.now()
    return datetime.now()


def tag_value(key: str, arg: str | None, text: str, ctx: Context) -> str:
    """One tag's text ("" when the file hasn't got it)."""
    key = key.lower()
    item = ctx.item
    if key in ("original", "name"):
        v = text
    elif key == "ext":
        v = item.ext
    elif key in ("n", "index"):
        v = str(ctx.index + 1)
    elif key == "folder":
        v = os.path.basename(item.folder)
    elif key == "folder2":
        v = os.path.basename(os.path.dirname(item.folder))
    elif key in DATE_TAGS:
        dt = date_of(key, ctx.metadata)
        fmt = arg if arg and not arg.isdigit() else "%Y-%m-%d"
        try:
            return dt.strftime(fmt)
        except ValueError:
            return dt.strftime("%Y-%m-%d")
    else:
        raw = ctx.metadata.get(key)
        v = "" if raw is None else (raw.strftime("%Y-%m-%d") if isinstance(raw, datetime) else str(raw))
    v = v.strip()
    return v.zfill(int(arg)) if arg and arg.isdigit() and v.isdigit() else v


def expand(pattern: str, text: str, ctx: Context) -> tuple[str, bool]:
    """The pattern with every tag filled in, and whether any tag was missing. A value never brings characters Windows
    refuses into a name ("AC/DC" -> "AC_DC"), so a folder pattern's own \\ stays the only separator."""
    missing = False

    def value(m):
        nonlocal missing
        v = tag_value(m.group(1), m.group(2), text, ctx)
        if not v:
            missing = True
        return re.sub(VALUE_ILLEGAL, "_", v)

    return TAG_RE.sub(value, pattern), missing


@dataclass
class Metadata(Method):
    """Advanced Renamer's New Name: the whole name from a pattern of the file's details: {artist} - {title},
    {track:2} {title}, {taken:%Y-%m-%d} {n:3} ... A file missing any of them gets the fallback ({original} keeps its
    name). Saved as "metadata" (its name in the original PyRenamer), so older presets load."""
    KIND: ClassVar[str] = "metadata"
    TITLE: ClassVar[str] = "New Name"
    template: str = "{artist} - {title}"
    fallback: str = "{original}"

    def transform(self, text, ctx):
        result, missing = expand(self.template, text, ctx)
        if missing:
            result = expand(self.fallback, text, ctx)[0]
        return re.sub(r'[<>:"/\\|?*]', "_", result)

    def summary(self):
        return self.template or "No pattern yet"


@dataclass
class Trim(Method):
    """Advanced Renamer's Trim: characters off both ends, runs of spaces made one, and a longest length."""
    KIND: ClassVar[str] = "trim"
    TITLE: ClassVar[str] = "Trim"
    chars: str = " ._-"             # taken off the ends
    where: str = "both"             # both | start | end
    collapse: bool = True           # "a   b" -> "a b"
    max_length: int = 0             # 0: any length

    def transform(self, text, ctx):
        r = re.sub(r"\s{2,}", " ", text) if self.collapse else text
        if self.max_length > 0:
            r = r[:self.max_length]
        if self.chars:
            r = {"start": r.lstrip, "end": r.rstrip}.get(self.where, r.strip)(self.chars)
        return r

    def summary(self):
        parts = []
        if self.chars:
            parts.append(f"“{self.chars}” off {TRIM_WHERE.get(self.where, 'both ends').lower()}")
        if self.collapse:
            parts.append("one space at a time")
        if self.max_length > 0:
            parts.append(f"at most {self.max_length} characters")
        return ", ".join(parts) or "Nothing to trim yet"


TRIM_WHERE = {"both": "Both ends", "start": "The start", "end": "The end"}


@dataclass
class Renumber(Method):
    """Advanced Renamer's Renumber: change a number already in the name: pad it ("Episode 7" -> "Episode 007") or
    shift it ("Track 3" -> "Track 13"). Which number: 1 = the first, 2 = the second ..., counted from the end with
    `from_end`; 0 = every number."""
    KIND: ClassVar[str] = "renumber"
    TITLE: ClassVar[str] = "Renumber"
    which: int = 1
    from_end: bool = False
    change: int = 0                 # added to the number (negative subtracts)
    padding: int = 0                # digits at least (0: as many as it had)

    def transform(self, text, ctx):
        found = list(re.finditer(r"\d+", text))
        if not found:
            return text
        if self.which <= 0:
            chosen = set(range(len(found)))
        else:
            i = len(found) - self.which if self.from_end else self.which - 1
            if not 0 <= i < len(found):
                return text
            chosen = {i}
        out, last = [], 0
        for i, m in enumerate(found):
            out.append(text[last:m.start()])
            if i in chosen:
                n = max(0, int(m.group(0)) + self.change)
                width = self.padding if self.padding > 0 else len(m.group(0))
                out.append(str(n).zfill(width))
            else:
                out.append(m.group(0))
            last = m.end()
        out.append(text[last:])
        return "".join(out)

    def summary(self):
        which = "every number" if self.which <= 0 else (
            f"number {self.which}" + (" from the end" if self.from_end else ""))
        parts = [which]
        if self.change:
            parts.append(f"{'+' if self.change > 0 else ''}{self.change}")
        if self.padding:
            parts.append(f"{self.padding} digits")
        return ", ".join(parts)


@dataclass
class ListNames(Method):
    """Advanced Renamer's List: the new names, one a line, for the files in list order (the first line for the first
    file shown). A file past the end of the list, or with an empty line, keeps its name."""
    KIND: ClassVar[str] = "list"
    TITLE: ClassVar[str] = "List"
    names: str = ""

    def lines(self) -> list[str]:
        return self.names.splitlines()

    def transform(self, text, ctx):
        lines = self.lines()
        if ctx.index < len(lines) and lines[ctx.index].strip():
            return lines[ctx.index].strip()
        return text

    def summary(self):
        n = sum(1 for line in self.lines() if line.strip())
        return f"{n} name{'s' if n != 1 else ''}" if n else "No names yet"


@dataclass
class ListReplace(Method):
    """Advanced Renamer's List Replace: many replacements at once, one a line as "find | replace with" (| can't be in
    a file name, so it never clashes), done top to bottom."""
    KIND: ClassVar[str] = "list_replace"
    TITLE: ClassVar[str] = "List Replace"
    pairs: str = ""
    case_sensitive: bool = False

    def table(self) -> list[tuple[str, str]]:
        out = []
        for line in self.pairs.splitlines():
            if "|" not in line:
                continue
            find, repl = line.split("|", 1)
            if find.strip():
                out.append((find.strip(), repl.strip()))
        return out

    def transform(self, text, ctx):
        flags = 0 if self.case_sensitive else re.IGNORECASE
        for find, repl in self.table():
            text = re.sub(re.escape(find), repl.replace("\\", "\\\\"), text, flags=flags)
        return text

    def summary(self):
        t = self.table()
        if not t:
            return "No replacements yet"
        first = f"“{t[0][0]}” with “{t[0][1]}”"
        return first + (f" and {len(t) - 1} more" if len(t) > 1 else "")


# ----------------------------------------------------------------------- methods that change the file, not its name
@dataclass
class FileMethod(Method):
    """Set Dates and Set Attributes (Advanced Renamer's Timestamp and Attributes): they leave the name alone and say
    what the batch does to the file. Undo puts the old dates and attributes back."""

    def transform(self, text, ctx):
        return text


TIME_SOURCES = {"taken": "Date taken (photos)", "name": "A date in the file's name", "modified": "File modified date",
                "created": "File created date", "custom": "This date"}


def date_in_name(name: str) -> datetime | None:
    """A date (and time) written in a name: IMG_20240131_142501, 2024-01-31 14.25, VID-20240131 ... or None."""
    m = re.search(r"(?<!\d)((?:19|20)\d\d)[-_.]?(\d\d)[-_.]?(\d\d)(?:[ _T.-]?(\d\d)[-_.:h]?(\d\d)(?:[-_.:m]?(\d\d))?)?"
                  r"(?!\d)", name)
    if not m:
        return None
    y, mo, d, h, mi, sec = (int(g) if g else 0 for g in m.groups())
    try:
        return datetime(y, mo, d, h, mi, sec)
    except ValueError:
        return None


def parse_custom(text: str) -> datetime | None:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
    return None


@dataclass
class Timestamp(FileMethod):
    KIND: ClassVar[str] = "timestamp"
    TITLE: ClassVar[str] = "Set Dates"
    source: str = "taken"
    custom: str = ""                # "2024-01-31 14:25" when source is "custom"
    shift_minutes: int = 0          # a camera's clock was wrong: -60 takes an hour off
    set_modified: bool = True
    set_created: bool = False       # Windows only

    def when(self, ctx: Context) -> datetime | None:
        meta = ctx.metadata
        if self.source == "taken":
            dt = taken_date(meta)
        elif self.source == "name":
            dt = date_in_name(ctx.item.name)
        elif self.source == "custom":
            dt = parse_custom(self.custom)
        else:
            dt = meta.get(f"{self.source}_date")
        if dt is None:
            return None
        from datetime import timedelta
        return dt + timedelta(minutes=self.shift_minutes)

    def summary(self):
        which = " and ".join(w for w, on in (("modified", self.set_modified), ("created", self.set_created)) if on)
        if not which:
            return "No date chosen to set"
        src = self.custom or "a date (YYYY-MM-DD HH:MM)" if self.source == "custom" else \
            TIME_SOURCES.get(self.source, self.source).lower()
        shift = f", {'+' if self.shift_minutes > 0 else ''}{self.shift_minutes} min" if self.shift_minutes else ""
        return f"{which.capitalize()} from {src}{shift}"


ATTR_CHOICES = {"keep": "Leave as it is", "set": "Set", "clear": "Clear"}


@dataclass
class Attributes(FileMethod):
    KIND: ClassVar[str] = "attributes"
    TITLE: ClassVar[str] = "Set Attributes"
    read_only: str = "keep"
    hidden: str = "keep"            # Windows only

    def wanted(self) -> dict[str, bool]:
        return {k: v == "set" for k, v in (("readonly", self.read_only), ("hidden", self.hidden)) if v != "keep"}

    def summary(self):
        parts = [f"{'+' if on else '−'}{'read-only' if k == 'readonly' else 'hidden'}" for k, on in self.wanted().items()]
        return "  ".join(parts) or "Nothing to change yet"


@dataclass
class Swap(Method):
    """Trade the parts around a separator: "Artist - Title" -> "Title - Artist"."""
    KIND: ClassVar[str] = "swap"
    TITLE: ClassVar[str] = "Swap"
    delimiter: str = " - "
    only_selected: bool = False     # the original PyRenamer swapped only the selected files

    def transform(self, text, ctx):
        if not self.delimiter or self.delimiter not in text or (self.only_selected and not ctx.selected):
            return text
        return self.delimiter.join(reversed(text.split(self.delimiter)))

    def summary(self):
        return f"around “{self.delimiter}”" + (", selected files only" if self.only_selected else "")


# the Add Method menu's order: name methods as Advanced Renamer lists them, then the two that change the file
METHODS: dict[str, type[Method]] = {m.KIND: m for m in (Replace, ListReplace, Remove, Trim, Insert, Case, Number,
                                                       Renumber, TVShow, DateTime, Metadata, ListNames, Swap,
                                                       Timestamp, Attributes)}
FILE_METHODS = (Timestamp, Attributes)


def method_from(d: dict) -> Method | None:
    """A method from its saved form; unknown kinds and fields are skipped (a newer PR7-H's preset still loads)."""
    cls = METHODS.get(str(d.get("kind", "")))
    if cls is None:
        return None
    names = {f.name: f for f in fields(cls)}
    kw = {}
    for k, v in d.items():
        if k in names:
            want = type(getattr(cls(), k))
            try:
                kw[k] = want(v) if want is not bool else (v is True or str(v).lower() in ("true", "1", "yes"))
            except (TypeError, ValueError):
                continue
    m = cls(**kw)
    if m.apply_to not in APPLY_TO:
        m.apply_to = "name"
    return m


# --------------------------------------------------------------------------------------------------- the batch
def new_name(item: FileItem, methods: list[Method], index: int, total: int, selected: bool = False) -> str:
    stem, ext = split_name(item.name, item.is_dir)
    ctx = Context(index, total, item, selected)
    for m in methods:
        if not m.enabled:
            continue
        if m.apply_to == "name":
            stem = m.transform(stem, ctx)
        elif m.apply_to == "ext":
            if not item.is_dir:
                ext = m.transform(ext, ctx)
        else:
            whole = m.transform(join_name(stem, ext), ctx)
            stem, ext = split_name(whole, item.is_dir)
            if not item.is_dir and not ext and whole.endswith("."):
                stem = whole
    return join_name(stem, ext)


def preview(items: list[FileItem], methods: list[Method], selected: set[int] | None = None) -> list[str]:
    selected = selected or set()
    n = len(items)
    return [new_name(it, methods, i, n, i in selected) for i, it in enumerate(items)]


RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def name_problem(name: str) -> str | None:
    """Why Windows won't take this name, or None."""
    if not name or not name.strip():
        return "The new name is empty"
    if re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
        return "The new name has characters Windows doesn't allow (\\ / : * ? \" < > |)"
    if name[-1] in ". ":
        return "Windows names can't end with a dot or a space"
    if name.split(".")[0].upper().strip() in RESERVED:
        return f"“{name.split('.')[0]}” is a name Windows keeps for itself"
    if len(name) > 255:
        return "The new name is longer than 255 characters"
    return None


def _key(path: str) -> str:
    """Windows' file names ignore case: two names that differ only in case are the same file."""
    return os.path.normcase(os.path.abspath(path)).casefold()


def _join(folder: str, *names: str) -> str:
    """folder\\name. Not os.path.join: on Windows that reads a name like "a:b.txt" as drive "a:" and drops the folder,
    so the colon would never be checked (and NTFS would make an alternate data stream of it)."""
    if not folder:
        return os.sep.join(names)
    if not names:
        return folder
    base = folder.rstrip("\\/")
    return (base + os.sep if base else folder) + os.sep.join(names)      # "C:\\" and "\\" keep their one separator


def problems(items: list[FileItem], names: list[str]) -> list[str | None]:
    """For each file, why it can't be renamed to its new name in its own folder (None when it can or doesn't
    change). The media sections use this; the renamer checks its whole plan with `check`."""
    return check([Step(it, _join(it.folder, nm)) for it, nm in zip(items, names)], "rename")


def _inside(path: str, folder: str) -> bool:
    return _key(path).startswith(_key(folder).rstrip("\\/") + os.sep.casefold())


def check(steps: list["Step"], mode: str = "rename") -> list[str | None]:
    """For each step, why it can't be done (None when it can, or when nothing changes). Checked before a batch runs:
    nothing happens while any changing file has a problem."""
    items = [s.item for s in steps]
    out: list[str | None] = [None] * len(steps)
    targets: dict[str, list[int]] = {}
    sources = {_key(it.path): i for i, it in enumerate(items)}
    for i, st in enumerate(steps):
        if not st.moves:
            continue
        p = name_problem(os.path.basename(st.target))
        if p:
            out[i] = p
            continue
        drive, rest = os.path.splitdrive(os.path.dirname(st.target))
        bad = next((part for part in re.split(r"[\\/]", rest) if part and name_problem(part)), None)
        if bad is not None:
            out[i] = f"The folder “{bad}”: " + name_problem(bad).replace("The new name", "its name").lower()
            continue
        if st.item.is_dir and _inside(st.target, st.item.path):
            out[i] = "A folder can't go inside itself"
            continue
        targets.setdefault(_key(st.target), []).append(i)
    for key, idx in targets.items():
        if len(idx) > 1:
            for i in idx:
                out[i] = f"{len(idx)} files would get this name"
            continue
        i = idx[0]
        holder = sources.get(key)
        if mode == "copy":
            if os.path.lexists(steps[i].target) and key != _key(items[i].path):
                out[i] = "A file with this name is already there"
        elif holder is None and os.path.lexists(steps[i].target) and key != _key(items[i].path):
            out[i] = "A file with this name is already there"
        elif holder is not None and holder != i and not steps[holder].moves:
            out[i] = f"“{items[holder].name}” is in the batch but keeps its name"
    return out


# --------------------------------------------------------------------------------------------- the plan of a batch
MODES = {"rename": "Rename", "copy": "Copy", "move": "Move"}


@dataclass
class Step:
    """What a batch does to one file: where it ends up, and the dates and attributes it gets (only the ones that
    change)."""
    item: FileItem
    target: str
    times: dict[str, datetime] = field(default_factory=dict)      # "modified" / "created" -> the new date
    attrs: dict[str, bool] = field(default_factory=dict)          # "readonly" / "hidden" -> on or off

    @property
    def name(self) -> str:
        return os.path.basename(self.target)

    @property
    def moves(self) -> bool:
        return _key(self.target) != _key(self.item.path) or os.path.basename(self.target) != self.item.name

    @property
    def changes_file(self) -> bool:
        return bool(self.times or self.attrs)


def target_folder(pattern: str, ctx: Context) -> str:
    """Where Copy / Move puts a file: the pattern with its tags filled in (D:\\Photos\\{taken:%Y}\\{taken:%m}); a
    relative pattern is inside the file's own folder; empty means the file's own folder. A tag the file hasn't got
    leaves no empty folder level ({album} missing: straight into the artist's folder)."""
    pattern = pattern.strip()
    if not pattern:
        return ctx.item.folder
    filled = expand(pattern, ctx.item.stem, ctx)[0]
    drive, rest = os.path.splitdrive(filled)
    parts = [p.strip() for p in re.split(r"[\\/]", rest) if p.strip()]
    root = drive + (os.sep if re.match(r"[\\/]", rest) else "")
    if root:
        folder = root + os.sep.join(parts)
    else:
        folder = _join(ctx.item.folder, *parts)              # no drive: inside the file's own folder
    return os.path.normpath(folder)


def plan(items: list[FileItem], methods: list[Method], mode: str = "rename", folder: str = "",
         selected: set[int] | None = None) -> list[Step]:
    """Every file's step: its new name (the name methods), its folder (Copy / Move), and its new dates and attributes
    (Set Dates / Set Attributes; a later one wins)."""
    selected = selected or set()
    n = len(items)
    out = []
    for i, it in enumerate(items):
        ctx = Context(i, n, it, i in selected)
        name = new_name(it, methods, i, n, i in selected)
        where = target_folder(folder, ctx) if mode in ("copy", "move") else it.folder
        st = Step(it, _join(where, name))
        for m in methods:
            if not m.enabled:
                continue
            if isinstance(m, Timestamp):
                dt = m.when(ctx)
                if dt is not None:
                    for which, on in (("modified", m.set_modified), ("created", m.set_created)):
                        if on:
                            st.times[which] = dt
            elif isinstance(m, Attributes):
                st.attrs.update(m.wanted())
        if mode == "copy" and not st.moves:
            st.times, st.attrs = {}, {}            # no copy is made: Copy never changes the original
        _drop_unchanged(st)
        out.append(st)
    return out


def _drop_unchanged(st: Step) -> None:
    """Dates already right (to the second) and attributes already so aren't changes."""
    meta = st.item.metadata
    for which in list(st.times):
        have = meta.get(f"{which}_date")
        if isinstance(have, datetime) and abs((have - st.times[which]).total_seconds()) < 1:
            del st.times[which]
    if st.attrs:
        have = get_attrs(st.item.path)
        for k in list(st.attrs):
            if have.get(k) == st.attrs[k]:
                del st.attrs[k]


# ------------------------------------------------------------------------------- dates and attributes, per system
def get_times(path: str) -> dict[str, float]:
    st = os.stat(path)
    return {"modified": st.st_mtime, "created": getattr(st, "st_birthtime", st.st_ctime)}


def set_times(path: str, modified: float | None = None, created: float | None = None) -> None:
    """Modified with os.utime (any system); created only on Windows (SetFileTime), elsewhere it can't be set."""
    if modified is not None:
        os.utime(path, (os.stat(path).st_atime, modified))
    if created is not None:
        if sys.platform != "win32":
            raise OSError(errno.ENOTSUP, "Only Windows lets a file's created date be set")
        _win_set_created(path, created)


def _win_set_created(path: str, ts: float) -> None:
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE)
    k32.SetFileTime.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
                                ctypes.POINTER(wintypes.FILETIME))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    # FILE_WRITE_ATTRIBUTES, every kind of sharing, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS (folders too)
    h = k32.CreateFileW(path, 0x100, 7, None, 3, 0x02000000, None)
    if h is None or h == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        ticks = int((ts + 11644473600) * 10_000_000)        # 100 ns since 1601
        ft = wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        if not k32.SetFileTime(h, ctypes.byref(ft), None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k32.CloseHandle(h)


def get_attrs(path: str) -> dict[str, bool]:
    try:
        st = os.stat(path)
    except OSError:
        return {}
    hidden = bool(getattr(st, "st_file_attributes", 0) & 2) if sys.platform == "win32" else \
        os.path.basename(path).startswith(".")
    return {"readonly": not (st.st_mode & stat.S_IWRITE), "hidden": hidden}


def set_attrs(path: str, readonly: bool | None = None, hidden: bool | None = None) -> None:
    """Read-only with os.chmod (Windows' read-only attribute); hidden only on Windows (SetFileAttributes)."""
    if readonly is not None:
        mode = os.stat(path).st_mode
        os.chmod(path, (mode & ~stat.S_IWRITE & ~stat.S_IWGRP & ~stat.S_IWOTH) if readonly else (mode | stat.S_IWRITE))
    if hidden is not None:
        if sys.platform != "win32":
            raise OSError(errno.ENOTSUP, "Only Windows has a hidden attribute")
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        now = k32.GetFileAttributesW(path)
        if now == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        if not k32.SetFileAttributesW(path, (now | 2) if hidden else (now & ~2)):
            raise ctypes.WinError(ctypes.get_last_error())


@dataclass
class Batch:
    """A batch that ran: what was renamed or moved (old path, new path), in order; what was copied (original, copy);
    the folders a move or copy made; each changed file's dates and attributes as they were before; what failed."""
    when: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    renamed: list[tuple[str, str]] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    undone: bool = False
    mode: str = "rename"
    copied: list[tuple[str, str]] = field(default_factory=list)
    made_dirs: list[str] = field(default_factory=list)
    changed: list[dict] = field(default_factory=list)          # {"path", "times": {...}, "attrs": {...}} before

    @property
    def did_something(self) -> bool:
        return bool(self.renamed or self.copied or self.changed)

    def to_dict(self):
        return {"when": self.when, "renamed": [list(p) for p in self.renamed],
                "errors": [list(e) for e in self.errors], "undone": self.undone, "mode": self.mode,
                "copied": [list(p) for p in self.copied], "made_dirs": list(self.made_dirs),
                "changed": list(self.changed)}

    @classmethod
    def from_dict(cls, d):
        return cls(str(d.get("when", "")), [tuple(p) for p in d.get("renamed", []) if len(p) == 2],
                   [tuple(e) for e in d.get("errors", []) if len(e) == 2], bool(d.get("undone", False)),
                   str(d.get("mode", "rename")) if d.get("mode") in MODES else "rename",
                   [tuple(p) for p in d.get("copied", []) if len(p) == 2],
                   [str(x) for x in d.get("made_dirs", [])],
                   [c for c in d.get("changed", []) if isinstance(c, dict) and c.get("path")])


def _temp_beside(path: str) -> str:
    folder = os.path.dirname(path)
    while True:
        t = os.path.join(folder, f".pr7h-{uuid.uuid4().hex[:12]}")
        if not os.path.lexists(t):
            return t


def _make_dirs(folder: str, made: list[str]) -> None:
    """Make a folder and the ones above it that are missing, noting each (deepest last) so Undo can take them away."""
    missing = []
    f = os.path.abspath(folder)
    while f and not os.path.isdir(f):
        missing.append(f)
        parent = os.path.dirname(f)
        if parent == f:
            break
        f = parent
    for d in reversed(missing):
        os.mkdir(d)
        made.append(d)


def _move(src: str, dst: str) -> None:
    """os.rename, or across drives a copy and delete (shutil.move); never over a file that's there."""
    if os.path.lexists(dst):
        raise FileExistsError(17, "A file with this name is already there")
    try:
        os.rename(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        shutil.move(src, dst)


def run(pairs: list[tuple[str, str]], progress=None, rename=None, mode: str = "rename") -> Batch:
    """Rename (old path, new path) pairs; with mode "move" the new path may be in another folder (made when missing)
    or on another drive. Files whose new name is held by another file of the batch, and files whose name changes only
    in case, go to a temporary name first (step 1), then everything goes to its new name (step 2), so swaps and
    chains work. A step that fails puts that file back where it was and is listed in `errors`; the others carry on.
    `progress(done, total)` after each file."""
    rename = rename or (_move if mode == "move" else os.rename)
    batch = Batch(mode=mode)
    pairs = [(os.path.abspath(a), os.path.abspath(b)) for a, b in pairs if os.path.abspath(a) != os.path.abspath(b)]
    if not pairs:
        return batch
    sources = {_key(a) for a, _ in pairs}
    staged: list[tuple[str, str, str]] = []       # (original, where it is now, new path)
    for old, new in pairs:
        if _key(new) in sources:                 # another file of the batch (or this one, by case) holds the name
            tmp = _temp_beside(old)
            try:
                rename(old, tmp)
                staged.append((old, tmp, new))
            except OSError as e:
                batch.errors.append((old, _why(e)))
        else:
            staged.append((old, old, new))
    total = len(staged)
    for i, (old, now, new) in enumerate(staged):
        try:
            if os.path.lexists(new):
                raise FileExistsError(17, "A file with this name is already there")
            if mode == "move":
                _make_dirs(os.path.dirname(new), batch.made_dirs)
            rename(now, new)
            batch.renamed.append((old, new))
        except OSError as e:
            batch.errors.append((old, _why(e)))
            if now != old:                       # step 1 moved it: put it back
                try:
                    rename(now, old)
                except OSError:
                    batch.errors.append((old, f"Left as {os.path.basename(now)} (it couldn't be put back)"))
        if progress:
            progress(i + 1, total)
    return batch


def _why(e: OSError) -> str:
    if isinstance(e, FileExistsError):
        return "A file with this name is already there"
    if isinstance(e, FileNotFoundError):
        return "The file isn't there any more"
    if isinstance(e, PermissionError):
        return "Windows refused (the file is open in another program, or read-only)"
    return e.strerror or str(e)


def copy_files(pairs: list[tuple[str, str]], progress=None) -> Batch:
    """Copy (original, copy) pairs, folders made as needed, dates kept (shutil.copy2); never over a file."""
    batch = Batch(mode="copy")
    for i, (src, dst) in enumerate(pairs):
        try:
            if os.path.lexists(dst):
                raise FileExistsError(17, "A file with this name is already there")
            _make_dirs(os.path.dirname(dst), batch.made_dirs)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            batch.copied.append((src, dst))
        except OSError as e:
            batch.errors.append((src, _why(e)))
        if progress:
            progress(i + 1, len(pairs))
    return batch


def execute(steps: list[Step], mode: str = "rename", progress=None) -> Batch:
    """Do a checked plan: rename, copy or move the files that change place, then give the files (the copies, with
    Copy) their new dates and attributes, noting the old ones for Undo."""
    pairs = [(st.item.path, st.target) for st in steps if st.moves]
    batch = copy_files(pairs, progress) if mode == "copy" else run(pairs, progress, mode=mode)
    done = {_key(a): b for a, b in (batch.copied if mode == "copy" else batch.renamed)}
    failed = {_key(a) for a, _ in batch.errors}
    for st in steps:
        if not st.changes_file or _key(st.item.path) in failed:
            continue
        if mode == "copy" and _key(st.item.path) not in done:
            continue                                              # never the original: its copy failed or wasn't made
        path = done.get(_key(st.item.path), st.item.path)
        try:
            have_t, have_a = get_times(path), get_attrs(path)
            before = {"path": path, "times": {}, "attrs": {}, "was_readonly": bool(have_a.get("readonly"))}
            if "readonly" in st.attrs or "hidden" in st.attrs:
                before["attrs"] = {k: have_a.get(k, False) for k in st.attrs}
            before["times"] = {k: have_t[k] for k in st.times}
            if have_a.get("readonly") and st.times:              # dates first, while the file can take them
                set_attrs(path, readonly=False)
            set_times(path, **{k: v.timestamp() for k, v in st.times.items()})
            if have_a.get("readonly") and st.times and "readonly" not in st.attrs:
                set_attrs(path, readonly=True)
            set_attrs(path, **st.attrs)
            if mode != "copy":                                    # a copy's Undo deletes it: nothing to put back
                batch.changed.append(before)
        except OSError as e:
            batch.errors.append((st.item.path, _why(e)))
    return batch


def _remove_made_dirs(made: list[str]) -> None:
    for d in reversed(made):                                     # deepest first; only folders left empty
        try:
            os.rmdir(d)
        except OSError:
            pass


def undo(batch: Batch, progress=None, rename=None) -> Batch:
    """Put a batch back: the old dates and attributes, then every rename or move reversed (as one batch of its own,
    so chains undo too) and the folders it made taken away if empty; a copy batch deletes its copies (only ones
    unchanged since: a copy edited later is kept and listed)."""
    back = Batch(mode=batch.mode)
    for c in reversed(batch.changed):
        try:
            path = c["path"]
            attrs = c.get("attrs") or {}
            if get_attrs(path).get("readonly"):
                set_attrs(path, readonly=False)
            set_times(path, **{k: float(v) for k, v in (c.get("times") or {}).items()})
            set_attrs(path, **{k: bool(v) for k, v in attrs.items()})
            if "readonly" not in attrs and c.get("was_readonly"):
                set_attrs(path, readonly=True)
        except OSError as e:
            back.errors.append((c.get("path", ""), _why(e)))
    if batch.mode == "copy":
        for i, (src, dst) in enumerate(reversed(batch.copied)):
            try:
                if os.path.isdir(dst):
                    shutil.rmtree(dst, onerror=_writable_and_retry)
                elif os.path.lexists(dst):
                    if os.path.isfile(src) and os.path.getsize(src) != os.path.getsize(dst):
                        raise OSError(errno.EEXIST, "The copy changed after it was made: it was kept")
                    if get_attrs(dst).get("readonly"):
                        set_attrs(dst, readonly=False)
                    os.remove(dst)
                back.renamed.append((dst, src))
            except OSError as e:
                back.errors.append((dst, e.strerror if e.errno == errno.EEXIST else _why(e)))
            if progress:
                progress(i + 1, len(batch.copied))
    else:
        moved = run([(new, old) for old, new in reversed(batch.renamed)], progress, rename,
                    mode="move" if batch.mode == "move" else "rename")
        back.renamed, back.errors = moved.renamed, back.errors + moved.errors
    _remove_made_dirs(batch.made_dirs)
    batch.undone = True
    return back


def _writable_and_retry(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


# --------------------------------------------------------------------------------------------------- history
class History:
    """The batches that ran, newest last (Advanced Renamer's Undo Batch list), in <data>\\history.json: an undo still
    works after PR7-H is closed and opened again."""
    KEEP = 50

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "history.json"
        try:
            import json
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.batches = [Batch.from_dict(b) for b in raw.get("batches", [])] if isinstance(raw, dict) else []
        except (OSError, ValueError):
            self.batches = []

    def add(self, batch: Batch) -> None:
        if batch.did_something:
            self.batches.append(batch)
            del self.batches[:-self.KEEP]
            self.save()

    def last_undoable(self) -> Batch | None:
        return next((b for b in reversed(self.batches) if not b.undone and b.did_something), None)

    def save(self) -> None:
        try:
            write_json(self.path, {"batches": [b.to_dict() for b in self.batches]})
        except OSError:
            pass


def export_log(batches: list[Batch], path: str) -> None:
    """The renames as a .txt, .csv or .json file (chosen by the extension), as the original PyRenamer's Export Log."""
    import csv
    import json
    ext = os.path.splitext(path)[1].lower()
    rows = [(b.when, "undone" if b.undone else ("moved" if b.mode == "move" else "renamed"), o, n)
            for b in batches for o, n in b.renamed]
    rows += [(b.when, "undone" if b.undone else "copied", o, n) for b in batches for o, n in b.copied]
    rows += [(b.when, "undone" if b.undone else "changed", c["path"], "dates / attributes")
             for b in batches for c in b.changed]
    errs = [(b.when, "error", o, msg) for b in batches for o, msg in b.errors]
    if ext == ".json":
        with open(path, "w", encoding="utf-8") as fh:
            json.dump([b.to_dict() for b in batches], fh, indent=2)
    elif ext == ".csv":
        with open(path, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["When", "What", "From", "To / why"])
            w.writerows(rows + errs)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("PARAGON PR7-H RENAME LOG\n\n")
            for when, what, a, b in rows + errs:
                fh.write(f"{when}  {what.upper():8}  {a}\n{'':30}-> {b}\n")


# --------------------------------------------------------------------------------------------------- presets
def presets_dir() -> Path:
    return data_dir() / "presets"


def save_preset(name: str, methods: list[Method], folder: Path | None = None) -> Path:
    safe = re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "Preset"
    path = (folder or presets_dir()) / f"{safe}.json"
    write_json(path, {"app": "PR7-H", "format": 1, "name": name,
                      "created": datetime.now().isoformat(timespec="seconds"),
                      "methods": [m.to_dict() for m in methods]})
    return path


def load_preset(path: str | Path) -> list[Method]:
    """A PR7-H preset, or a preset saved by the original PyRenamer (converted)."""
    import json
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("methods"), list):
        return [m for m in (method_from(d) for d in data["methods"] if isinstance(d, dict)) if m is not None]
    if isinstance(data, dict):
        return from_pyrenamer(data)
    raise ValueError("not a preset")


def list_presets(folder: Path | None = None) -> list[tuple[str, Path]]:
    import json
    out = []
    for p in sorted((folder or presets_dir()).glob("*.json")):
        try:
            name = json.loads(p.read_text(encoding="utf-8")).get("name") or p.stem
        except (OSError, ValueError, AttributeError):
            continue
        out.append((str(name), p))
    return sorted(out, key=lambda t: t[0].casefold())


def pyrenamer_presets_dir() -> Path:
    return Path.home() / ".pyrenamer" / "presets"


def from_pyrenamer(state: dict) -> list[Method]:
    """The original PyRenamer's preset (one fixed set of rules, applied Replace, Remove, Insert, Case, Number, TV,
    Date/Time, Metadata, then Swap) as a method list in that same order, so it renames the same way."""
    def sec(k):
        v = state.get(k)
        return v if isinstance(v, dict) else {}

    def num(v, default=0):
        try:
            return int(str(v).strip())
        except (TypeError, ValueError):
            return default

    apply_to = "both" if sec("options").get("include_extension") else "name"
    out: list[Method] = []
    r = sec("replace")
    if r.get("find"):
        out.append(Replace(apply_to=apply_to, find=r["find"], replace=r.get("replace", ""), regex=bool(r.get("regex")),
                           case_sensitive=bool(r.get("case_sensitive", True))))
    r = sec("remove")
    rm = Remove(apply_to=apply_to, start=num(r.get("start")), count=num(r.get("count")),
                from_end=bool(r.get("from_end")), digits=bool(r.get("digits")), spaces=bool(r.get("spaces")),
                illegal=bool(r.get("illegal")), brackets=bool(r.get("brackets")),
                punctuation=bool(r.get("punctuation")), all_special=bool(r.get("all_special")))
    if rm.count > 0 or any((rm.digits, rm.spaces, rm.illegal, rm.brackets, rm.punctuation, rm.all_special)):
        out.append(rm)
    r = sec("insert")
    if r.get("text"):
        out.append(Insert(apply_to=apply_to, text=r["text"], position=num(r.get("position")),
                          from_end=bool(r.get("from_end"))))
    r = sec("case")
    if r.get("type") in CASES:
        out.append(Case(apply_to=apply_to, case=r["type"]))
    r = sec("number")
    if r.get("enabled"):
        out.append(Number(apply_to=apply_to, start=num(r.get("start"), 1), step=num(r.get("step"), 1),
                          padding=num(r.get("padding"), 2), position=str(r.get("position", "suffix")),
                          separator=str(r.get("separator", "_"))))
    r = sec("tv")
    if r.get("enabled"):
        out.append(TVShow(apply_to=apply_to, season=num(r.get("season"), 1),
                          episode_start=num(r.get("episode_start"), 1), episode_step=num(r.get("episode_step"), 1),
                          max_episodes=num(r.get("max_episodes")), format=str(r.get("format", "S00E00")),
                          separator=str(r.get("separator", " - ")), position=str(r.get("position", "prefix")),
                          show_name=str(r.get("show_name", "")) if r.get("include_show") else ""))
    r = sec("datetime")
    if r.get("enabled"):
        src = "modified" if str(r.get("source", "File modified date")) == "File modified date" else "now"
        out.append(DateTime(apply_to=apply_to, format=str(r.get("format", "%Y-%m-%d")), source=src,
                            position=str(r.get("position", "prefix")), separator=str(r.get("separator", "_"))))
    r = sec("metadata")
    if r.get("enabled"):
        out.append(Metadata(apply_to=apply_to, template=str(r.get("template", "{artist} - {title}"))))
    r = sec("swap")
    if r.get("enabled"):
        out.append(Swap(apply_to=apply_to, delimiter=str(r.get("delimiter", " - ")), only_selected=True))
    return out
