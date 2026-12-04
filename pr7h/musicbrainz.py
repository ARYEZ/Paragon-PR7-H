"""MusicBrainz and the Cover Art Archive (no Qt, no key needed): song and album search, an album's tracks, its front
cover, and matching an album's tracks to files. Ported from the original's MusicBrainzAPI and
MusicBrainzAlbumLookup's AUTO-MATCH. Requests go through scrapers.fetch (tests replace it) at most one a second, as
MusicBrainz asks."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse

from . import __version__, scrapers
from .scrapers import ScrapeError

MB_URL = "https://musicbrainz.org/ws/2"
CAA_URL = "https://coverartarchive.org"
USER_AGENT = f"Paragon-PR7-H/{__version__} ( https://github.com/ARYEZ/Paragon-PR7-H )"
_lock = threading.Lock()
_last = [0.0]
MIN_GAP = 1.0


def _get(path: str, **params):
    params["fmt"] = "json"
    url = f"{MB_URL}{path}?{urllib.parse.urlencode(params)}"
    with _lock:
        wait = MIN_GAP - (time.monotonic() - _last[0])
        if wait > 0 and scrapers.fetch is scrapers._http_get:
            time.sleep(wait)
        _last[0] = time.monotonic()
    try:
        data = scrapers.fetch(url) if scrapers.fetch is not scrapers._http_get else _ua_get(url)
    except urllib.error.HTTPError as e:
        if e.code == 503:
            raise ScrapeError("MusicBrainz is busy: try again in a moment.") from e
        raise ScrapeError(f"MusicBrainz answered with an error ({e.code}).") from e
    except OSError as e:
        raise ScrapeError(f"MusicBrainz couldn’t be reached ({getattr(e, 'reason', e)}).") from e
    try:
        return json.loads(data.decode("utf-8"))
    except ValueError as e:
        raise ScrapeError("MusicBrainz’s answer couldn’t be read.") from e


def _ua_get(url: str) -> bytes:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=scrapers.TIMEOUT) as r:  # noqa: S310 - fixed https service
        return r.read()


def _q(text: str) -> str:
    return re.sub(r'([+\-&|!(){}\[\]^"~*?:\\/])', r"\\\1", text)


def _artist(credit) -> str:
    return "".join(c.get("name", "") + c.get("joinphrase", "") for c in credit or []) or ""


def _artist_ids(credit) -> str:
    """The credited artists' MusicBrainz ids ("; " between them), as Picard writes MUSICBRAINZ_ARTISTID."""
    return "; ".join(c["artist"]["id"] for c in credit or [] if (c.get("artist") or {}).get("id"))


def search_recording(title: str, artist: str = "") -> list[dict]:
    q = " AND ".join(x for x in (f'recording:"{_q(title)}"' if title else "",
                                 f'artist:"{_q(artist)}"' if artist else "") if x)
    if not q:
        return []
    data = _get("/recording/", query=q, limit=10)
    out = []
    for r in data.get("recordings", []):
        rel = (r.get("releases") or [{}])[0]
        track = ""
        media = rel.get("media") or []
        if media and media[0].get("track"):
            track = str(media[0]["track"][0].get("number", ""))
        out.append({"id": r.get("id", ""), "title": r.get("title", ""), "artist": _artist(r.get("artist-credit")),
                    "album": rel.get("title", ""), "year": (rel.get("date") or "")[:4], "track": track,
                    "score": int(r.get("score", 0) or 0), "release_id": rel.get("id", "")})
    return out


def search_release(album: str, artist: str = "") -> list[dict]:
    q = " AND ".join(x for x in (f'release:"{_q(album)}"' if album else "",
                                 f'artist:"{_q(artist)}"' if artist else "") if x)
    if not q:
        return []
    data = _get("/release/", query=q, limit=15)
    return [{"id": r.get("id", ""), "album": r.get("title", ""), "artist": _artist(r.get("artist-credit")),
             "year": (r.get("date") or "")[:4], "tracks": int(r.get("track-count", 0) or 0),
             "country": r.get("country", ""), "score": int(r.get("score", 0) or 0)}
            for r in data.get("releases", [])]


def release_tracks(release_id: str) -> list[dict]:
    data = _get(f"/release/{release_id}", inc="recordings+artist-credits+release-groups")
    album, year = data.get("title", ""), (data.get("date") or "")[:4]
    album_artist = _artist(data.get("artist-credit"))
    album_artist_ids = _artist_ids(data.get("artist-credit"))
    ids = {"musicbrainz_albumid": data.get("id", release_id),
           "musicbrainz_releasegroupid": (data.get("release-group") or {}).get("id", ""),
           "musicbrainz_albumartistid": album_artist_ids}
    media = data.get("media", [])
    out = []
    for disc_no, m in enumerate(media, 1):
        for t in m.get("tracks", []):
            ms = t.get("length") or (t.get("recording") or {}).get("length") or 0
            out.append({"track": str(t.get("number", t.get("position", ""))), "title": t.get("title", ""),
                        "artist": _artist(t.get("artist-credit")) or album_artist, "albumartist": album_artist,
                        "album": album, "year": year, "discnumber": str(disc_no) if len(media) > 1 else "",
                        "duration": int(ms) // 1000,
                        "ids": {**ids, "musicbrainz_releasetrackid": t.get("id", ""),
                                "musicbrainz_trackid": (t.get("recording") or {}).get("id", ""),
                                "musicbrainz_artistid": _artist_ids(t.get("artist-credit")) or album_artist_ids}})
    return out


def cover(release_id: str) -> bytes | None:
    """The release's front cover (500 px) from the Cover Art Archive; None when it has none."""
    try:
        return scrapers.fetch(f"{CAA_URL}/release/{release_id}/front-500")
    except (OSError, urllib.error.HTTPError):
        return None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", (text or "").lower()) if len(w) > 1}


def auto_match(tracks: list[dict], files: list[str], file_tags: dict[str, dict]) -> dict[int, int]:
    """{track index: file index}: the original's scoring (track number in the tags +50, in the name +30, shared title
    words +10 each, the title in the name +40; above 20 counts), then what's left paired in order."""
    used, out = set(), {}
    for ti, t in enumerate(tracks):
        num = re.sub(r"\D", "", t["track"]) or str(ti + 1)
        best, best_score = None, 20
        for fi, f in enumerate(files):
            if fi in used:
                continue
            tags_ = file_tags.get(f, {})
            name = os.path.splitext(os.path.basename(f))[0].lower()
            score = 0
            if (tags_.get("track") or tags_.get("tracknumber", "")).split("/")[0].lstrip("0") == num.lstrip("0"):
                score += 50
            if re.search(rf"(?<!\d)0*{re.escape(num.lstrip('0') or '0')}(?!\d)", name) or \
                    f"track{num}" in name.replace(" ", ""):
                score += 30
            score += 10 * len(_words(t["title"]) & _words(tags_.get("title", "")))
            squash = re.sub(r"[\s\-_]", "", name)
            if t["title"] and re.sub(r"\s", "", t["title"].lower()) in squash:
                score += 40
            if score > best_score:
                best, best_score = fi, score
        if best is not None:
            out[ti] = best
            used.add(best)
    left_t = [i for i in range(len(tracks)) if i not in out]
    left_f = [i for i in range(len(files)) if i not in used]
    for ti, fi in zip(left_t, left_f):
        out[ti] = fi
    return out


def tags_for(track: dict) -> dict:
    """What a matched file gets: the track's title, number, artist, the album's artist, album, year, disc, and the
    MusicBrainz ids in Picard's fields (so Picard, Plex, Kodi and Lidarr match the album without guessing)."""
    t = {"title": track["title"], "tracknumber": track["track"], "artist": track["artist"],
         "albumartist": track.get("albumartist") or track["artist"], "album": track["album"], "date": track["year"]}
    if track.get("discnumber"):
        t["discnumber"] = track["discnumber"]
    t.update({k: v for k, v in (track.get("ids") or {}).items() if v})
    return t
