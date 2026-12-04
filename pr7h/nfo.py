"""Kodi NFO files (no Qt): writing movie.nfo / tvshow.nfo / episode NFOs, reading them back, finding a video's NFO
and artwork, and stream details from ffprobe. Ported from the original Paragon Publisher's NFOGenerator and
NFOParser: the XML written is the same, line for line (Kodi, Jellyfin, Emby and MediaElch read it), so a library
scraped with the original stays consistent.

Additions: fields the editor can set (writer, countries, tags, set) are written when they have a value; reading is
tolerant of NFOs written by other programs (attributes, CDATA, any order)."""

from __future__ import annotations

import html
import json
import os
import re
import subprocess

from .scrapers import TMDB

VIDEO_EXTS = (".mkv", ".mp4", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".ts", ".m2ts", ".webm", ".mpg", ".mpeg")


def esc(text) -> str:
    if text is None or text == "":
        return ""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
            .replace("'", "&apos;"))


def _actors(nfo: list, actors: list, role_key: str = "character"):
    for a in actors or []:
        if isinstance(a, str):
            if a:
                nfo += ["  <actor>", f"    <name>{esc(a)}</name>", "    <role>Guest Star</role>", "  </actor>"]
            continue
        nfo.append("  <actor>")
        nfo.append(f'    <name>{esc(a.get("name", ""))}</name>')
        nfo.append(f'    <role>{esc(a.get(role_key) or a.get("role", ""))}</role>')
        if a.get("profile_path"):
            nfo.append(f'    <thumb>{TMDB.image_url(a["profile_path"], "w185")}</thumb>')
        elif a.get("thumb"):
            nfo.append(f'    <thumb>{esc(a["thumb"])}</thumb>')
        nfo.append("  </actor>")


def streamdetails(fileinfo: dict) -> list[str]:
    lines = ["  <fileinfo>", "    <streamdetails>"]
    video = fileinfo.get("video") or {}
    if video:
        lines += ["      <video>", f'        <codec>{video.get("codec", "")}</codec>',
                  f'        <aspect>{video.get("aspect", "")}</aspect>', f'        <width>{video.get("width", 0)}</width>',
                  f'        <height>{video.get("height", 0)}</height>',
                  f'        <durationinseconds>{video.get("duration", 0)}</durationinseconds>', "      </video>"]
    for a in fileinfo.get("audio", []):
        lines += ["      <audio>", f'        <codec>{a.get("codec", "")}</codec>',
                  f'        <language>{a.get("language", "")}</language>',
                  f'        <channels>{a.get("channels", 2)}</channels>', "      </audio>"]
    for s in fileinfo.get("subtitles", []):
        lines += ["      <subtitle>", f'        <language>{s.get("language", "")}</language>', "      </subtitle>"]
    lines += ["    </streamdetails>", "  </fileinfo>"]
    return lines


# ----------------------------------------------------------------------------------------------- writing
def movie_nfo(m: dict) -> str:
    nfo = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<movie>",
           f'  <title>{esc(m.get("title", ""))}</title>',
           f'  <originaltitle>{esc(m.get("original_title", ""))}</originaltitle>',
           f'  <sorttitle>{esc(m.get("sort_title") or m.get("title", ""))}</sorttitle>',
           f'  <year>{m.get("year", "")}</year>', f'  <releasedate>{m.get("release_date", "")}</releasedate>',
           f'  <runtime>{m.get("runtime", 0)}</runtime>', f'  <plot>{esc(m.get("overview", ""))}</plot>',
           f'  <tagline>{esc(m.get("tagline", ""))}</tagline>', f'  <mpaa>{esc(m.get("certification", ""))}</mpaa>',
           f'  <rating>{m.get("vote_average", 0)}</rating>', f'  <votes>{m.get("vote_count", 0)}</votes>']
    nfo += [f"  <genre>{esc(g)}</genre>" for g in m.get("genres", [])]
    if m.get("director"):
        nfo.append(f'  <director>{esc(m["director"])}</director>')
    for w in m.get("writers") or ([m["writer"]] if m.get("writer") else []):
        nfo.append(f"  <credits>{esc(w)}</credits>")
    _actors(nfo, m.get("cast") or m.get("actors") or [])
    if m.get("imdb_id"):
        nfo.append(f'  <imdbid>{m["imdb_id"]}</imdbid>')
    nfo.append(f'  <tmdbid>{m.get("id", "")}</tmdbid>')
    if m.get("id"):
        nfo.append(f'  <uniqueid type="tmdb" default="true">{m["id"]}</uniqueid>')
    if m.get("imdb_id"):
        nfo.append(f'  <uniqueid type="imdb">{m["imdb_id"]}</uniqueid>')
    if m.get("poster_path"):
        nfo.append(f'  <thumb aspect="poster">{TMDB.image_url(m["poster_path"], "original")}</thumb>')
    if m.get("backdrop_path"):
        nfo += ["  <fanart>", f'    <thumb>{TMDB.image_url(m["backdrop_path"], "original")}</thumb>', "  </fanart>"]
    nfo += [f"  <studio>{esc(s)}</studio>" for s in m.get("production_companies", [])]
    nfo += [f"  <country>{esc(c)}</country>" for c in m.get("countries", []) if c]
    nfo += [f"  <tag>{esc(t)}</tag>" for t in m.get("tags", []) if t]
    if m.get("trailer"):
        nfo.append(f'  <trailer>{esc(m["trailer"])}</trailer>')
    if m.get("set_name"):
        nfo += ["  <set>", f'    <name>{esc(m["set_name"])}</name>', "  </set>"]
    if m.get("fileinfo"):
        nfo += streamdetails(m["fileinfo"])
    nfo.append("</movie>")
    return "\n".join(nfo)


def tvshow_nfo(s: dict) -> str:
    nfo = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<tvshow>",
           f'  <title>{esc(s.get("title", ""))}</title>',
           f'  <originaltitle>{esc(s.get("original_title", ""))}</originaltitle>',
           f'  <sorttitle>{esc(s.get("sort_title") or s.get("title", ""))}</sorttitle>',
           f'  <year>{s.get("year", "")}</year>', f'  <premiered>{s.get("first_air_date", "")}</premiered>',
           f'  <status>{esc(s.get("status", ""))}</status>', f'  <plot>{esc(s.get("overview", ""))}</plot>',
           f'  <tagline>{esc(s.get("tagline", ""))}</tagline>', f'  <mpaa>{esc(s.get("certification", ""))}</mpaa>',
           f'  <rating>{s.get("vote_average", 0)}</rating>', f'  <votes>{s.get("vote_count", 0)}</votes>']
    nfo += [f"  <genre>{esc(g)}</genre>" for g in s.get("genres", [])]
    nfo += [f"  <credits>{esc(c)}</credits>" for c in s.get("creators", [])]
    _actors(nfo, s.get("cast") or s.get("actors") or [])
    if s.get("imdb_id"):
        nfo.append(f'  <imdbid>{s["imdb_id"]}</imdbid>')
    if s.get("tvdb_id"):
        nfo.append(f'  <tvdbid>{s["tvdb_id"]}</tvdbid>')
    nfo.append(f'  <tmdbid>{s.get("id", "")}</tmdbid>')
    if s.get("id"):
        nfo.append(f'  <uniqueid type="tmdb" default="true">{s["id"]}</uniqueid>')
    if s.get("imdb_id"):
        nfo.append(f'  <uniqueid type="imdb">{s["imdb_id"]}</uniqueid>')
    if s.get("tvdb_id"):
        nfo.append(f'  <uniqueid type="tvdb">{s["tvdb_id"]}</uniqueid>')
    if s.get("id"):
        nfo += ["  <episodeguide>", f'    {{"tmdb": "{s["id"]}"}}', "  </episodeguide>"]
    if s.get("poster_path"):
        nfo.append(f'  <thumb aspect="poster">{TMDB.image_url(s["poster_path"], "original")}</thumb>')
    if s.get("backdrop_path"):
        nfo += ["  <fanart>", f'    <thumb>{TMDB.image_url(s["backdrop_path"], "original")}</thumb>', "  </fanart>"]
    nfo += [f"  <studio>{esc(n)}</studio>" for n in s.get("networks", [])]
    nfo += [f'  <season>{s.get("number_of_seasons", 0)}</season>', f'  <episode>{s.get("number_of_episodes", 0)}</episode>']
    nfo.append("</tvshow>")
    return "\n".join(nfo)


def episode_nfo(e: dict, show: dict) -> str:
    nfo = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<episodedetails>",
           f'  <title>{esc(e.get("name", ""))}</title>', f'  <showtitle>{esc(show.get("title", ""))}</showtitle>',
           f'  <season>{e.get("season_number", 0)}</season>', f'  <episode>{e.get("episode_number", 0)}</episode>',
           f'  <plot>{esc(e.get("overview", ""))}</plot>', f'  <aired>{e.get("air_date", "")}</aired>',
           f'  <runtime>{e.get("runtime", 0)}</runtime>', f'  <rating>{e.get("vote_average", 0)}</rating>']
    if e.get("vote_count"):
        nfo.append(f'  <votes>{e.get("vote_count", 0)}</votes>')
    if e.get("userrating"):
        nfo.append(f'  <userrating>{e.get("userrating", 0)}</userrating>')
    nfo += [f"  <director>{esc(d)}</director>" for d in e.get("directors", []) if d]
    nfo += [f"  <credits>{esc(w)}</credits>" for w in e.get("writers", []) if w]
    _actors(nfo, e.get("guest_stars", []))
    tmdb_id = e.get("tmdb_id") or e.get("id")
    if tmdb_id:
        nfo.append(f'  <uniqueid type="tmdb" default="true">{tmdb_id}</uniqueid>')
    if e.get("imdb_id"):
        nfo.append(f'  <uniqueid type="imdb">{e["imdb_id"]}</uniqueid>')
    if e.get("tvdb_id"):
        nfo.append(f'  <uniqueid type="tvdb">{e["tvdb_id"]}</uniqueid>')
    if e.get("still_path"):
        nfo.append(f'  <thumb>{TMDB.image_url(e["still_path"], "original")}</thumb>')
    if e.get("fileinfo"):
        nfo += streamdetails(e["fileinfo"])
    nfo.append("</episodedetails>")
    return "\n".join(nfo)


def write(path: str, text: str) -> None:
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    os.replace(tmp, path)


# ----------------------------------------------------------------------------------------------- reading
def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _value(content: str, tag: str) -> str:
    m = re.search(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", content, re.S | re.I)
    return _clean(m.group(1)) if m else ""


def _values(content: str, tag: str) -> list[str]:
    return [v for v in (_clean(x) for x in re.findall(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", content, re.S | re.I)) if v]


def _clean(raw: str) -> str:
    raw = re.sub(r"^\s*<!\[CDATA\[(.*)\]\]>\s*$", r"\1", raw, flags=re.S)
    return html.unescape(raw).strip()


def _uniqueid(content: str, kind: str) -> str:
    m = re.search(rf"<uniqueid[^>]*type=[\"']{kind}[\"'][^>]*>(.*?)</uniqueid>", content, re.I | re.S)
    return _clean(m.group(1)) if m else ""


def _actor_list(content: str) -> list[dict]:
    out = []
    for block in re.findall(r"<actor>(.*?)</actor>", content, re.S | re.I):
        name = _value(block, "name")
        if name:
            out.append({"name": name, "role": _value(block, "role"), "thumb": _value(block, "thumb")})
    return out


def _num(v, kind=int, default=0):
    try:
        return kind(str(v).strip()) if str(v).strip() else default
    except ValueError:
        return default


def _fileinfo(content: str) -> dict:
    sd = re.search(r"<streamdetails>(.*?)</streamdetails>", content, re.S | re.I)
    if not sd:
        return {}
    body = sd.group(1)
    v = re.search(r"<video>(.*?)</video>", body, re.S | re.I)
    info = {"video": {}, "audio": [], "subtitles": []}
    if v:
        info["video"] = {"codec": _value(v.group(1), "codec"), "aspect": _value(v.group(1), "aspect"),
                         "width": _num(_value(v.group(1), "width")), "height": _num(_value(v.group(1), "height")),
                         "duration": _num(_value(v.group(1), "durationinseconds"))}
    for a in re.findall(r"<audio>(.*?)</audio>", body, re.S | re.I):
        info["audio"].append({"codec": _value(a, "codec"), "language": _value(a, "language"),
                              "channels": _num(_value(a, "channels"), default=2)})
    for s in re.findall(r"<subtitle>(.*?)</subtitle>", body, re.S | re.I):
        info["subtitles"].append({"language": _value(s, "language")})
    return info


def _strip_nested(content: str) -> str:
    """The NFO without its actor, set, fanart and stream blocks, so a top-level <name> or <thumb> isn't read from
    inside them."""
    for tag in ("actor", "set", "fanart", "fileinfo", "ratings"):
        content = re.sub(rf"<{tag}(?:\s[^>]*)?>.*?</{tag}>", "", content, flags=re.S | re.I)
    return content


def parse_movie(path: str) -> dict | None:
    content = _read(path)
    if "<movie" not in content.lower():
        return None
    top = _strip_nested(content)
    s = re.search(r"<set>(.*?)</set>", content, re.S | re.I)
    set_name = (_value(s.group(1), "name") if s else "") or _value(top, "set") or _value(top, "collectionsname")
    tmdb = _uniqueid(content, "tmdb") or _value(top, "tmdbid")
    imdb = _uniqueid(content, "imdb") or _value(top, "imdbid") or _value(top, "id")
    m = {"title": _value(top, "title"), "original_title": _value(top, "originaltitle"),
         "sort_title": _value(top, "sorttitle"), "year": _value(top, "year"),
         "release_date": _value(top, "releasedate") or _value(top, "premiered"),
         "runtime": _num(_value(top, "runtime")), "overview": _value(top, "plot"), "tagline": _value(top, "tagline"),
         "certification": _value(top, "mpaa") or _value(top, "certification"),
         "vote_average": _num(_value(top, "rating"), float, 0.0), "vote_count": _num(_value(top, "votes")),
         "genres": _values(top, "genre"), "director": _value(top, "director"),
         "writers": _values(top, "credits") or _values(top, "writer"),
         "production_companies": _values(top, "studio"), "countries": _values(top, "country"),
         "tags": _values(top, "tag"), "trailer": _value(top, "trailer"), "actors": _actor_list(content), "set_name": set_name,
         "id": _num(tmdb) or "", "imdb_id": imdb if imdb.startswith("tt") else "", "fileinfo": _fileinfo(content)}
    m["writer"] = m["writers"][0] if m["writers"] else ""
    m["studio"] = m["production_companies"][0] if m["production_companies"] else ""
    m["cast"] = [{"name": a["name"], "character": a["role"], "thumb": a["thumb"]} for a in m["actors"]]
    return m


def parse_tvshow(path: str) -> dict | None:
    content = _read(path)
    if "<tvshow" not in content.lower():
        return None
    top = _strip_nested(content)
    tmdb = _uniqueid(content, "tmdb") or _value(top, "tmdbid")
    eg = _value(top, "episodeguide")
    if not tmdb and eg:
        try:
            tmdb = str(json.loads(eg).get("tmdb", ""))
        except (ValueError, AttributeError):
            pass
    return {"title": _value(top, "title"), "original_title": _value(top, "originaltitle"),
            "sort_title": _value(top, "sorttitle"), "tagline": _value(top, "tagline"), "year": _value(top, "year"),
            "first_air_date": _value(top, "premiered"), "premiered": _value(top, "premiered"),
            "overview": _value(top, "plot"), "certification": _value(top, "mpaa"),
            "vote_average": _num(_value(top, "rating"), float, 0.0), "vote_count": _num(_value(top, "votes")),
            "genres": _values(top, "genre"), "creators": _values(top, "credits"), "networks": _values(top, "studio"),
            "studio": _value(top, "studio"), "status": _value(top, "status"), "actors": _actor_list(content),
            "id": _num(tmdb) or "", "tvdb_id": _uniqueid(content, "tvdb") or _value(top, "tvdbid"),
            "imdb_id": _uniqueid(content, "imdb") or _value(top, "imdbid"),
            "number_of_seasons": _num(_value(top, "season")), "number_of_episodes": _num(_value(top, "episode"))}


def parse_episode(path: str) -> dict | None:
    content = _read(path)
    if "<episodedetails" not in content.lower():
        return None
    top = _strip_nested(content)
    return {"name": _value(top, "title"), "title": _value(top, "title"), "showtitle": _value(top, "showtitle"),
            "season_number": _num(_value(top, "season")), "episode_number": _num(_value(top, "episode")),
            "season": _num(_value(top, "season")), "episode": _num(_value(top, "episode")),
            "overview": _value(top, "plot"), "plot": _value(top, "plot"), "air_date": _value(top, "aired"),
            "aired": _value(top, "aired"), "runtime": _num(_value(top, "runtime")),
            "vote_average": _num(_value(top, "rating"), float, 0.0), "vote_count": _num(_value(top, "votes")),
            "userrating": _num(_value(top, "userrating"), float, 0.0), "directors": _values(top, "director"),
            "writers": _values(top, "credits") or _values(top, "writer"),
            "guest_stars": [{"name": a["name"], "character": a["role"], "thumb": a["thumb"]} for a in _actor_list(content)],
            "id": _num(_uniqueid(content, "tmdb")) or None, "fileinfo": _fileinfo(content)}


# ----------------------------------------------------------------------------------------------- finding
def find_movie_nfo(video: str) -> str | None:
    folder, base = os.path.dirname(video), os.path.splitext(os.path.basename(video))[0]
    for name in (f"{base}.nfo", "movie.nfo"):
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return p
    try:
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith(".nfo") and "<movie" in _read(os.path.join(folder, f)).lower():
                return os.path.join(folder, f)
    except OSError:
        pass
    return None


def find_tvshow_nfo(episode_or_folder: str) -> str | None:
    folder = episode_or_folder if os.path.isdir(episode_or_folder) else os.path.dirname(episode_or_folder)
    for f in (folder, os.path.dirname(folder)):
        p = os.path.join(f, "tvshow.nfo")
        if os.path.isfile(p):
            return p
    return None


def find_episode_nfo(video: str) -> str | None:
    p = os.path.splitext(video)[0] + ".nfo"
    return p if os.path.isfile(p) else None


MOVIE_ART = {
    "poster": ["{b}-poster.jpg", "{b}-poster.png", "poster.jpg", "poster.png", "{b}.jpg", "{b}.png", "folder.jpg",
               "folder.png", "cover.jpg", "cover.png", "movie-poster.jpg", "movie-poster.png"],
    "fanart": ["{b}-fanart.jpg", "{b}-fanart.png", "fanart.jpg", "fanart.png", "backdrop.jpg", "backdrop.png",
               "{b}-backdrop.jpg", "background.jpg", "background.png", "art.jpg", "art.png"],
    "landscape": ["{b}-landscape.jpg", "{b}-landscape.png", "landscape.jpg", "landscape.png", "thumb.jpg", "thumb.png",
                  "{b}-thumb.jpg", "{b}-thumb.png", "moviethumb.jpg", "moviethumb.png"],
    "logo": ["{b}-logo.png", "{b}-logo.jpg", "logo.png", "logo.jpg", "clearlogo.png", "clearlogo.jpg",
             "{b}-clearlogo.png", "hdmovielogo.png"],
    "banner": ["{b}-banner.jpg", "{b}-banner.png", "banner.jpg", "banner.png"],
    "disc": ["{b}-disc.png", "{b}-disc.jpg", "disc.png", "disc.jpg", "discart.png", "discart.jpg", "cdart.png"],
    "clearart": ["{b}-clearart.png", "clearart.png"],
}
TV_ART = {
    "poster": ["poster.jpg", "poster.png", "show-poster.jpg", "folder.jpg", "cover.jpg"],
    "fanart": ["fanart.jpg", "fanart.png", "backdrop.jpg", "background.jpg"],
    "landscape": ["landscape.jpg", "landscape.png", "thumb.jpg"],
    "logo": ["logo.png", "clearlogo.png"],
    "banner": ["banner.jpg", "banner.png"],
    "clearart": ["clearart.png"],
    "characterart": ["characterart.png"],
}


def _lookup(folder: str, patterns: dict, base: str = "") -> dict:
    out = {k: None for k in patterns}
    try:
        files = {f.lower(): f for f in os.listdir(folder)}
    except OSError:
        return out
    for kind, names in patterns.items():
        for n in names:
            real = files.get(n.format(b=base).lower())
            if real:
                out[kind] = os.path.join(folder, real)
                break
    return out


def find_movie_artwork(video: str) -> dict:
    """Existing artwork beside a movie (the original's names, case-insensitively)."""
    return _lookup(os.path.dirname(video) or ".", MOVIE_ART, os.path.splitext(os.path.basename(video))[0])


def find_tvshow_artwork(show_folder: str) -> dict:
    return _lookup(show_folder, TV_ART)


# ----------------------------------------------------------------------------------------------- stream details
def probe(video: str, run=subprocess.run) -> dict | None:
    """Stream details from ffprobe (if it's installed: it isn't part of PR7-H), shaped for <streamdetails>."""
    if not video or not os.path.isfile(video):
        return None
    try:
        r = run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", video],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            return None
        data = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    info = {"video": {}, "audio": [], "subtitles": []}
    for st in data.get("streams", []):
        kind = st.get("codec_type")
        if kind == "video" and not info["video"]:
            w, h = st.get("width", 0) or 0, st.get("height", 0) or 0
            info["video"] = {"codec": (st.get("codec_name") or "").upper(), "aspect": str(round(w / h, 3)) if h else "",
                             "width": w, "height": h, "duration": 0}
        elif kind == "audio":
            info["audio"].append({"codec": (st.get("codec_name") or "").upper(),
                                  "language": (st.get("tags") or {}).get("language", "und"),
                                  "channels": st.get("channels", 2)})
        elif kind == "subtitle":
            info["subtitles"].append({"language": (st.get("tags") or {}).get("language", "und")})
    try:
        dur = float((data.get("format") or {}).get("duration") or 0)
        if dur and info["video"]:
            info["video"]["duration"] = int(dur)
    except (TypeError, ValueError):
        pass
    return info if info["video"] else None


def scan_movie_nfos(folder: str) -> dict:
    """Movie NFOs under `folder` missing stream details or a tagline (the original's library maintenance)."""
    out = {"streams": [], "taglines": []}
    for root, _dirs, files in os.walk(folder):
        for fn in files:
            if not fn.lower().endswith(".nfo"):
                continue
            path = os.path.join(root, fn)
            content = _read(path)
            if "<movie" not in content.lower():
                continue
            if "<streamdetails>" not in content.lower():
                out["streams"].append(path)
            m = re.search(r"<tagline>(.*?)</tagline>", content, re.S | re.I)
            if not (m and m.group(1).strip()):
                out["taglines"].append(path)
    return out


def _movie_video(nfo_path: str) -> str | None:
    folder, base = os.path.dirname(nfo_path), os.path.splitext(os.path.basename(nfo_path))[0]
    for ext in VIDEO_EXTS:
        if os.path.isfile(os.path.join(folder, base + ext)):
            return os.path.join(folder, base + ext)
    try:
        vids = sorted(f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in VIDEO_EXTS)
    except OSError:
        vids = []
    return os.path.join(folder, vids[0]) if vids else None


def fix_movie_nfos(folder: str, tmdb: TMDB | None, streams: bool = True, taglines: bool = True, log=print,
                   prober=probe) -> dict:
    """Fill in missing stream details (ffprobe) and taglines (TMDB, by the NFO's tmdbid), editing the NFO in place
    (the rest of it is kept as it is)."""
    scan = scan_movie_nfos(folder)
    done = {"streams": [], "taglines": [], "skipped": []}
    if streams:
        for path in scan["streams"]:
            video = _movie_video(path)
            info = prober(video) if video else None
            if not info:
                done["skipped"].append((path, "no video file" if not video else "ffprobe isn't installed or failed"))
                continue
            content = _read(path)
            i = content.lower().rfind("</movie>")
            if i < 0:
                continue
            write(path, (content[:i] + "\n".join(streamdetails(info)) + "\n" + content[i:]).rstrip("\n"))
            done["streams"].append(path)
            log(f"Stream details added: {os.path.basename(path)}")
    if taglines and tmdb is not None:
        for path in scan["taglines"]:
            content = _read(path)
            m = re.search(r"<tmdbid>(\d+)</tmdbid>", content, re.I) or \
                re.search(r"<uniqueid[^>]*tmdb[^>]*>(\d+)</uniqueid>", content, re.I)
            if not m:
                done["skipped"].append((path, "no TMDB id"))
                continue
            try:
                tagline = (tmdb.movie(int(m.group(1))).get("tagline") or "").strip()
            except Exception as e:  # noqa: BLE001 - reported, the others carry on
                done["skipped"].append((path, str(e)))
                continue
            if not tagline:
                done["skipped"].append((path, "TMDB has no tagline"))
                continue
            repl = f"<tagline>{esc(tagline)}</tagline>"
            if re.search(r"<tagline\s*/>|<tagline>\s*</tagline>", content, re.I):
                content = re.sub(r"<tagline\s*/>|<tagline>\s*</tagline>", lambda _m: repl, content, count=1, flags=re.I)
            elif "</plot>" in content:
                content = content.replace("</plot>", "</plot>\n  " + repl, 1)
            else:
                i = content.lower().rfind("</movie>")
                content = content[:i] + "  " + repl + "\n" + content[i:]
            write(path, content.rstrip("\n"))
            done["taglines"].append(path)
            log(f"Tagline added: {os.path.basename(path)}")
    return done
