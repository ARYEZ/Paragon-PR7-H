"""The file library (no Qt): a folder's files by type, as the original's File Library listed them, for choosing which
go to the renamer."""

from __future__ import annotations

import os

from .files import natural_key

TYPES = {
    "video": (".mkv", ".mp4", ".avi", ".mov", ".wmv", ".m4v", ".ts", ".m2ts", ".webm"),
    "audio": (".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".wma"),
    "images": (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff"),
    "documents": (".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls", ".xlsx"),
}
TITLES = {"all": "All", "video": "Video", "audio": "Audio", "images": "Images", "documents": "Documents"}


def kind_of(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    return next((k for k, exts in TYPES.items() if ext in exts), "other")


def scan_library(folder: str, recursive: bool = False) -> list[dict]:
    """[{"path", "name", "folder" (relative), "ext", "kind", "size"}], hidden files and folders left out, in natural
    order by name."""
    out = []

    def add(root, name):
        p = os.path.join(root, name)
        try:
            size = os.path.getsize(p)
        except OSError:
            size = 0
        rel = os.path.relpath(root, folder)
        out.append({"path": p, "name": name, "folder": "" if rel == "." else rel,
                    "ext": os.path.splitext(name)[1].lower(), "kind": kind_of(name), "size": size})

    if recursive:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if not f.startswith("."):
                    add(root, f)
    else:
        try:
            names = os.listdir(folder)
        except OSError:
            names = []
        for f in names:
            if not f.startswith(".") and os.path.isfile(os.path.join(folder, f)):
                add(folder, f)
    out.sort(key=lambda e: natural_key(e["name"]))
    return out


def shown(entries: list[dict], kind: str = "all", text: str = "") -> list[dict]:
    """The filter: a type ("all" shows "other" too) and a piece of the name."""
    text = text.strip().lower()
    return [e for e in entries if (kind == "all" or e["kind"] == kind) and (not text or text in e["name"].lower())]
