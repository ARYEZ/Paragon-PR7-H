"""Media libraries (no Qt): reading titles, years and episode numbers from file names, the movie / TV / music library
scans, and their cache. Ported from the original Paragon Publisher's MediaFileParser, LibraryCache and the libraries'
folder analysis.

Fixes kept from the inventory of the original: the movie scan reads the NFO's TMDB id (the original looked for a key
the parser never set, so it was always empty), and loose videos straight in a library folder count as movies, the way
tinyMediaManager counts them (the original only looked in subfolders)."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from . import nfo
from .files import data_dir, natural_key, write_json

VIDEO_EXTS = {".mkv", ".mp4", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".ts", ".m2ts", ".mpg", ".mpeg"}
AUDIO_EXTS = {".mp3", ".flac", ".m4a", ".mp4", ".ogg", ".opus", ".wma", ".wav", ".aiff", ".ape", ".aac"}
ILLEGAL = '<>:"/\\|?*'

# words that end a movie title in a release name: everything from the first of them on is dropped
_JUNK = (r"2160p|1080p|1080i|720p|576p|480p|4k|uhd|hdr10?|dv|bluray|blu-ray|bdrip|brrip|webrip|web-dl|webdl|web|"
         r"hdtv|dvdrip|dvdscr|dvd|remux|x264|x265|h\.?264|h\.?265|hevc|avc|xvid|divx|aac|ac3|dts|ddp?5\.1|atmos|"
         r"truehd|10bit|8bit|proper|repack|extended|unrated|remastered|imax|internal|limited|multi|subbed")


def is_video(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in VIDEO_EXTS


def is_audio(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in AUDIO_EXTS


def safe(name: str) -> str:
    """A name Windows accepts: the characters it refuses removed, no trailing dots or spaces."""
    name = "".join(c for c in name if c not in ILLEGAL)
    return re.sub(r"\s+", " ", name).strip().rstrip(". ")


def _tidy(title: str) -> str:
    title = re.sub(r"[._]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip(" -([")
    return title


def parse_movie(filename: str) -> dict:
    """{"title", "year"} from a movie's file or folder name: "The.Matrix.1999.1080p.BluRay.mkv" -> The Matrix,
    1999; "Alien (1979)" -> Alien, 1979."""
    stem = filename
    if os.path.splitext(filename)[1].lower() in VIDEO_EXTS:
        stem = os.path.splitext(filename)[0]
    stem = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", stem)
    years = list(re.finditer(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", stem))
    year = ""
    if years:
        # the last year that isn't the whole title ("2001 A Space Odyssey 1968" -> 1968; "1917 (2019)" -> 2019)
        cand = [m for m in years if m.start() > 0] or years
        m = cand[-1]
        if m.start() > 0:
            year, stem = m.group(1), stem[:m.start()]
    junk = re.search(rf"(?i)(?:^|[\s._\-(\[])(?:{_JUNK})(?=$|[\s._\-)\]])", stem)
    if junk and junk.start() > 0:
        stem = stem[:junk.start()]
    return {"title": _tidy(stem), "year": year}


TV_PATTERNS = (
    r"^(?P<show>.+?)[\s._-]*[Ss](?P<season>\d{1,2})[\s._-]*[Ee](?P<episode>\d{1,3})",
    r"^(?P<show>.+?)[\s._-]+(?P<season>\d{1,2})x(?P<episode>\d{2,3})",
    r"^(?P<show>.+?)[\s._-]+Season[\s._-]*(?P<season>\d{1,2})[\s._-]*Episode[\s._-]*(?P<episode>\d{1,3})",
)


def parse_episode(filename: str) -> dict:
    """{"show", "season", "episode", "title"} from an episode's file name ("Show.Name.S01E02.Pilot.mkv"); season
    and episode are 0 when the name has no numbers."""
    stem = os.path.splitext(filename)[0] if is_video(filename) else filename
    stem = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", stem).strip()
    for pat in TV_PATTERNS:
        m = re.match(pat, stem, re.I)
        if m:
            rest = stem[m.end():]
            rest = re.sub(r"^[Ee]\d{1,3}", "", rest)                   # S01E01E02: the second number
            junk = re.search(rf"(?i)(?:^|[\s._\-(\[])(?:{_JUNK})(?=$|[\s._\-)\]])", rest)
            if junk:
                rest = rest[:junk.start()]
            return {"show": _tidy(m.group("show")), "season": int(m.group("season")),
                    "episode": int(m.group("episode")), "title": _tidy(rest)}
    return {"show": "", "season": 0, "episode": 0, "title": ""}


def movie_filename(details: dict, ext: str) -> str:
    """The original's movie name: "Title (Year).ext" ("Title.ext" without a year)."""
    title = safe(details.get("title", "") or "Unknown")
    year = str(details.get("year") or (details.get("release_date") or "")[:4])
    return f"{title} ({year}){ext}" if year else f"{title}{ext}"


def episode_filename(show: str, season: int, episode: int, title: str, ext: str) -> str:
    """The original's episode name: "Show - S01E02 - Title.ext"."""
    base = f"{safe(show)} - S{int(season):02d}E{int(episode):02d}"
    title = safe(title or "")
    return f"{base} - {title}{ext}" if title else f"{base}{ext}"


# ------------------------------------------------------------------------------------------------ cache
CACHE_VERSION = 1
# A kind whose entries gained fields gets its own version, so only that library is scanned again ("music" 2: the
# artist's fanart / landscape, 0.9.3).
KIND_VERSIONS = {"music": 2}


def cache_version(kind: str) -> int:
    return KIND_VERSIONS.get(kind, CACHE_VERSION)


def cache_dir() -> Path:
    d = data_dir() / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cache_path(kind: str, folder: str) -> Path:
    key = hashlib.md5(os.path.normcase(os.path.abspath(folder)).encode("utf-8")).hexdigest()[:12]
    return cache_dir() / f"{kind}_{key}.json"


def load_cache(kind: str, folder: str) -> list | None:
    """A library folder's last scan, or None when there's none (or it's from another version / folder)."""
    try:
        data = json.loads(_cache_path(kind, folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data.get("version") != cache_version(kind) or os.path.normcase(data.get("library_path", "")) != \
            os.path.normcase(os.path.abspath(folder)):
        return None
    return data.get("items")


def save_cache(kind: str, folder: str, items: list) -> None:
    write_json(_cache_path(kind, folder), {"version": cache_version(kind), "library_path": os.path.abspath(folder),
                                           "cached_at": datetime.now().isoformat(timespec="seconds"),
                                           "items": items})


def clear_cache(kind: str | None = None, folder: str | None = None) -> None:
    if kind and folder:
        _cache_path(kind, folder).unlink(missing_ok=True)
        return
    for p in cache_dir().glob(f"{kind}_*.json" if kind else "*.json"):
        p.unlink(missing_ok=True)


def under(path: str, folder: str) -> bool:
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


# ------------------------------------------------------------------------------------------------ movies
def _listdir(folder: str) -> list[str]:
    try:
        return sorted(os.listdir(folder), key=natural_key)
    except OSError:
        return []


def movie_entry(video: str, own_folder: bool) -> dict:
    """What the library shows for one movie: its video, NFO (title, year, ids) and artwork. `own_folder`: the movie
    has a folder to itself (folder-named NFO and plain poster.jpg count), or it's loose among others."""
    folder = os.path.dirname(video)
    base = os.path.splitext(os.path.basename(video))[0]
    nfo_path = None
    names = [f"{base}.nfo"] + (["movie.nfo", f"{os.path.basename(folder)}.nfo"] if own_folder else [])
    for n in names:
        if os.path.isfile(os.path.join(folder, n)):
            nfo_path = os.path.join(folder, n)
            break
    if nfo_path is None and own_folder:
        nfo_path = nfo.find_movie_nfo(video)
    data = nfo.parse_movie(nfo_path) if nfo_path else None
    guess = parse_movie(os.path.basename(folder) if own_folder else os.path.basename(video))
    if own_folder and not guess["year"]:
        g2 = parse_movie(os.path.basename(video))
        guess = g2 if g2["year"] else guess
    art = nfo.find_movie_artwork(video) if own_folder else \
        nfo._lookup(folder, {k: [p for p in v if "{b}" in p] for k, v in nfo.MOVIE_ART.items()}, base)
    title = (data or {}).get("title") or guess["title"] or base
    year = str((data or {}).get("year") or guess["year"] or "")
    try:
        st = os.stat(video)
        size, added = st.st_size, max(st.st_mtime, os.path.getmtime(folder))
    except OSError:
        size, added = 0, 0
    return {"name": title, "title": title, "year": year, "path": folder, "video_file": video,
            "own_folder": own_folder, "size": size, "added": added,
            "has_nfo": bool(data), "nfo_path": nfo_path or "", "tmdb_id": (data or {}).get("id") or "",
            "imdb_id": (data or {}).get("imdb_id") or "", "genres": (data or {}).get("genres", []),
            "rating": (data or {}).get("vote_average", 0), "runtime": (data or {}).get("runtime", 0),
            "plot": (data or {}).get("overview", ""), "set_name": (data or {}).get("set_name", ""),
            **{f"{k}_path": v or "" for k, v in art.items()},
            **{f"has_{k}": bool(v) for k, v in art.items()}}


def _largest_video(folder: str) -> tuple[str | None, int]:
    vids = []
    for f in _listdir(folder):
        p = os.path.join(folder, f)
        if is_video(f) and os.path.isfile(p) and not re.search(r"(?i)(?:^|[-._ ])(sample|trailer)(?:[-._ ]|$)", f):
            try:
                vids.append((os.path.getsize(p), p))
            except OSError:
                pass
    if not vids:
        return None, 0
    return max(vids)[1], len(vids)


def scan_movies(folder: str, should_stop=lambda: False) -> list[dict]:
    """The movies in one library folder: each subfolder with videos is one movie (its largest video; samples and
    trailers aside), each video straight in the folder is one movie. Folders nested deeper (collections:
    "Alien Collection/Alien (1979)") are followed."""
    out = []

    def walk(d: str, depth: int):
        for f in _listdir(d):
            if should_stop():
                return
            p = os.path.join(d, f)
            if f.startswith("."):
                continue
            if os.path.isdir(p):
                video, count = _largest_video(p)
                if video:
                    e = movie_entry(video, own_folder=True)
                    e["video_count"] = count
                    out.append(e)
                elif depth < 2:
                    walk(p, depth + 1)
            elif depth == 0 and is_video(f):
                e = movie_entry(p, own_folder=False)
                e["video_count"] = 1
                out.append(e)

    walk(folder, 0)
    out.sort(key=lambda m: natural_key(m["name"]))
    return out


def load_movies(folders: list[str], force: bool = False, should_stop=lambda: False) -> tuple[list[dict], bool]:
    """Every library folder's movies, from the cache when every folder has one (and not `force`), else scanned (and
    cached). Returns (movies, from_cache)."""
    if not force:
        cached = [load_cache("movie", f) for f in folders]
        if folders and all(c is not None for c in cached):
            return [m for c in cached for m in c], True
    movies = []
    for f in folders:
        if should_stop():
            break
        found = scan_movies(f, should_stop)
        save_cache("movie", f, found)
        movies += found
    return movies, False


def save_movie_caches(folders: list[str], movies: list[dict]) -> None:
    """The movies split back into their library folders' caches (after one movie was rescanned or edited)."""
    for f in folders:
        save_cache("movie", f, [m for m in movies if under(m["path"], f)])


def rescan_movie(m: dict) -> dict:
    e = movie_entry(m["video_file"], m.get("own_folder", True)) if os.path.isfile(m["video_file"]) else None
    if e is None and os.path.isdir(m["path"]):
        video, _n = _largest_video(m["path"])
        e = movie_entry(video, True) if video else None
    return e or m


def sort_items(items: list[dict], how: str) -> list[dict]:
    """The library's sort: "name" (natural, case-insensitive), "date" (newest first), "year", "rating"."""
    if how == "date":
        return sorted(items, key=lambda m: m.get("added", 0), reverse=True)
    if how == "year":
        return sorted(items, key=lambda m: (str(m.get("year") or "0000"), natural_key(m["name"])), reverse=True)
    if how == "rating":
        return sorted(items, key=lambda m: float(m.get("rating") or 0), reverse=True)
    return sorted(items, key=lambda m: natural_key(m["name"]))


# ------------------------------------------------------------------------------------------------ PyRenamer's settings
def pyrenamer_config() -> dict:
    """The original program's settings (~/.pyrenamer_config.json): its API keys, library folders and genres are
    offered to PR7-H the first time (Settings > Import PyRenamer Settings)."""
    try:
        data = json.loads((Path.home() / ".pyrenamer_config.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def pyrenamer_folders(cfg: dict, kind: str) -> list[str]:
    paths = cfg.get(f"{kind}_library_paths")
    if not isinstance(paths, list):
        one = cfg.get(f"{kind}_library_path")
        paths = [one] if one else []
    return [p for p in paths if isinstance(p, str) and os.path.isdir(p)]


# ------------------------------------------------------------------------------------------------ renaming
def companions(video: str) -> list[str]:
    """The files that belong to a video by name: "Movie.nfo", "Movie-poster.jpg", "Movie.en.srt" beside "Movie.mkv"."""
    folder = os.path.dirname(video)
    base = os.path.splitext(os.path.basename(video))[0]
    out = []
    for f in _listdir(folder):
        p = os.path.join(folder, f)
        if p == video or not os.path.isfile(p):
            continue
        if f.startswith(base) and len(f) > len(base) and f[len(base)] in ".-_ ":
            out.append(p)
    return out


def movie_rename_pairs(m: dict, details: dict, folder_too: bool = True) -> list[tuple[str, str]]:
    """(old, new) paths that give a movie the original's name, "Title (Year)": its video and the files named after it,
    then (a movie with a folder to itself) the folder. Run them with rename.run, so Undo (Ctrl+Z) can take them back."""
    video = m["video_file"]
    ext = os.path.splitext(video)[1]
    new_base = os.path.splitext(movie_filename(details, ext))[0]
    old_base = os.path.splitext(os.path.basename(video))[0]
    folder = os.path.dirname(video)
    pairs = []
    if new_base != old_base:
        pairs.append((video, os.path.join(folder, new_base + ext)))
        for c in companions(video):
            name = os.path.basename(c)
            pairs.append((c, os.path.join(folder, new_base + name[len(old_base):])))
    if folder_too and m.get("own_folder") and os.path.basename(folder) != new_base:
        pairs.append((folder, os.path.join(os.path.dirname(folder), new_base)))
    return pairs


# ------------------------------------------------------------------------------------------------ saving
ART_FILES = {"poster": "poster.jpg", "fanart": "fanart.jpg", "landscape": "landscape.jpg", "logo": "logo.png",
             "banner": "banner.jpg", "disc": "disc.png", "clearart": "clearart.png"}


def art_file(video: str, kind: str, own_folder: bool) -> str:
    """Where a movie's artwork goes: the original's names in a movie's own folder ("poster.jpg"); beside a loose
    video, Kodi's names after the video ("Movie-poster.jpg"), so two movies in one folder don't share a poster."""
    name = ART_FILES[kind]
    folder = os.path.dirname(video)
    if own_folder:
        return os.path.join(folder, name)
    base = os.path.splitext(os.path.basename(video))[0]
    return os.path.join(folder, f"{base}-{name}")


def save_movie(video: str, details: dict, art: dict, own_folder: bool = True, write_nfo: bool = True,
               prober=None, fetch_image=None) -> tuple[list[str], list[str]]:
    """Write a movie's NFO ("<video name>.nfo", with stream details when ffprobe is there) and download the artwork
    chosen: `art` is {kind: address or TMDB path}. Returns (files written, errors)."""
    from .scrapers import ScrapeError, TMDB, download
    fetch_image = fetch_image or download
    written, errors = [], []
    if write_nfo:
        d = dict(details)
        info = (prober or nfo.probe)(video)
        if info:
            d["fileinfo"] = info
        path = os.path.splitext(video)[0] + ".nfo"
        try:
            nfo.write(path, nfo.movie_nfo(d))
            written.append(path)
        except OSError as e:
            errors.append(f"{os.path.basename(path)}: {e.strerror or e}")
    for kind, src in art.items():
        if not src or kind not in ART_FILES:
            continue
        url = src if src.startswith(("http://", "https://")) else TMDB.image_url(src, "original")
        target = art_file(video, kind, own_folder)
        try:
            data = fetch_image(url)
            tmp = target + ".part"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
            written.append(target)
        except (ScrapeError, OSError) as e:
            errors.append(f"{os.path.basename(target)}: {e}")
    return written, errors


def download_missing_art(m: dict, tmdb, fanart, language: str = "en") -> tuple[list[str], list[str]]:
    """tinyMediaManager's "Download missing artwork": every kind a scraped movie hasn't got yet (what's there is
    kept), the best of TMDB's and Fanart.tv's."""
    from . import art
    missing = [k for k in art.KINDS if not m.get(f"has_{k}")]
    if not missing or not m.get("tmdb_id"):
        return [], []
    chosen = art.pick_all("movie", m["tmdb_id"], tmdb, fanart, missing, language=language)
    return save_movie(m["video_file"], {}, chosen, m.get("own_folder", True), write_nfo=False)
