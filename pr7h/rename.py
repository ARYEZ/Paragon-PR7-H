"""Batch renaming (no Qt), the way Advanced Renamer does it: a list of renaming methods, applied top to bottom to
every file's name, previewed live, then run as one batch that can be undone.

The methods are the original PyRenamer's (Replace, Remove, Insert, Case, Number, TV Show, Date/Time, Metadata,
Swap), each now a separate entry in the list: any number of each, in any order, each switched on or off and applied to
the name, the extension or both (Advanced Renamer's "Apply to").

Running a batch is safe for swaps and chains (A -> B while B -> C, or two files trading names): files whose new name
is held by another file of the batch move to a temporary name first, then to their new name. A file whose new name
belongs to a file outside the batch is never overwritten: it's a problem, shown before anything is renamed."""

from __future__ import annotations

import os
import re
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
        meta = ctx.metadata
        if self.source == "taken":
            raw = meta.get("datetimeoriginal") or meta.get("datetime")
            if isinstance(raw, str):
                try:
                    return datetime.strptime(raw.strip()[:19], "%Y:%m:%d %H:%M:%S")
                except ValueError:
                    pass
            return meta.get("modified_date") or datetime.now()    # no EXIF date: the file's, as Advanced Renamer
        if self.source in ("modified", "created"):
            return meta.get(f"{self.source}_date") or datetime.now()
        return datetime.now()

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


TAG_RE = re.compile(r"\{(\w+)(?::(\d+))?\}")


@dataclass
class Metadata(Method):
    """A new name from a pattern of the file's details: {artist} - {title}, {track:2} {title}, {year} ... A file
    missing any of them gets the fallback ({original} keeps its name)."""
    KIND: ClassVar[str] = "metadata"
    TITLE: ClassVar[str] = "Tags and Metadata"
    template: str = "{artist} - {title}"
    fallback: str = "{original}"

    def transform(self, text, ctx):
        meta = ctx.metadata
        missing = False

        def value(m):
            nonlocal missing
            key, pad = m.group(1).lower(), m.group(2)
            if key == "original":
                v = text
            elif key in ("n", "index"):
                v = str(ctx.index + 1)
            else:
                raw = meta.get(key)
                v = "" if raw is None else (raw.strftime("%Y-%m-%d") if isinstance(raw, datetime) else str(raw))
            if not v.strip():
                missing = True
                return ""
            return v.zfill(int(pad)) if pad and v.isdigit() else v

        result = TAG_RE.sub(value, self.template)
        if missing:
            result = self.fallback.replace("{original}", text)
        return re.sub(r'[<>:"/\\|?*]', "_", result)

    def summary(self):
        return self.template or "No pattern yet"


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


METHODS: dict[str, type[Method]] = {m.KIND: m for m in (Replace, Remove, Insert, Case, Number, TVShow, DateTime,
                                                       Metadata, Swap)}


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


def problems(items: list[FileItem], names: list[str]) -> list[str | None]:
    """For each file, why it can't be renamed to its new name (None when it can or doesn't change). Checked before a
    batch runs: nothing is renamed while any changed file has a problem's text here."""
    out: list[str | None] = [None] * len(items)
    targets: dict[str, list[int]] = {}
    sources = {_key(it.path): i for i, it in enumerate(items)}
    for i, (it, nm) in enumerate(zip(items, names)):
        if nm == it.name:
            continue
        p = name_problem(nm)
        if p:
            out[i] = p
            continue
        targets.setdefault(_key(os.path.join(it.folder, nm)), []).append(i)
    for key, idx in targets.items():
        if len(idx) > 1:
            for i in idx:
                out[i] = f"{len(idx)} files would get this name"
            continue
        i = idx[0]
        holder = sources.get(key)
        target = os.path.join(items[i].folder, names[i])
        if holder is None and os.path.lexists(target) and key != _key(items[i].path):
            out[i] = "A file with this name is already there"
        elif holder is not None and holder != i and names[holder] == items[holder].name:
            out[i] = f"“{items[holder].name}” is in the batch but keeps its name"
    return out


@dataclass
class Batch:
    """A batch that ran: what was renamed (old path, new path), in order, and what failed."""
    when: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    renamed: list[tuple[str, str]] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    undone: bool = False

    def to_dict(self):
        return {"when": self.when, "renamed": [list(p) for p in self.renamed],
                "errors": [list(e) for e in self.errors], "undone": self.undone}

    @classmethod
    def from_dict(cls, d):
        return cls(str(d.get("when", "")), [tuple(p) for p in d.get("renamed", []) if len(p) == 2],
                   [tuple(e) for e in d.get("errors", []) if len(e) == 2], bool(d.get("undone", False)))


def _temp_beside(path: str) -> str:
    folder = os.path.dirname(path)
    while True:
        t = os.path.join(folder, f".pr7h-{uuid.uuid4().hex[:12]}")
        if not os.path.lexists(t):
            return t


def run(pairs: list[tuple[str, str]], progress=None, rename=os.rename) -> Batch:
    """Rename (old path, new path) pairs. Files whose new name is held by another file of the batch, and files whose
    name changes only in case, go to a temporary name first (step 1), then everything goes to its new name (step 2),
    so swaps and chains work. A step that fails puts that file back where it was and is listed in `errors`; the
    others carry on. `progress(done, total)` after each file."""
    batch = Batch()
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


def undo(batch: Batch, progress=None, rename=os.rename) -> Batch:
    """Put a batch's files back: every rename reversed, as one batch of its own (so chains undo too)."""
    back = run([(new, old) for old, new in reversed(batch.renamed)], progress, rename)
    batch.undone = True
    return back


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
        if batch.renamed:
            self.batches.append(batch)
            del self.batches[:-self.KEEP]
            self.save()

    def last_undoable(self) -> Batch | None:
        return next((b for b in reversed(self.batches) if not b.undone and b.renamed), None)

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
    rows = [(b.when, "undone" if b.undone else "renamed", o, n) for b in batches for o, n in b.renamed]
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
