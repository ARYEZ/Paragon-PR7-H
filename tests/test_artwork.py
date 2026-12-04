"""Stage 3: artwork choices, the chooser, missing artwork."""

import os

from pr7h import art, keys, media, media_ui, nfo
from pr7h.scrapers import FanartTV, TMDB


def test_sources():
    assert art.sources("poster") == ["tmdb", "fanart"]
    assert art.sources("disc") == ["fanart"]
    assert art.fanart_preview("https://assets.fanart.tv/fanart/movies/1/x.png") == \
        "https://assets.fanart.tv/preview/movies/1/x.png"


def test_choices(web):
    t, f = TMDB("k"), FanartTV("k")
    posters = art.choices("movie", 603, "poster", "tmdb", t, f)
    assert [c["path"] for c in posters] == ["/p603.jpg", "/p603b.jpg"]
    assert posters[0]["thumb"] == "https://image.tmdb.org/t/p/w342/p603.jpg" and posters[0]["caption"] == "1000 × 1500  (en)"
    discs = art.choices("movie", 603, "disc", "fanart", t, f)
    assert discs[0]["caption"] == "(en)  ♥ 2  bluray" and "/preview/" in discs[0]["thumb"]
    assert art.choices("tv", 1399, "logo", "fanart", t, f) == []           # a show without a TVDB id
    seasons = art.choices("tv", 1399, "seasonposter", "fanart", t, f, tvdb_id=121361, season=1)
    assert len(seasons) == 1


def test_best():
    found = [{"language": "de", "score": 9}, {"language": "", "score": 5}, {"language": "en", "score": 1, "path": "en"}]
    assert art.best(found)["path"] == "en"
    assert art.best([{"language": "de", "score": 9}, {"language": "", "score": 5, "path": "none"}])["path"] == "none"
    assert art.best([]) is None


def test_pick_all(web):
    picked = art.pick_all("movie", 603, TMDB("k"), FanartTV("k"))
    assert picked["poster"] == "/p603b.jpg" or picked["poster"] == "/p603.jpg"
    assert picked["logo"] == "/logo603.png"                                 # TMDB first
    assert picked["disc"].endswith("/d.png") and picked["banner"].endswith("/b.jpg")
    assert picked["clearart"].endswith("/c.png")
    assert "disc" not in art.pick_all("movie", 603, TMDB("k"), FanartTV("")) # no Fanart.tv key: TMDB's only


def test_download_missing_art(tmp_path, web):
    d = tmp_path / "Matrix (1999)"
    d.mkdir()
    (d / "Matrix.mkv").write_bytes(b"x")
    (d / "poster.jpg").write_bytes(b"mine")
    nfo.write(str(d / "Matrix.nfo"), nfo.movie_nfo({"id": 603, "title": "The Matrix"}))
    m = media.movie_entry(str(d / "Matrix.mkv"), own_folder=True)
    written, errors = media.download_missing_art(m, TMDB("k"), FanartTV("k"))
    assert errors == []
    assert sorted(os.path.basename(w) for w in written) == ["banner.jpg", "clearart.png", "disc.png", "fanart.jpg",
                                                            "landscape.jpg", "logo.png"]
    assert (d / "poster.jpg").read_bytes() == b"mine"                      # what's there is kept
    m = media.rescan_movie(m)
    assert all(m[f"has_{k}"] for k in art.KINDS)
    assert media.download_missing_art(m, TMDB("k"), FanartTV("k")) == ([], [])


def test_chooser(qapp, clean_settings, web, wait):
    from pr7h.artwork_ui import ImageChooser
    keys.put("tmdb", "k")
    dlg = ImageChooser("movie", 603, "poster", "The Matrix")
    assert wait(lambda: dlg.loaded and dlg.grid.count() == 2)
    assert wait(lambda: not dlg.grid.item(1).icon().pixmap(10, 10).toImage().pixelColor(5, 5).alpha() == 0)
    dlg.source.setCurrentIndex(1)                                          # Fanart.tv without a key
    assert wait(lambda: dlg.loaded) and "API key" in dlg.note.text() and dlg.grid.count() == 0
    keys.put("fanart", "k")
    dlg2 = ImageChooser("movie", 603, "disc", "The Matrix")
    assert dlg2.source.count() == 1 and dlg2.source.currentData() == "fanart"
    assert wait(lambda: dlg2.grid.count() == 1)
    dlg2.grid.setCurrentRow(0)
    dlg2.select()
    assert dlg2.chosen.endswith("/d.png") and dlg2.result() == dlg2.DialogCode.Accepted


def test_editor_picks_fanart_art(window, wait, tmp_path, web, no_ffprobe):
    lib = tmp_path / "Movies"
    (lib / "Matrix").mkdir(parents=True)
    (lib / "Matrix" / "matrix.mkv").write_bytes(b"x")
    media_ui.set_library_folders("movie", [str(lib)])
    keys.put("tmdb", "k")
    keys.put("fanart", "k")
    window.show_section("movies")
    assert wait(lambda: len(window.movies.movies) == 1)
    window.movies.table.selectRow(0)

    def drive(dlg):
        assert wait(lambda: dlg.result_list.count() == 2)
        dlg.result_list.setCurrentRow(0)
        assert wait(lambda: "disc" in dlg.art and "clearart" in dlg.art and "banner" in dlg.art)
        dlg.choose_art("poster")                                           # the chooser, answered below
        assert dlg.art["poster"] == "/p603b.jpg"
        dlg.save()
        assert wait(lambda: dlg.saved)
        return True

    def chooser(dlg):
        assert wait(lambda: dlg.grid.count() == 2)
        dlg.grid.setCurrentRow(1)
        dlg.select()
        return True

    window.answers["dialog"] = lambda dlg: chooser(dlg) if type(dlg).__name__ == "ImageChooser" else drive(dlg)
    window.movies.edit_selected()
    assert sorted(p.name for p in (lib / "Matrix").iterdir()) == [
        "banner.jpg", "clearart.png", "disc.png", "fanart.jpg", "landscape.jpg", "logo.png", "matrix.mkv",
        "matrix.nfo", "poster.jpg"]
    assert "https://image.tmdb.org/t/p/original/p603b.jpg" in web.urls
