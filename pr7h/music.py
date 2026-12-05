"""The music library (no Qt): a folder per artist, a folder per album inside (tracks straight in an artist's folder
make an album named after the artist, listed first), as the original's MusicLibraryDialog scanned it; cached like
the movie and TV libraries."""

from __future__ import annotations

import os

from . import media, tags
from .files import natural_key

COVERS = ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "album.jpg", "front.jpg", "front.png")
ARTIST_IMAGES = ("artist.jpg", "artist.png", "folder.jpg")
# Kodi keeps an artist's wide pictures in the artist's folder; an album folder may have its own, which win.
FANART = ("fanart.jpg", "fanart.png")
LANDSCAPE = ("landscape.jpg", "landscape.png")


def _first(folder: str, lower: dict, wanted: tuple) -> str:
    return next((os.path.join(folder, lower[c]) for c in wanted if c in lower), "")


def _files(folder: str) -> list[str]:
    try:
        return sorted(os.listdir(folder), key=natural_key)
    except OSError:
        return []


def album_entry(folder: str, name: str | None = None, loose: bool = False) -> dict | None:
    names = _files(folder)
    tracks = [os.path.join(folder, f) for f in names if tags.is_audio(f) and os.path.isfile(os.path.join(folder, f))]
    if not tracks:
        return None
    lower = {f.lower(): f for f in names}
    cover = _first(folder, lower, COVERS)
    return {"name": name or os.path.basename(folder), "path": folder, "loose": loose, "tracks": tracks,
            "track_count": len(tracks), "has_cover": bool(cover), "cover_path": cover,
            "fanart_path": "" if loose else _first(folder, lower, FANART),
            "landscape_path": "" if loose else _first(folder, lower, LANDSCAPE)}


def artist_entry(folder: str) -> dict | None:
    albums = []
    loose = album_entry(folder, os.path.basename(folder), loose=True)
    if loose:
        albums.append(loose)
    for f in _files(folder):
        p = os.path.join(folder, f)
        if os.path.isdir(p) and not f.startswith("."):
            a = album_entry(p)
            if a:
                albums.append(a)
            else:                                          # "CD1" / "CD2" style: one level deeper
                for sub in _files(p):
                    sp = os.path.join(p, sub)
                    if os.path.isdir(sp):
                        a = album_entry(sp, f"{f} / {sub}")
                        if a:
                            albums.append(a)
    if not albums:
        return None
    lower = {f.lower(): f for f in _files(folder)}
    image = _first(folder, lower, ARTIST_IMAGES)
    fanart, landscape = _first(folder, lower, FANART), _first(folder, lower, LANDSCAPE)
    try:
        added = os.path.getmtime(folder)
    except OSError:
        added = 0
    return {"name": os.path.basename(folder), "path": folder, "albums": albums, "album_count": len(albums),
            "track_count": sum(a["track_count"] for a in albums), "has_artist_image": bool(image),
            "image_path": image, "fanart_path": fanart, "landscape_path": landscape, "added": added}


def scan_music(folder: str) -> list[dict]:
    out = []
    for f in _files(folder):
        p = os.path.join(folder, f)
        if os.path.isdir(p) and not f.startswith("."):
            a = artist_entry(p)
            if a:
                out.append(a)
    return out


def load_music(folders: list[str], force: bool = False) -> tuple[list[dict], bool]:
    if not force:
        cached = [media.load_cache("music", f) for f in folders]
        if folders and all(c is not None for c in cached):
            return [a for c in cached for a in c], True
    out = []
    for f in folders:
        found = scan_music(f)
        media.save_cache("music", f, found)
        out += found
    return out, False


def save_music_caches(folders: list[str], artists: list[dict]) -> None:
    for f in folders:
        media.save_cache("music", f, [a for a in artists if media.under(a["path"], f)])


def save_folder_cover(folder: str, data: bytes) -> str:
    """The album's cover as cover.jpg / cover.png in its folder (players and the library read it)."""
    path = os.path.join(folder, "cover.png" if tags.mime_of(data) == "image/png" else "cover.jpg")
    with open(path + ".part", "wb") as fh:
        fh.write(data)
    os.replace(path + ".part", path)
    return path
