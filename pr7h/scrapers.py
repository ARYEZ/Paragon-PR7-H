"""The online sources (no Qt): TMDB (movies and TV: details, seasons, episodes, images) and Fanart.tv (logos,
clearart, thumbs, banners, disc art). Ported from the original Paragon Publisher's TMDBAPI and FanartTVAPI: the same
requests and the same result dictionaries, so the NFOs come out the same.

Differences from the original: the keys are the user's own (settings / Credential Manager, `keys.py`), a request that
fails raises ScrapeError with a sentence the window shows (the original printed to a console nobody saw), and every
request goes through `fetch`, which tests replace with recorded answers (they never go online)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

TMDB_URL = "https://api.themoviedb.org/3"
TMDB_IMAGES = "https://image.tmdb.org/t/p"
FANART_URL = "https://webservice.fanart.tv/v3"
USER_AGENT = "Paragon-PR7-H"
TIMEOUT = 15


class ScrapeError(Exception):
    """Shown to the user as it is."""


def _http_get(url: str, timeout: float = TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https services
        return r.read()


fetch: Callable[[str], bytes] = _http_get      # tests replace this


def _get_json(url: str, service: str, not_found_ok: bool = False):
    try:
        data = fetch(url)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ScrapeError(f"{service} refused the API key. Check it in Settings.") from e
        if e.code == 404 and not_found_ok:
            return None
        if e.code == 429:
            raise ScrapeError(f"{service} is asking for fewer requests: try again in a moment.") from e
        raise ScrapeError(f"{service} answered with an error ({e.code}).") from e
    except OSError as e:
        raise ScrapeError(f"{service} couldn’t be reached ({getattr(e, 'reason', e)}).") from e
    try:
        return json.loads(data.decode("utf-8"))
    except ValueError as e:
        raise ScrapeError(f"{service}’s answer couldn’t be read.") from e


def download(url: str) -> bytes:
    """An image's bytes (TMDB or Fanart.tv)."""
    if not url:
        raise ScrapeError("No image address.")
    try:
        return fetch(url)
    except OSError as e:
        raise ScrapeError(f"The image couldn’t be downloaded ({getattr(e, 'reason', e)}).") from e


def _short(text: str, n: int = 200) -> str:
    text = text or ""
    return text[:n] + "..." if len(text) > n else text


def _images(data: dict | None) -> dict:
    out = {"posters": [], "backdrops": [], "logos": []}
    for kind in out:
        for img in (data or {}).get(kind, []):
            out[kind].append({"path": img.get("file_path", ""), "width": img.get("width", 0),
                              "height": img.get("height", 0), "language": img.get("iso_639_1", ""),
                              "vote_average": img.get("vote_average", 0)})
    return out


class TMDB:
    """themoviedb.org, version 3, with the user's API key."""

    def __init__(self, key: str):
        self.key = (key or "").strip()

    def _get(self, path: str, **params):
        if not self.key:
            raise ScrapeError("TMDB needs an API key: add yours in Settings (it's free at themoviedb.org).")
        params["api_key"] = self.key
        return _get_json(f"{TMDB_URL}{path}?{urllib.parse.urlencode(params)}", "TMDB")

    @staticmethod
    def image_url(path: str, size: str = "w500") -> str:
        return f"{TMDB_IMAGES}/{size}{path}" if path else ""

    # ------------------------------------------------------------------ search
    def search_movie(self, query: str, year: str | None = None) -> list[dict]:
        params = {"query": query, "include_adult": "false"}
        if year:
            params["year"] = year
        data = self._get("/search/movie", **params) or {}
        return [{"id": m.get("id", 0), "title": m.get("title", ""), "original_title": m.get("original_title", ""),
                 "year": (m.get("release_date") or "")[:4], "overview": _short(m.get("overview", "")),
                 "poster_path": m.get("poster_path") or "", "backdrop_path": m.get("backdrop_path") or "",
                 "vote_average": m.get("vote_average", 0), "popularity": m.get("popularity", 0), "type": "movie"}
                for m in data.get("results", [])[:15]]

    def search_tv(self, query: str, year: str | None = None) -> list[dict]:
        params = {"query": query, "include_adult": "false"}
        if year:
            params["first_air_date_year"] = year
        data = self._get("/search/tv", **params) or {}
        return [{"id": s.get("id", 0), "title": s.get("name", ""), "original_title": s.get("original_name", ""),
                 "year": (s.get("first_air_date") or "")[:4], "overview": _short(s.get("overview", "")),
                 "poster_path": s.get("poster_path") or "", "backdrop_path": s.get("backdrop_path") or "",
                 "vote_average": s.get("vote_average", 0), "popularity": s.get("popularity", 0), "type": "tv"}
                for s in data.get("results", [])[:15]]

    # ------------------------------------------------------------------ movies
    def movie(self, movie_id: int) -> dict:
        data = self._get(f"/movie/{movie_id}", append_to_response="credits,images,release_dates",
                         include_image_language="en,null") or {}
        credits = data.get("credits") or {}
        director = next((c.get("name", "") for c in credits.get("crew", []) if c.get("job") == "Director"), "")
        writers = []
        for c in credits.get("crew", []):
            if c.get("department") == "Writing" and c.get("name") and c["name"] not in writers:
                writers.append(c["name"])
        cast = [{"name": a.get("name", ""), "character": a.get("character", ""),
                 "profile_path": a.get("profile_path") or ""} for a in credits.get("cast", [])[:10]]
        certification = ""
        for country in (data.get("release_dates") or {}).get("results", []):
            if country.get("iso_3166_1") == "US":
                certification = next((r["certification"] for r in country.get("release_dates", [])
                                      if r.get("certification")), "")
                break
        images = data.get("images") or {}
        logos = images.get("logos", [])
        logo = next((l.get("file_path", "") for l in logos if l.get("iso_639_1") == "en"), "")
        logo = logo or (logos[0].get("file_path", "") if logos else "")
        backdrops = [b.get("file_path", "") for b in images.get("backdrops", [])]
        landscape = next((b.get("file_path", "") for b in images.get("backdrops", []) if b.get("iso_639_1") == "en"),
                         "") or (backdrops[0] if backdrops else "")
        collection = data.get("belongs_to_collection") or {}
        return {"id": data.get("id", 0), "title": data.get("title", ""),
                "original_title": data.get("original_title", ""), "tagline": data.get("tagline", ""),
                "year": (data.get("release_date") or "")[:4], "release_date": data.get("release_date", ""),
                "runtime": data.get("runtime") or 0, "overview": data.get("overview", ""),
                "genres": [g["name"] for g in data.get("genres", [])], "director": director, "writers": writers,
                "cast": cast, "certification": certification, "vote_average": data.get("vote_average", 0),
                "vote_count": data.get("vote_count", 0), "poster_path": data.get("poster_path") or "",
                "backdrop_path": data.get("backdrop_path") or "", "logo_path": logo, "landscape_path": landscape,
                "backdrops": backdrops[:5], "imdb_id": data.get("imdb_id") or "", "budget": data.get("budget", 0),
                "revenue": data.get("revenue", 0),
                "production_companies": [c["name"] for c in data.get("production_companies", [])],
                "countries": [c.get("name", "") for c in data.get("production_countries", [])],
                "set_name": collection.get("name", ""), "type": "movie"}

    def movie_images(self, movie_id: int) -> dict:
        return _images(self._get(f"/movie/{movie_id}/images", include_image_language="en,null"))

    # ------------------------------------------------------------------ TV
    def tv(self, tv_id: int) -> dict:
        data = self._get(f"/tv/{tv_id}", append_to_response="credits,images,content_ratings,external_ids") or {}
        cast = [{"name": a.get("name", ""), "character": a.get("character", ""),
                 "profile_path": a.get("profile_path") or ""} for a in (data.get("credits") or {}).get("cast", [])[:10]]
        certification = next((r.get("rating", "") for r in (data.get("content_ratings") or {}).get("results", [])
                              if r.get("iso_3166_1") == "US"), "")
        seasons = [{"season_number": s.get("season_number", 0), "episode_count": s.get("episode_count", 0),
                    "name": s.get("name", ""), "air_date": s.get("air_date") or "",
                    "poster_path": s.get("poster_path") or ""}
                   for s in data.get("seasons", []) if s.get("season_number", 0) > 0]
        ext = data.get("external_ids") or {}
        images = data.get("images") or {}
        logos = images.get("logos", [])
        logo = next((l.get("file_path", "") for l in logos if l.get("iso_639_1") == "en"), "")
        return {"id": data.get("id", 0), "title": data.get("name", ""), "original_title": data.get("original_name", ""),
                "tagline": data.get("tagline", ""), "year": (data.get("first_air_date") or "")[:4],
                "first_air_date": data.get("first_air_date") or "", "last_air_date": data.get("last_air_date") or "",
                "status": data.get("status", ""),
                "episode_runtime": (data.get("episode_run_time") or [0])[0],
                "overview": data.get("overview", ""), "genres": [g["name"] for g in data.get("genres", [])],
                "creators": [c["name"] for c in data.get("created_by", [])], "cast": cast,
                "certification": certification, "vote_average": data.get("vote_average", 0),
                "vote_count": data.get("vote_count", 0), "poster_path": data.get("poster_path") or "",
                "backdrop_path": data.get("backdrop_path") or "",
                "logo_path": logo or (logos[0].get("file_path", "") if logos else ""),
                "number_of_seasons": data.get("number_of_seasons", 0),
                "number_of_episodes": data.get("number_of_episodes", 0), "seasons": seasons,
                "networks": [n["name"] for n in data.get("networks", [])], "imdb_id": ext.get("imdb_id") or "",
                "tvdb_id": ext.get("tvdb_id") or "", "type": "tv"}

    def season(self, tv_id: int, season_number: int) -> dict:
        data = self._get(f"/tv/{tv_id}/season/{season_number}") or {}
        return {"season_number": data.get("season_number", season_number), "name": data.get("name", ""),
                "overview": data.get("overview", ""), "air_date": data.get("air_date") or "",
                "poster_path": data.get("poster_path") or "",
                "episodes": [{"id": e.get("id"), "episode_number": e.get("episode_number", 0),
                              "season_number": e.get("season_number", season_number), "name": e.get("name", ""),
                              "overview": e.get("overview", ""), "air_date": e.get("air_date") or "",
                              "runtime": e.get("runtime") or 0, "still_path": e.get("still_path") or "",
                              "vote_average": e.get("vote_average", 0), "vote_count": e.get("vote_count", 0)}
                             for e in data.get("episodes", [])]}

    def episode(self, tv_id: int, season_number: int, episode_number: int) -> dict:
        data = self._get(f"/tv/{tv_id}/season/{season_number}/episode/{episode_number}",
                         append_to_response="credits") or {}
        credits = data.get("credits") or {}
        directors, writers = [], []
        for c in credits.get("crew", []):
            name = c.get("name", "")
            if c.get("job") == "Director" and name and name not in directors:
                directors.append(name)
            elif c.get("job") in ("Writer", "Screenplay", "Story", "Teleplay") and name and name not in writers:
                writers.append(name)
        guests = [{"name": g.get("name", ""), "character": g.get("character", ""),
                   "profile_path": g.get("profile_path") or ""} for g in credits.get("guest_stars", [])]
        return {"id": data.get("id"), "episode_number": data.get("episode_number", episode_number),
                "season_number": data.get("season_number", season_number), "name": data.get("name", ""),
                "overview": data.get("overview", ""), "air_date": data.get("air_date") or "",
                "runtime": data.get("runtime") or 0, "still_path": data.get("still_path") or "",
                "vote_average": data.get("vote_average", 0), "vote_count": data.get("vote_count", 0),
                "directors": directors, "writers": writers, "guest_stars": guests}

    def tv_images(self, tv_id: int) -> dict:
        return _images(self._get(f"/tv/{tv_id}/images", include_image_language="en,null"))

    def season_images(self, tv_id: int, season_number: int) -> dict:
        return _images(self._get(f"/tv/{tv_id}/season/{season_number}/images", include_image_language="en,null"))


# Fanart.tv's names for each kind of picture -> ours.
FANART_MOVIE = {"hdmovielogo": "logos", "movielogo": "logos", "movieposter": "posters", "moviebackground": "backdrops",
                "moviethumb": "thumbs", "moviebanner": "banners", "moviedisc": "discs", "hdmovieclearart": "clearart",
                "movieart": "clearart"}
FANART_TV = {"hdtvlogo": "logos", "clearlogo": "logos", "tvposter": "posters", "showbackground": "backdrops",
             "tvthumb": "thumbs", "tvbanner": "banners", "hdclearart": "clearart", "clearart": "clearart",
             "characterart": "characterart"}


class FanartTV:
    """fanart.tv, version 3, with the user's API key. Movies by TMDB id, TV shows by TVDB id."""

    def __init__(self, key: str):
        self.key = (key or "").strip()

    def _collect(self, url: str, names: dict, kinds: tuple) -> dict:
        out = {k: [] for k in kinds}
        if not self.key:
            return out                                  # optional source: no key, no extra artwork
        data = _get_json(f"{url}?api_key={urllib.parse.quote(self.key)}", "Fanart.tv", not_found_ok=True) or {}
        for theirs, ours in names.items():
            for img in data.get(theirs, []) or []:
                entry = {"path": img.get("url", ""), "language": img.get("lang", ""),
                         "likes": int(img.get("likes", 0) or 0)}
                if theirs == "moviedisc":
                    entry["disc_type"] = img.get("disc_type", "")
                if theirs == "seasonposter" or "season" in img:
                    entry["season"] = img.get("season", "")
                out.setdefault(ours, []).append(entry)
        return out

    def movie_images(self, tmdb_id: int) -> dict:
        return self._collect(f"{FANART_URL}/movies/{tmdb_id}", FANART_MOVIE,
                             ("posters", "backdrops", "logos", "thumbs", "banners", "discs", "clearart"))

    def tv_images(self, tvdb_id) -> dict:
        names = dict(FANART_TV, seasonposter="seasonposters", seasonthumb="seasonthumbs",
                     seasonbanner="seasonbanners")
        return self._collect(f"{FANART_URL}/tv/{tvdb_id}", names,
                             ("posters", "backdrops", "logos", "thumbs", "banners", "clearart", "characterart",
                              "seasonposters", "seasonthumbs", "seasonbanners"))
