"""Artwork choices (no Qt): which pictures TMDB and Fanart.tv have for a movie, show or season, for each kind of
artwork, and the best one when PR7-H picks by itself. Ported from the original's ImageChooserDialog fetching, plus
what tinyMediaManager does when it scrapes: banner, disc and clearart from Fanart.tv (TMDB has none), the language
you read first, then the most liked."""

from __future__ import annotations

KINDS = ("poster", "fanart", "landscape", "logo", "banner", "disc", "clearart")
TITLES = {"poster": "Posters", "fanart": "Fanart / Backdrops", "landscape": "Landscape", "logo": "Logos",
          "banner": "Banners", "disc": "Disc Art", "clearart": "Clearart", "characterart": "Character Art",
          "seasonposter": "Season Posters"}
# our kind -> TMDB's list (TMDB has no thumbs: landscape is a backdrop, as in the original)
TMDB_KIND = {"poster": "posters", "fanart": "backdrops", "landscape": "backdrops", "logo": "logos",
             "seasonposter": "posters"}
FANART_KIND = {"poster": "posters", "fanart": "backdrops", "landscape": "thumbs", "logo": "logos", "banner": "banners",
               "disc": "discs", "clearart": "clearart", "characterart": "characterart", "seasonposter": "seasonposters"}


def sources(kind: str) -> list[str]:
    return [s for s, table in (("tmdb", TMDB_KIND), ("fanart", FANART_KIND)) if kind in table]


def fanart_preview(url: str) -> str:
    """Fanart.tv's small copy of a picture (its /preview/ folder), for the chooser's grid."""
    return url.replace("/fanart/", "/preview/", 1) if "assets.fanart.tv/fanart/" in url else url


def choices(media_type: str, tmdb_id, kind: str, source: str, tmdb, fanart, tvdb_id=None, season=None) -> list[dict]:
    """[{"path", "thumb", "caption", "language", "score"}] for one kind from one source. `path` is what gets saved
    (TMDB path or Fanart.tv address); `thumb` the address of a small copy."""
    from .scrapers import TMDB
    out = []
    if source == "tmdb" and kind in TMDB_KIND:
        if kind == "seasonposter":
            imgs = tmdb.season_images(tmdb_id, season)
        else:
            imgs = tmdb.movie_images(tmdb_id) if media_type == "movie" else tmdb.tv_images(tmdb_id)
        size = "w342" if kind in ("poster", "seasonposter") else "w500"
        for i in imgs.get(TMDB_KIND[kind], []):
            if not i.get("path"):
                continue
            lang = i.get("language") or ""
            out.append({"path": i["path"], "thumb": TMDB.image_url(i["path"], size),
                        "caption": f"{i.get('width', 0)} × {i.get('height', 0)}" + (f"  ({lang})" if lang else ""),
                        "language": lang, "score": float(i.get("vote_average") or 0), "width": i.get("width", 0)})
    elif source == "fanart" and kind in FANART_KIND:
        if media_type == "movie":
            imgs = fanart.movie_images(tmdb_id)
        else:
            if not tvdb_id:
                return []
            imgs = fanart.tv_images(tvdb_id)
        for i in imgs.get(FANART_KIND[kind], []):
            if kind == "seasonposter" and str(i.get("season", "")) not in (str(season), "all"):
                continue
            lang = i.get("language") or ""
            extra = f"  {i['disc_type']}" if i.get("disc_type") else ""
            out.append({"path": i["path"], "thumb": fanart_preview(i["path"]),
                        "caption": (f"({lang})  " if lang else "") + f"♥ {i.get('likes', 0)}{extra}",
                        "language": lang, "score": float(i.get("likes", 0)), "width": 0})
    return out


def best(found: list[dict], language: str = "en") -> dict | None:
    """The one PR7-H picks by itself: your language first, then pictures with no text (no language), then any; among
    those the best voted / most liked (and the largest)."""
    if not found:
        return None
    rank = {language: 0, "": 1, "00": 1}
    return min(found, key=lambda c: (rank.get(c.get("language") or "", 2), -c.get("score", 0), -c.get("width", 0)))


def pick_all(media_type: str, tmdb_id, tmdb, fanart, kinds=KINDS, tvdb_id=None, language: str = "en",
             have: dict | None = None) -> dict:
    """{kind: path} for every kind asked, from TMDB first and Fanart.tv for what TMDB hasn't (one request each)."""
    have = dict(have or {})
    cache: dict = {}

    def fetch(source):
        if source not in cache:
            try:
                if source == "tmdb":
                    cache[source] = tmdb.movie_images(tmdb_id) if media_type == "movie" else tmdb.tv_images(tmdb_id)
                else:
                    if not fanart.key or (media_type != "movie" and not tvdb_id):
                        cache[source] = {}
                    else:
                        cache[source] = fanart.movie_images(tmdb_id) if media_type == "movie" else \
                            fanart.tv_images(tvdb_id)
            except Exception:  # noqa: BLE001 - artwork is a nice-to-have: a source that fails is skipped
                cache[source] = {}
        return cache[source]

    class _Cached:
        def __init__(self, src):
            self.src, self.key = src, "k"

        def movie_images(self, _id):
            return fetch(self.src)

        tv_images = movie_images

    for kind in kinds:
        if have.get(kind):
            continue
        for source in ("tmdb", "fanart") if kind != "landscape" else ("fanart", "tmdb"):
            found = choices(media_type, tmdb_id, kind, source, _Cached("tmdb"), _Cached("fanart"), tvdb_id or "x")
            if kind == "landscape" and source == "tmdb":
                # a backdrop as landscape: one with the title on it when there is one (the original's choice)
                titled = [c for c in found if c["language"]]
                found = titled or found
            pick = best(found, language)
            if pick:
                have[kind] = pick["path"]
                break
    return {k: v for k, v in have.items() if k in kinds}
