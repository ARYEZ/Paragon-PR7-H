"""The files in a batch (no Qt): what each one is called, its folder, and the details renaming methods can use
(dates, size, music tags, photo EXIF). Details are read the first time a method asks for them, so adding 10,000 files
doesn't open 10,000 files.

The tags and EXIF come from mutagen and Pillow when they're installed (they are in the built program); without them
the methods that use tags simply find none."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

AUDIO_EXTS = {".mp3", ".flac", ".ogg", ".opus", ".m4a", ".mp4", ".wav", ".wma", ".aiff", ".ape"}
PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic"}
AUDIO_TAGS = ("title", "artist", "album", "albumartist", "date", "genre", "tracknumber", "discnumber", "composer")
MAX_DEPTH = 32       # a folder tree deeper than this is a loop (a junction pointing up), not a library


def data_dir() -> Path:
    """%APPDATA%\\Paragon\\PR7-H (history, presets); PR7H_DATA in tests."""
    env = os.environ.get("PR7H_DATA")
    if env:
        return Path(env)
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    return Path(base) / "Paragon" / "PR7-H"


def split_name(name: str, is_dir: bool = False) -> tuple[str, str]:
    """("Film (2001)", "mkv") from "Film (2001).mkv". Folders have no extension (Advanced Renamer treats a folder's
    whole name as its name), and neither do names like ".gitignore" (the dot starts the name)."""
    if is_dir:
        return name, ""
    stem, ext = os.path.splitext(name)
    return stem, ext[1:]


def join_name(stem: str, ext: str) -> str:
    return f"{stem}.{ext}" if ext else stem


@dataclass
class FileItem:
    path: str
    is_dir: bool = False
    _meta: dict[str, Any] | None = field(default=None, repr=False)

    @classmethod
    def of(cls, path: str) -> "FileItem":
        return cls(os.path.abspath(path), os.path.isdir(path))

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    @property
    def stem(self) -> str:
        return split_name(self.name, self.is_dir)[0]

    @property
    def ext(self) -> str:
        return split_name(self.name, self.is_dir)[1]

    def moved_to(self, path: str) -> None:
        """After a rename: the item is the new path; its dates and tags didn't change, so they're kept."""
        self.path = path

    @property
    def metadata(self) -> dict[str, Any]:
        if self._meta is None:
            self._meta = read_metadata(self.path, self.is_dir)
        return self._meta

    def forget_metadata(self) -> None:
        self._meta = None


def read_metadata(path: str, is_dir: bool = False) -> dict[str, Any]:
    """Dates and size, then music tags or photo EXIF by extension. Never raises: a file that can't be read has
    fewer details."""
    meta: dict[str, Any] = {}
    try:
        st = os.stat(path)
        meta["modified_date"] = datetime.fromtimestamp(st.st_mtime)
        meta["created_date"] = datetime.fromtimestamp(getattr(st, "st_birthtime", st.st_ctime))
        meta["size"] = 0 if is_dir else st.st_size
    except OSError:
        pass
    if is_dir:
        return meta
    ext = os.path.splitext(path)[1].lower()
    if ext in AUDIO_EXTS:
        meta.update(audio_tags(path))
    elif ext in PHOTO_EXTS:
        meta.update(exif(path))
    return meta


def audio_tags(path: str) -> dict[str, str]:
    try:
        from mutagen import File as MutagenFile
    except ImportError:
        return {}
    try:
        audio = MutagenFile(path, easy=True)
    except Exception:  # noqa: BLE001 - mutagen raises many kinds for damaged files
        return {}
    out: dict[str, str] = {}
    if not audio or not getattr(audio, "tags", None):
        return out
    for key in AUDIO_TAGS:
        try:
            v = audio.tags.get(key)
        except Exception:  # noqa: BLE001
            v = None
        if v:
            out[key] = str(v[0] if isinstance(v, list) else v)
    if "date" in out:
        out.setdefault("year", out["date"][:4])
    if "tracknumber" in out:                       # "3/12" -> track 3 (the method pads it if asked)
        out["track"] = out["tracknumber"].split("/")[0]
    return out


def exif(path: str) -> dict[str, Any]:
    """EXIF fields by their lower-case names (datetimeoriginal, make, model ...), as the original PyRenamer had."""
    try:
        from PIL import Image
        from PIL.ExifTags import TAGS
    except ImportError:
        return {}
    out: dict[str, Any] = {}
    try:
        with Image.open(path) as img:
            data = img.getexif()
            fields = dict(data)
            try:
                fields.update(data.get_ifd(0x8769))  # the Exif sub-IFD: DateTimeOriginal and the camera settings
            except Exception:  # noqa: BLE001
                pass
            for tag_id, value in fields.items():
                if isinstance(value, bytes):
                    continue
                out[str(TAGS.get(tag_id, tag_id)).lower()] = value
            out.setdefault("width", img.width)
            out.setdefault("height", img.height)
    except Exception:  # noqa: BLE001 - not a picture Pillow knows, or damaged
        return {}
    return out


def scan(paths: list[str], recursive: bool = False, include_folders: bool = False,
         include_files: bool = True) -> list[str]:
    """What adding these paths puts in the list: files as they are; a folder's files (and its subfolders' with
    `recursive`); folders themselves with `include_folders` (Advanced Renamer's "Add folders" choices). Sorted the
    way Explorer sorts (natural order), each folder's contents together. Folders that can't be read are skipped."""
    out: list[str] = []

    def walk(folder: str, depth: int):
        try:
            entries = sorted(os.scandir(folder), key=lambda e: natural_key(e.name))
        except OSError:
            return
        subdirs = []
        for e in entries:
            try:
                is_dir = e.is_dir()
            except OSError:
                continue
            if is_dir:
                if include_folders:
                    out.append(os.path.abspath(e.path))
                subdirs.append(e.path)
            elif include_files:
                out.append(os.path.abspath(e.path))
        if recursive and depth < MAX_DEPTH:
            for d in subdirs:
                walk(d, depth + 1)

    for p in paths:
        if os.path.isdir(p):
            walk(p, 0)
        elif os.path.exists(p):
            out.append(os.path.abspath(p))
    return out


def natural_key(s: str):
    """ "Episode 2" before "Episode 10" (Explorer's order), case-insensitive."""
    import re
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", s)]


def human_size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return (f"{n} byte" if n == 1 else f"{n} bytes") if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def write_json(path: Path, data) -> None:
    """Whole or not at all: written beside, then moved over (a crash mid-write never leaves half a file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)
