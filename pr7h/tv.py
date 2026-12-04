"""TV shows (no Qt): the TV library scan (a folder per show, episodes anywhere inside: "Season 1" folders or not),
matching episode files to TMDB's episodes, writing tvshow.nfo, episode NFOs, show / season artwork and episode
thumbs, renaming episodes "Show - S01E02 - Title", and capturing a thumb from the video with ffmpeg. Ported from the
original's TVLibraryDialog, TVEditorDialog and TVScraperDialog.

Fixes from the original: tvshow.nfo and the show's artwork go in the show's own folder (the original wrote them
beside whichever episode was selected, inside "Season 1" when there was one); every season is matched at once (the
original matched one season at a time); an episode's NFO is written under its new name after a rename (the original
wrote it first and left it behind); season posters ("season01-poster.jpg") are written (they were only read)."""

from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
import tempfile

from . import media, nfo
from .files import natural_key

SHOW_ART = {"poster": "poster.jpg", "fanart": "fanart.jpg", "landscape": "landscape.jpg", "logo": "clearlogo.png",
            "banner": "banner.jpg", "clearart": "clearart.png", "characterart": "characterart.png"}
SHOW_KINDS = tuple(SHOW_ART)


def season_poster_name(season: int) -> str:
    """Kodi's name for a season's poster, in the show's folder."""
    return "season-specials-poster.jpg" if season == 0 else f"season{season:02d}-poster.jpg"


def _season_from_folder(path: str) -> int | None:
    m = re.search(r"(?i)\b(?:season|series|staffel|saison)[\s._-]*(\d{1,3})\b", os.path.basename(os.path.dirname(path)))
    if m:
        return int(m.group(1))
    if re.search(r"(?i)^specials?$", os.path.basename(os.path.dirname(path))):
        return 0
    return None


def episode_entry(video: str) -> dict:
    """An episode file: season and episode (from the name, or a "Season 2" folder), title (its NFO's, else the
    name's), whether it has an NFO and a thumb."""
    name = os.path.basename(video)
    p = media.parse_episode(name)
    season, episode = p["season"], p["episode"]
    if not episode:
        m = re.search(r"(?i)(?:^|[\s._-])(?:e|ep|episode)[\s._-]*(\d{1,3})(?:$|[\s._-])", os.path.splitext(name)[0])
        if m:
            episode = int(m.group(1))
    folder_season = _season_from_folder(video)
    if not p["season"] and folder_season is not None:
        season = folder_season
    if episode and not season and folder_season is None and not p["season"]:
        season = 1
    nfo_path = nfo.find_episode_nfo(video)
    data = nfo.parse_episode(nfo_path) if nfo_path else None
    base = os.path.splitext(video)[0]
    thumb = next((base + s for s in ("-thumb.jpg", "-thumb.png") if os.path.isfile(base + s)), "")
    title = (data or {}).get("title") or p["title"]
    return {"file": video, "season": (data or {}).get("season") or season, "episode": (data or {}).get("episode") or episode,
            "title": title, "has_nfo": bool(data), "nfo_path": nfo_path or "", "thumb_path": thumb,
            "has_thumb": bool(thumb), "aired": (data or {}).get("aired", ""), "plot": (data or {}).get("plot", "")}


def show_entry(folder: str) -> dict | None:
    """A show folder: its episodes (recursively), tvshow.nfo (title, year, ids), artwork. None without videos."""
    videos = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in ("extras", "featurettes"))
        for f in files:
            if media.is_video(f) and not re.search(r"(?i)(?:^|[-._ ])(sample|trailer)(?:[-._ ]|$)", f):
                videos.append(os.path.join(root, f))
    if not videos:
        return None
    episodes = sorted((episode_entry(v) for v in videos),
                      key=lambda e: (e["season"], e["episode"], natural_key(os.path.basename(e["file"]))))
    nfo_path = os.path.join(folder, "tvshow.nfo")
    data = nfo.parse_tvshow(nfo_path) if os.path.isfile(nfo_path) else None
    guess = media.parse_movie(os.path.basename(folder))
    art = nfo.find_tvshow_artwork(folder)
    seasons = sorted({e["season"] for e in episodes})
    season_posters = {s: os.path.isfile(os.path.join(folder, season_poster_name(s))) for s in seasons}
    try:
        added = os.path.getmtime(folder)
    except OSError:
        added = 0
    return {"name": (data or {}).get("title") or guess["title"] or os.path.basename(folder),
            "year": str((data or {}).get("year") or (data or {}).get("premiered", "")[:4] or guess["year"]),
            "path": folder, "added": added, "episode_count": len(episodes), "episodes": episodes,
            "seasons": seasons, "season_posters": {str(k): v for k, v in season_posters.items()},
            "has_nfo": bool(data), "nfo_path": nfo_path if data else "", "tmdb_id": (data or {}).get("id") or "",
            "tvdb_id": str((data or {}).get("tvdb_id") or ""), "imdb_id": (data or {}).get("imdb_id") or "",
            "genres": (data or {}).get("genres", []), "rating": (data or {}).get("vote_average", 0),
            "plot": (data or {}).get("overview", ""), "status": (data or {}).get("status", ""),
            "networks": (data or {}).get("networks", []),
            **{f"{k}_path": v or "" for k, v in art.items()}, **{f"has_{k}": bool(v) for k, v in art.items()},
            "episodes_with_nfo": sum(1 for e in episodes if e["has_nfo"])}


def scan_shows(folder: str, should_stop=lambda: False) -> list[dict]:
    out = []
    for f in sorted(os.listdir(folder) if os.path.isdir(folder) else [], key=natural_key):
        if should_stop():
            break
        p = os.path.join(folder, f)
        if os.path.isdir(p) and not f.startswith("."):
            e = show_entry(p)
            if e:
                out.append(e)
    return out


def load_shows(folders: list[str], force: bool = False) -> tuple[list[dict], bool]:
    if not force:
        cached = [media.load_cache("tv", f) for f in folders]
        if folders and all(c is not None for c in cached):
            return [s for c in cached for s in c], True
    shows = []
    for f in folders:
        found = scan_shows(f)
        media.save_cache("tv", f, found)
        shows += found
    return shows, False


def save_show_caches(folders: list[str], shows: list[dict]) -> None:
    for f in folders:
        media.save_cache("tv", f, [s for s in shows if media.under(s["path"], f)])


# ------------------------------------------------------------------------------------------------ matching
def match(episodes: list[dict], seasons: dict[int, dict]) -> dict[str, dict]:
    """{file: TMDB episode} by season and episode number, every season at once; each TMDB episode goes to one file
    (the original's AUTO-MATCH, across seasons)."""
    table = {(int(e.get("season_number", 0)), int(e.get("episode_number", 0))): e
             for s in seasons.values() for e in s.get("episodes", [])}
    out, used = {}, set()
    for ep in episodes:
        key = (int(ep.get("season") or 0), int(ep.get("episode") or 0))
        if key in table and key not in used:
            out[ep["file"]] = table[key]
            used.add(key)
    return out


def fetch_seasons(tmdb, tv_id: int, numbers) -> dict[int, dict]:
    """TMDB's seasons; one TMDB hasn't got (a folder of extras numbered like a season) is skipped, and only when
    every one fails is it an error."""
    from .scrapers import ScrapeError
    out, last = {}, None
    for n in sorted(set(numbers)):
        try:
            out[n] = tmdb.season(tv_id, n)
        except ScrapeError as e:
            last = e
    if not out and last is not None:
        raise last
    return out


# ------------------------------------------------------------------------------------------------ writing
def _download_to(url_or_path: str, target: str, fetch_image) -> None:
    from .scrapers import TMDB
    url = url_or_path if url_or_path.startswith(("http://", "https://")) else TMDB.image_url(url_or_path, "original")
    data = fetch_image(url)
    tmp = target + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, target)


def save_show(folder: str, details: dict, art: dict, season_art: dict | None = None, write_nfo: bool = True,
              fetch_image=None) -> tuple[list[str], list[str]]:
    """tvshow.nfo, the show's artwork (`art`: {kind: path or address}) and season posters (`season_art`:
    {season: path}) in the show's folder."""
    from .scrapers import ScrapeError, download
    fetch_image = fetch_image or download
    written, errors = [], []
    if write_nfo:
        p = os.path.join(folder, "tvshow.nfo")
        try:
            nfo.write(p, nfo.tvshow_nfo(details))
            written.append(p)
        except OSError as e:
            errors.append(f"tvshow.nfo: {e.strerror or e}")
    jobs = [(src, os.path.join(folder, SHOW_ART[k])) for k, src in art.items() if src and k in SHOW_ART]
    jobs += [(src, os.path.join(folder, season_poster_name(int(s)))) for s, src in (season_art or {}).items() if src]
    for src, target in jobs:
        try:
            _download_to(src, target, fetch_image)
            written.append(target)
        except (ScrapeError, OSError) as e:
            errors.append(f"{os.path.basename(target)}: {e}")
    return written, errors


def episode_details(tmdb_ep: dict, entry: dict | None = None) -> dict:
    """What an episode NFO is written from: TMDB's episode, with what the user typed (entry) on top."""
    d = dict(tmdb_ep or {})
    for k, v in (entry or {}).items():
        if v not in (None, "", []):
            d[k] = v
    return d


def save_episode(video: str, ep: dict, show: dict, write_nfo: bool = True, thumb: bool = True, prober=None,
                 fetch_image=None) -> tuple[list[str], list[str]]:
    """"<video name>.nfo" (with stream details when ffprobe is there) and "<video name>-thumb.jpg" (TMDB's still)."""
    from .scrapers import ScrapeError, download
    fetch_image = fetch_image or download
    written, errors = [], []
    base = os.path.splitext(video)[0]
    if write_nfo:
        d = dict(ep)
        info = (prober or nfo.probe)(video)
        if info:
            d["fileinfo"] = info
        try:
            nfo.write(base + ".nfo", nfo.episode_nfo(d, show))
            written.append(base + ".nfo")
        except OSError as e:
            errors.append(f"{os.path.basename(base)}.nfo: {e.strerror or e}")
    if thumb and ep.get("still_path") and not os.path.isfile(base + "-thumb.jpg"):
        try:
            _download_to(ep["still_path"], base + "-thumb.jpg", fetch_image)
            written.append(base + "-thumb.jpg")
        except (ScrapeError, OSError) as e:
            errors.append(f"{os.path.basename(base)}-thumb.jpg: {e}")
    return written, errors


def episode_rename_pairs(video: str, show_title: str, season: int, episode: int, title: str) -> list[tuple[str, str]]:
    """(old, new) for "Show - S01E02 - Title.ext" and the files named after the video (NFO, thumb, subtitles)."""
    ext = os.path.splitext(video)[1]
    new_base = os.path.splitext(media.episode_filename(show_title, season, episode, title, ext))[0]
    old_base = os.path.splitext(os.path.basename(video))[0]
    if new_base == old_base:
        return []
    folder = os.path.dirname(video)
    pairs = [(video, os.path.join(folder, new_base + ext))]
    for c in media.companions(video):
        pairs.append((c, os.path.join(folder, new_base + os.path.basename(c)[len(old_base):])))
    return pairs


def scrape_episodes(show: dict, details: dict, tmdb, rename_files: bool = False, write_nfo: bool = True,
                    thumbs: bool = True, run_rename=None, prober=None, log=lambda _t: None) -> dict:
    """Every episode of a show at once: TMDB's seasons fetched, files matched by season and episode, then (if asked)
    renamed, then each one's NFO and thumb written under its final name. `run_rename(pairs)` returns the Batch
    (rename.run, plus the window's history). Returns {"matched", "unmatched", "written", "errors", "batch"}."""
    eps = show["episodes"]
    seasons = fetch_seasons(tmdb, details["id"], [e["season"] for e in eps if e["episode"]])
    matched = match(eps, seasons)
    out = {"matched": len(matched), "unmatched": [e["file"] for e in eps if e["file"] not in matched],
           "written": [], "errors": [], "batch": None}
    where = {f: f for f in matched}
    if rename_files and run_rename is not None:
        pairs = []
        for f, ep in matched.items():
            pairs += episode_rename_pairs(f, details.get("title") or show["name"], ep["season_number"],
                                          ep["episode_number"], ep.get("name", ""))
        if pairs:
            batch = run_rename(pairs)
            out["batch"] = batch
            moved = {os.path.normcase(a): b for a, b in batch.renamed}
            where = {f: moved.get(os.path.normcase(f), f) for f in matched}
            out["errors"] += [f"{os.path.basename(o)}: {e}" for o, e in batch.errors]
    show_info = {"title": details.get("title") or show["name"], "id": details.get("id")}
    for f, ep in matched.items():
        w, errs = save_episode(where[f], ep, show_info, write_nfo, thumbs, prober)
        out["written"] += w
        out["errors"] += errs
        log(os.path.basename(where[f]))
    return out


# ------------------------------------------------------------------------------------------------ capture frame
def capture_frame(video: str, run=subprocess.run) -> str:
    """A still from somewhere between 10% and 90% of the video, as "<video name>-thumb.jpg" (the original's Capture
    Frame). Needs ffmpeg and ffprobe; raises RuntimeError with a sentence to show."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Capturing a frame needs FFmpeg (ffmpeg and ffprobe): winget install ffmpeg")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    duration = 600.0
    try:
        r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                capture_output=True, text=True, timeout=20, creationflags=flags)
        duration = float(r.stdout.strip() or 600)
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    at = random.uniform(0.1, 0.9) * duration
    target = os.path.splitext(video)[0] + "-thumb.jpg"
    tmp = os.path.join(tempfile.gettempdir(), f"pr7h_frame_{os.getpid()}.jpg")
    r = run(["ffmpeg", "-y", "-ss", f"{at:.2f}", "-i", video, "-vframes", "1", "-q:v", "2", "-vf", "scale=640:-2", tmp],
            capture_output=True, timeout=60, creationflags=flags)
    if getattr(r, "returncode", 1) != 0 or not os.path.isfile(tmp):
        raise RuntimeError("ffmpeg couldn't take a frame from this video.")
    os.replace(tmp, target)
    return target
