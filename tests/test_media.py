"""Stage 2: names, NFOs, the movie library and TMDB (recorded answers)."""

import json
import os
from pathlib import Path

import pytest

from pr7h import media, nfo, rename, scrapers
from pr7h.scrapers import FanartTV, ScrapeError, TMDB


@pytest.mark.parametrize("name,title,year", [
    ("The.Matrix.1999.1080p.BluRay.x264.mkv", "The Matrix", "1999"),
    ("Alien (1979)", "Alien", "1979"),
    ("Blade Runner 2049 (2017) [2160p].mkv", "Blade Runner 2049", "2017"),
    ("1917.2019.WEB-DL.mp4", "1917", "2019"),
    ("2001 A Space Odyssey 1968.avi", "2001 A Space Odyssey", "1968"),
    ("Heat.mkv", "Heat", ""),
    ("Some_Movie_Name.720p.mkv", "Some Movie Name", ""),
])
def test_parse_movie(name, title, year):
    assert media.parse_movie(name) == {"title": title, "year": year}


@pytest.mark.parametrize("name,show,season,episode,title", [
    ("Game.of.Thrones.S01E02.The.Kingsroad.720p.mkv", "Game of Thrones", 1, 2, "The Kingsroad"),
    ("Show Name - s02e10 - Title.mp4", "Show Name", 2, 10, "Title"),
    ("show.3x04.mkv", "show", 3, 4, ""),
    ("Doctor Who Season 1 Episode 5.avi", "Doctor Who", 1, 5, ""),
    ("holiday.mkv", "", 0, 0, ""),
])
def test_parse_episode(name, show, season, episode, title):
    assert media.parse_episode(name) == {"show": show, "season": season, "episode": episode, "title": title}


def test_filenames():
    assert media.movie_filename({"title": "Alien: Covenant", "year": "2017"}, ".mkv") == "Alien Covenant (2017).mkv"
    assert media.movie_filename({"title": "Heat", "release_date": "1995-12-15"}, ".mp4") == "Heat (1995).mp4"
    assert media.movie_filename({"title": "Heat"}, ".mp4") == "Heat.mp4"
    assert media.episode_filename("Who?", 1, 2, "A/B", ".mkv") == "Who - S01E02 - AB.mkv"
    assert media.episode_filename("Show", 1, 2, "", ".mkv") == "Show - S01E02.mkv"


# ------------------------------------------------------------------------------------------------ NFOs
def test_movie_nfo_round_trip(tmp_path):
    d = {"id": 603, "title": "Tom & Jerry <1>", "original_title": "T&J", "year": "1999", "release_date": "1999-03-30",
         "runtime": 136, "overview": "Plot \"quoted\"", "tagline": "Tag", "certification": "R", "vote_average": 8.2,
         "vote_count": 10, "genres": ["Action", "Science Fiction"], "director": "Lana", "writers": ["A", "B"],
         "cast": [{"name": "Keanu", "character": "Neo", "profile_path": "/k.jpg"}], "imdb_id": "tt0133093",
         "poster_path": "/p.jpg", "backdrop_path": "/b.jpg", "production_companies": ["Silver"],
         "countries": ["USA"], "tags": ["cyberpunk"], "set_name": "The Matrix Collection", "sort_title": "Matrix 1",
         "trailer": "https://example.com/t", "fileinfo": {"video": {"codec": "H264", "aspect": "1.778", "width": 1920,
                                                                     "height": 1080, "duration": 8160},
                                                          "audio": [{"codec": "AAC", "language": "eng", "channels": 6}],
                                                          "subtitles": [{"language": "eng"}]}}
    text = nfo.movie_nfo(d)
    assert "<title>Tom &amp; Jerry &lt;1&gt;</title>" in text
    assert '<uniqueid type="tmdb" default="true">603</uniqueid>' in text
    assert "<thumb>https://image.tmdb.org/t/p/w185/k.jpg</thumb>" in text
    p = tmp_path / "movie.nfo"
    nfo.write(str(p), text)
    back = nfo.parse_movie(str(p))
    for key in ("title", "original_title", "year", "release_date", "runtime", "overview", "tagline", "certification",
                "genres", "director", "writers", "imdb_id", "countries", "tags", "set_name", "sort_title", "trailer"):
        assert back[key] == d[key], key
    assert back["id"] == 603 and back["vote_average"] == 8.2
    assert back["actors"][0] == {"name": "Keanu", "role": "Neo", "thumb": "https://image.tmdb.org/t/p/w185/k.jpg"}
    assert back["fileinfo"]["video"]["width"] == 1920 and back["fileinfo"]["audio"][0]["channels"] == 6
    assert back["production_companies"] == ["Silver"]


def test_original_layout_kept():
    """The lines the original wrote, in its order: libraries scraped with it stay the same."""
    text = nfo.movie_nfo({"id": 1, "title": "A", "genres": ["Drama"]})
    lines = text.splitlines()
    assert lines[0] == '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    assert lines[1:5] == ["<movie>", "  <title>A</title>", "  <originaltitle></originaltitle>", "  <sorttitle>A</sorttitle>"]
    assert lines[-1] == "</movie>"


def test_parse_other_programs_nfo(tmp_path):
    p = tmp_path / "x.nfo"
    p.write_text("""<?xml version="1.0"?>
<movie>
  <title><![CDATA[Heat]]></title>
  <ratings><rating name="imdb"><value>8.3</value></rating></ratings>
  <actor><name>Al Pacino</name><role>Hanna</role><thumb>x.jpg</thumb></actor>
  <set><name>Crime</name><overview>Set</overview></set>
  <uniqueid type="imdb" default="true">tt0113277</uniqueid>
  <id>tt0113277</id>
  <genre>Crime</genre><genre>Drama</genre>
</movie>""", encoding="utf-8")
    m = nfo.parse_movie(str(p))
    assert m["title"] == "Heat" and m["imdb_id"] == "tt0113277" and m["set_name"] == "Crime"
    assert m["genres"] == ["Crime", "Drama"] and m["actors"][0]["name"] == "Al Pacino"
    assert nfo.parse_tvshow(str(p)) is None


def test_find_movie_nfo_and_art(tmp_path):
    d = tmp_path / "Heat (1995)"
    d.mkdir()
    (d / "Heat.mkv").write_bytes(b"x")
    assert nfo.find_movie_nfo(str(d / "Heat.mkv")) is None
    (d / "other.nfo").write_text("<movie><title>Heat</title></movie>")
    assert nfo.find_movie_nfo(str(d / "Heat.mkv")).endswith("other.nfo")
    (d / "movie.nfo").write_text("<movie><title>Heat</title></movie>")
    assert nfo.find_movie_nfo(str(d / "Heat.mkv")).endswith("movie.nfo")
    (d / "POSTER.JPG").write_bytes(b"x")
    (d / "Heat-fanart.jpg").write_bytes(b"x")
    art = nfo.find_movie_artwork(str(d / "Heat.mkv"))
    assert art["poster"].endswith("POSTER.JPG") and art["fanart"].endswith("Heat-fanart.jpg") and art["logo"] is None


def test_probe_reads_ffprobe(tmp_path):
    v = tmp_path / "a.mkv"
    v.write_bytes(b"x")

    class R:
        returncode = 0
        stdout = json.dumps({"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 800},
                                         {"codec_type": "audio", "codec_name": "dts", "channels": 6,
                                          "tags": {"language": "eng"}},
                                         {"codec_type": "subtitle", "tags": {"language": "fre"}}],
                             "format": {"duration": "7200.5"}})
    info = nfo.probe(str(v), run=lambda *a, **k: R())
    assert info["video"] == {"codec": "H264", "aspect": "2.4", "width": 1920, "height": 800, "duration": 7200}
    assert info["audio"] == [{"codec": "DTS", "language": "eng", "channels": 6}]
    assert nfo.probe(str(v), run=lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError())) is None


def test_fix_movie_nfos(tmp_path, web):
    d = tmp_path / "M"
    d.mkdir()
    (d / "M.mkv").write_bytes(b"x")
    (d / "M.nfo").write_text(nfo.movie_nfo({"id": 603, "title": "M"}), encoding="utf-8")
    info = {"video": {"codec": "H264", "aspect": "1.78", "width": 1280, "height": 720, "duration": 60}}
    done = nfo.fix_movie_nfos(str(tmp_path), TMDB("k"), log=lambda *_: None, prober=lambda v: info)
    assert len(done["streams"]) == 1 and len(done["taglines"]) == 1
    back = nfo.parse_movie(str(d / "M.nfo"))
    assert back["tagline"] == "Welcome to the Real World." and back["fileinfo"]["video"]["width"] == 1280
    assert nfo.scan_movie_nfos(str(tmp_path)) == {"streams": [], "taglines": []}


# ------------------------------------------------------------------------------------------------ TMDB
def test_tmdb_movie(web):
    t = TMDB("key")
    found = t.search_movie("matrix", "1999")
    assert found[0]["id"] == 603 and found[0]["year"] == "1999"
    assert "year=1999" in web.urls[-1] and "api_key=key" in web.urls[-1]
    m = t.movie(603)
    assert m["director"] == "Lana Wachowski" and m["writers"] == ["Lana Wachowski", "Lilly Wachowski"]
    assert m["certification"] == "R" and m["logo_path"] == "/logo603.png" and m["landscape_path"] == "/land603.jpg"
    assert m["set_name"] == "The Matrix Collection" and m["countries"] == ["United States of America"]


def test_tmdb_errors(web):
    with pytest.raises(ScrapeError, match="API key"):
        TMDB("").search_movie("x")
    web.fail_with = 401
    with pytest.raises(ScrapeError, match="refused the API key"):
        TMDB("bad").search_movie("x")
    web.fail_with = 429
    with pytest.raises(ScrapeError, match="fewer requests"):
        TMDB("k").movie(1)


def test_fanart(web):
    assert FanartTV("").movie_images(603)["logos"] == []          # no key: no extra artwork, no request
    imgs = FanartTV("k").movie_images(603)
    assert imgs["logos"][0]["likes"] == 7 and imgs["discs"][0]["disc_type"] == "bluray"
    assert FanartTV("k").movie_images(999)["logos"] == []        # not on fanart.tv: nothing, no error


# ------------------------------------------------------------------------------------------------ the library
def _library(tmp_path):
    lib = tmp_path / "Movies"
    (lib / "Alien (1979)").mkdir(parents=True)
    (lib / "Alien (1979)" / "Alien.1979.mkv").write_bytes(b"x" * 100)
    (lib / "Alien (1979)" / "Alien-sample.mkv").write_bytes(b"x" * 500)
    (lib / "Alien (1979)" / "poster.jpg").write_bytes(b"x")
    (lib / "Heat").mkdir()
    (lib / "Heat" / "Heat.mkv").write_bytes(b"x")
    (lib / "Heat" / "movie.nfo").write_text(nfo.movie_nfo({"id": 949, "title": "Heat", "year": "1995",
                                                           "genres": ["Crime"]}), encoding="utf-8")
    (lib / "Collection" / "Up (2009)").mkdir(parents=True)
    (lib / "Collection" / "Up (2009)" / "up.mp4").write_bytes(b"x")
    (lib / "Loose.Movie.2010.mkv").write_bytes(b"x")
    (lib / "Empty").mkdir()
    return lib


def test_scan_movies(tmp_path):
    lib = _library(tmp_path)
    movies = media.scan_movies(str(lib))
    by = {m["name"]: m for m in movies}
    assert sorted(by) == ["Alien", "Heat", "Loose Movie", "Up"]
    assert by["Alien"]["year"] == "1979" and by["Alien"]["has_poster"] and not by["Alien"]["has_nfo"]
    assert by["Alien"]["video_file"].endswith("Alien.1979.mkv")            # the sample isn't the movie
    assert by["Heat"]["tmdb_id"] == 949 and by["Heat"]["year"] == "1995" and by["Heat"]["genres"] == ["Crime"]
    assert by["Loose Movie"]["own_folder"] is False and by["Loose Movie"]["year"] == "2010"


def test_movie_cache(tmp_path):
    lib = _library(tmp_path)
    movies, cached = media.load_movies([str(lib)])
    assert not cached and len(movies) == 4
    (lib / "New (2020)").mkdir()
    (lib / "New (2020)" / "n.mkv").write_bytes(b"x")
    again, cached = media.load_movies([str(lib)])
    assert cached and len(again) == 4                              # from the cache until UPDATE SOURCES
    fresh, cached = media.load_movies([str(lib)], force=True)
    assert not cached and len(fresh) == 5


def test_save_movie(tmp_path, web):
    d = tmp_path / "Matrix"
    d.mkdir()
    v = d / "matrix.mkv"
    v.write_bytes(b"x")
    details = TMDB("k").movie(603)
    written, errors = media.save_movie(str(v), details, {"poster": "/p603.jpg", "logo": "https://assets.fanart.tv/x.png",
                                                         "fanart": ""}, own_folder=True, prober=lambda _v: None)
    assert errors == []
    assert sorted(os.path.basename(w) for w in written) == ["logo.png", "matrix.nfo", "poster.jpg"]
    assert "https://assets.fanart.tv/x.png" in web.urls                    # Fanart.tv addresses used as they are
    assert nfo.parse_movie(str(d / "matrix.nfo"))["title"] == "The Matrix"
    loose = tmp_path / "Heat.mkv"
    loose.write_bytes(b"x")
    written, _ = media.save_movie(str(loose), {"title": "Heat"}, {"poster": "/p.jpg"}, own_folder=False,
                                  prober=lambda _v: None)
    assert os.path.basename(written[1]) == "Heat-poster.jpg"


def test_movie_rename_pairs_and_undo(tmp_path):
    d = tmp_path / "the.matrix.1999"
    d.mkdir()
    for n in ("the.matrix.1999.mkv", "the.matrix.1999.nfo", "the.matrix.1999-poster.jpg", "the.matrix.1999.en.srt",
              "fanart.jpg"):
        (d / n).write_bytes(b"x")
    m = media.movie_entry(str(d / "the.matrix.1999.mkv"), own_folder=True)
    pairs = media.movie_rename_pairs(m, {"title": "The Matrix", "year": "1999"})
    batch = rename.run(pairs)
    assert not batch.errors
    new = tmp_path / "The Matrix (1999)"
    assert sorted(p.name for p in new.iterdir()) == ["The Matrix (1999)-poster.jpg", "The Matrix (1999).en.srt",
                                                     "The Matrix (1999).mkv", "The Matrix (1999).nfo", "fanart.jpg"]
    rename.undo(batch)
    assert (d / "the.matrix.1999.en.srt").exists() and not new.exists()


def test_pyrenamer_import(tmp_path, clean_settings, monkeypatch):
    from pr7h import keys
    from pr7h import media_ui
    monkeypatch.setattr(keys, "STORE", "settings")
    lib = tmp_path / "Films"
    lib.mkdir()
    home = Path.home()
    home.mkdir(parents=True, exist_ok=True)
    (home / ".pyrenamer_config.json").write_text(json.dumps({
        "tmdb_api_key": "abc", "movie_library_path": str(lib), "tv_library_paths": [str(tmp_path / "gone")],
        "custom_genres": ["Anime", "drama"]}))
    took = media_ui.import_pyrenamer_settings()
    assert keys.get("tmdb") == "abc" and media_ui.library_folders("movie") == [str(lib)]
    assert media_ui.library_folders("tv") == []                    # folders that are gone aren't taken
    assert "Anime" in media_ui.all_genres() and media_ui.all_genres().count("Drama") == 1
    assert took == ["TMDB key", "1 movie folder", "1 genre"]
    assert media_ui.import_pyrenamer_settings() == []              # twice: nothing new
