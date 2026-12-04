"""Recorded TMDB / Fanart.tv answers, shaped like the real ones (trimmed): tests replace scrapers.fetch with
`FakeWeb`, so they never go online."""

import json
import re
import urllib.error

MATRIX_SEARCH = {"results": [
    {"id": 603, "title": "The Matrix", "original_title": "The Matrix", "release_date": "1999-03-30",
     "overview": "Set in the 22nd century...", "poster_path": "/p603.jpg", "backdrop_path": "/b603.jpg",
     "vote_average": 8.2, "popularity": 80},
    {"id": 604, "title": "The Matrix Reloaded", "release_date": "2003-05-15", "poster_path": "/p604.jpg"}]}

MATRIX = {
    "id": 603, "title": "The Matrix", "original_title": "The Matrix", "tagline": "Welcome to the Real World.",
    "release_date": "1999-03-30", "runtime": 136, "overview": "Set in the 22nd century, The Matrix tells...",
    "genres": [{"id": 28, "name": "Action"}, {"id": 878, "name": "Science Fiction"}],
    "vote_average": 8.2, "vote_count": 25000, "poster_path": "/p603.jpg", "backdrop_path": "/b603.jpg",
    "imdb_id": "tt0133093", "production_companies": [{"name": "Village Roadshow Pictures"}, {"name": "Silver Pictures"}],
    "production_countries": [{"name": "United States of America"}],
    "belongs_to_collection": {"name": "The Matrix Collection"},
    "credits": {"cast": [{"name": "Keanu Reeves", "character": "Neo", "profile_path": "/keanu.jpg"},
                         {"name": "Carrie-Anne Moss", "character": "Trinity", "profile_path": None}],
                "crew": [{"name": "Lana Wachowski", "job": "Director", "department": "Directing"},
                         {"name": "Lana Wachowski", "job": "Writer", "department": "Writing"},
                         {"name": "Lilly Wachowski", "job": "Writer", "department": "Writing"}]},
    "release_dates": {"results": [{"iso_3166_1": "US", "release_dates": [{"certification": "R"}]}]},
    "images": {"logos": [{"file_path": "/logo603.png", "iso_639_1": "en"}],
               "backdrops": [{"file_path": "/b603.jpg", "iso_639_1": None},
                             {"file_path": "/land603.jpg", "iso_639_1": "en"}],
               "posters": []},
}

MATRIX_IMAGES = {"posters": [{"file_path": "/p603.jpg", "width": 1000, "height": 1500, "iso_639_1": "en"},
                             {"file_path": "/p603b.jpg", "width": 2000, "height": 3000, "iso_639_1": "en"}],
                 "backdrops": [{"file_path": "/b603.jpg", "width": 1920, "height": 1080, "iso_639_1": None}],
                 "logos": [{"file_path": "/logo603.png", "width": 800, "height": 300, "iso_639_1": "en"}]}

FANART_MATRIX = {"hdmovielogo": [{"url": "https://assets.fanart.tv/fanart/movies/603/hdmovielogo/m.png",
                                  "lang": "en", "likes": "7"}],
                 "moviedisc": [{"url": "https://assets.fanart.tv/fanart/movies/603/moviedisc/d.png", "lang": "en",
                                "likes": "2", "disc_type": "bluray"}],
                 "moviebanner": [{"url": "https://assets.fanart.tv/fanart/movies/603/moviebanner/b.jpg", "lang": "en",
                                  "likes": "1"}],
                 "hdmovieclearart": [{"url": "https://assets.fanart.tv/fanart/movies/603/hdmovieclearart/c.png",
                                      "lang": "en", "likes": "3"}]}

SHOW_SEARCH = {"results": [{"id": 1399, "name": "Game of Thrones", "original_name": "Game of Thrones",
                            "first_air_date": "2011-04-17", "poster_path": "/got.jpg", "overview": "Seven noble..."}]}
SHOW = {"id": 1399, "name": "Game of Thrones", "original_name": "Game of Thrones", "tagline": "Winter is coming",
        "first_air_date": "2011-04-17", "last_air_date": "2019-05-19", "status": "Ended", "episode_run_time": [60],
        "overview": "Seven noble families fight...", "genres": [{"name": "Drama"}], "created_by": [{"name": "David Benioff"}],
        "credits": {"cast": [{"name": "Emilia Clarke", "character": "Daenerys", "profile_path": "/em.jpg"}]},
        "content_ratings": {"results": [{"iso_3166_1": "US", "rating": "TV-MA"}]}, "vote_average": 8.4,
        "vote_count": 20000, "poster_path": "/got.jpg", "backdrop_path": "/gotb.jpg",
        "images": {"logos": [{"file_path": "/gotlogo.png", "iso_639_1": "en"}]}, "number_of_seasons": 8,
        "number_of_episodes": 73,
        "seasons": [{"season_number": 0, "episode_count": 10, "name": "Specials"},
                    {"season_number": 1, "episode_count": 3, "name": "Season 1", "poster_path": "/s1.jpg",
                     "air_date": "2011-04-17"}],
        "networks": [{"name": "HBO"}], "external_ids": {"imdb_id": "tt0944947", "tvdb_id": 121361}}
SEASON1 = {"season_number": 1, "name": "Season 1", "poster_path": "/s1.jpg", "air_date": "2011-04-17", "episodes": [
    {"id": 63056, "episode_number": 1, "season_number": 1, "name": "Winter Is Coming", "overview": "Ned Stark...",
     "air_date": "2011-04-17", "runtime": 62, "still_path": "/e1.jpg", "vote_average": 7.9, "vote_count": 300},
    {"id": 63057, "episode_number": 2, "season_number": 1, "name": "The Kingsroad", "overview": "The Lannisters...",
     "air_date": "2011-04-24", "runtime": 56, "still_path": "/e2.jpg", "vote_average": 7.7, "vote_count": 250},
    {"id": 63058, "episode_number": 3, "season_number": 1, "name": "Lord Snow", "overview": "Jon arrives...",
     "air_date": "2011-05-01", "runtime": 58, "still_path": "/e3.jpg", "vote_average": 7.6, "vote_count": 240}]}
EPISODE = {"id": 63056, "episode_number": 1, "season_number": 1, "name": "Winter Is Coming", "overview": "Ned Stark...",
           "air_date": "2011-04-17", "runtime": 62, "still_path": "/e1.jpg", "vote_average": 7.9, "vote_count": 300,
           "credits": {"crew": [{"name": "Tim Van Patten", "job": "Director"}, {"name": "David Benioff", "job": "Writer"}],
                       "guest_stars": [{"name": "Sean Bean", "character": "Ned", "profile_path": "/sb.jpg"}]}}

# A tiny real JPEG / PNG, so pictures load.
def _jpeg():
    from io import BytesIO
    from PIL import Image
    b = BytesIO()
    Image.new("RGB", (20, 30), (200, 30, 40)).save(b, "JPEG")
    return b.getvalue()


def _png():
    from io import BytesIO
    from PIL import Image
    b = BytesIO()
    Image.new("RGBA", (40, 15), (200, 120, 40, 255)).save(b, "PNG")
    return b.getvalue()


JPEG, PNG = _jpeg(), _png()

MB_RELEASES = {"releases": [{"id": "rel-1", "title": "Night Drive", "score": 100, "date": "2015-06-01",
                             "track-count": 3, "country": "GB",
                             "artist-credit": [{"name": "The Signals", "joinphrase": ""}]}]}
SIGNALS = {"name": "The Signals", "artist": {"id": "art-signals"}}
MB_RELEASE = {"id": "rel-1", "title": "Night Drive", "date": "2015-06-01", "artist-credit": [SIGNALS],
              "release-group": {"id": "rg-1"},
              "media": [{"tracks": [
                  {"id": "trk-1", "number": "1", "title": "Ignition", "length": 200000, "artist-credit": [SIGNALS],
                   "recording": {"id": "rec-1"}},
                  {"id": "trk-2", "number": "2", "title": "Long Road Home", "length": 240000,
                   "artist-credit": [{**SIGNALS, "joinphrase": " feat. "}, {"name": "Ana", "artist": {"id": "art-ana"}}],
                   "recording": {"id": "rec-2"}},
                  {"id": "trk-3", "number": "3", "title": "Lights Out", "length": 180000, "artist-credit": [SIGNALS],
                   "recording": {"id": "rec-3"}}]}]}
MB_RECORDINGS = {"recordings": [{"id": "rec-1", "title": "Ignition", "score": 97,
                                 "artist-credit": [{"name": "The Signals"}],
                                 "releases": [{"id": "rel-1", "title": "Night Drive", "date": "2015",
                                               "media": [{"track": [{"number": "1"}]}]}]}]}

ROUTES = [
    (r"musicbrainz\.org/ws/2/release/\?", MB_RELEASES), (r"musicbrainz\.org/ws/2/release/rel-1", MB_RELEASE),
    (r"musicbrainz\.org/ws/2/recording/\?", MB_RECORDINGS),
    (r"/search/movie\?", MATRIX_SEARCH), (r"/movie/603/images", MATRIX_IMAGES), (r"/movie/603\?", MATRIX),
    (r"/search/tv\?", SHOW_SEARCH), (r"/tv/1399/season/1/episode/\d+", EPISODE), (r"/tv/1399/season/1/images",
                                                                                 {"posters": [{"file_path": "/s1.jpg"}]}),
    (r"/tv/1399/season/1\?", SEASON1), (r"/tv/1399/images", MATRIX_IMAGES), (r"/tv/1399\?", SHOW),
    (r"fanart\.tv/v3/movies/603", FANART_MATRIX), (r"fanart\.tv/v3/tv/121361", {"seasonposter": [
        {"url": "https://assets.fanart.tv/fanart/tv/121361/seasonposter/s.jpg", "lang": "en", "likes": "1",
         "season": "1"}]}),
]


class FakeWeb:
    def __init__(self):
        self.urls = []
        self.fail_with = None              # an HTTP code every request answers with

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        if self.fail_with:
            raise urllib.error.HTTPError(url, self.fail_with, "error", {}, None)
        if re.search(r"\.(jpg|jpeg)$", url):
            return JPEG
        if url.endswith(".png"):
            return PNG
        if "coverartarchive.org/release/rel-1/" in url:
            return JPEG
        for pat, answer in ROUTES:
            if re.search(pat, url):
                return json.dumps(answer).encode()
        raise urllib.error.HTTPError(url, 404, "not found", {}, None)
