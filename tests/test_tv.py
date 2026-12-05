"""Stage 4: the TV library, matching, NFOs, renaming, the TV section and editor (recorded TMDB answers)."""

import os

from pr7h import keys, media_ui, nfo, tv
from pr7h.scrapers import TMDB


def _show(tmp_path):
    lib = tmp_path / "TV"
    got = lib / "Game of Thrones (2011)"
    (got / "Season 1").mkdir(parents=True)
    (got / "Season 1" / "got.s01e01.720p.mkv").write_bytes(b"x")
    (got / "Season 1" / "got.s01e02.720p.mkv").write_bytes(b"x")
    (got / "Season 1" / "got.s01e02.720p.en.srt").write_bytes(b"x")
    (got / "Season 1" / "Episode 3.mkv").write_bytes(b"x")           # season from the folder, episode from the name
    (got / "Season 1" / "got.s01e09.mkv").write_bytes(b"x")           # not on TMDB (our recorded season has 3)
    (lib / "Empty Show").mkdir()
    return lib, got


def test_scan_shows(tmp_path):
    lib, got = _show(tmp_path)
    shows = tv.scan_shows(str(lib))
    assert len(shows) == 1
    s = shows[0]
    assert s["name"] == "Game of Thrones" and s["year"] == "2011" and s["episode_count"] == 4 and s["seasons"] == [1]
    assert [(e["season"], e["episode"]) for e in s["episodes"]] == [(1, 1), (1, 2), (1, 3), (1, 9)]
    assert not s["has_nfo"] and s["episodes_with_nfo"] == 0


def test_match_and_scrape(tmp_path, web):
    lib, got = _show(tmp_path)
    s = tv.scan_shows(str(lib))[0]
    from pr7h import rename
    r = tv.scrape_episodes(s, {"id": 1399, "title": "Game of Thrones"}, TMDB("k"), rename_files=True,
                           run_rename=rename.run, prober=lambda _v: None)
    assert r["matched"] == 3 and r["unmatched"] == [str(got / "Season 1" / "got.s01e09.mkv")] and r["errors"] == []
    names = sorted(os.listdir(got / "Season 1"))
    assert names == ["Game of Thrones - S01E01 - Winter Is Coming-thumb.jpg", "Game of Thrones - S01E01 - Winter Is Coming.mkv",
                     "Game of Thrones - S01E01 - Winter Is Coming.nfo",
                     "Game of Thrones - S01E02 - The Kingsroad-thumb.jpg", "Game of Thrones - S01E02 - The Kingsroad.en.srt",
                     "Game of Thrones - S01E02 - The Kingsroad.mkv", "Game of Thrones - S01E02 - The Kingsroad.nfo",
                     "Game of Thrones - S01E03 - Lord Snow-thumb.jpg", "Game of Thrones - S01E03 - Lord Snow.mkv",
                     "Game of Thrones - S01E03 - Lord Snow.nfo", "got.s01e09.mkv"]
    ep = nfo.parse_episode(str(got / "Season 1" / "Game of Thrones - S01E02 - The Kingsroad.nfo"))
    assert ep["title"] == "The Kingsroad" and ep["season"] == 1 and ep["episode"] == 2 and ep["id"] == 63057
    assert ep["showtitle"] == "Game of Thrones"
    rename.undo(r["batch"])
    assert (got / "Season 1" / "got.s01e02.720p.en.srt").exists()


def test_save_show(tmp_path, web):
    lib, got = _show(tmp_path)
    d = TMDB("k").tv(1399)
    written, errors = tv.save_show(str(got), d, {"poster": d["poster_path"], "logo": d["logo_path"]}, {1: "/s1.jpg"})
    assert errors == []
    assert sorted(os.path.basename(w) for w in written) == ["clearlogo.png", "poster.jpg", "season01-poster.jpg",
                                                            "tvshow.nfo"]
    back = nfo.parse_tvshow(str(got / "tvshow.nfo"))                # in the show's folder, not "Season 1"
    assert back["title"] == "Game of Thrones" and back["id"] == 1399 and back["tvdb_id"] == "121361"
    assert back["networks"] == ["HBO"] and back["status"] == "Ended"
    s = tv.show_entry(str(got))
    assert s["has_nfo"] and s["has_poster"] and s["has_logo"] and s["season_posters"] == {"1": True}
    assert tv.season_poster_name(0) == "season-specials-poster.jpg"


def test_episode_nfo_stream_details(tmp_path):
    v = tmp_path / "e.mkv"
    v.write_bytes(b"x")
    info = {"video": {"codec": "HEVC", "aspect": "1.78", "width": 3840, "height": 2160, "duration": 3600},
            "audio": [], "subtitles": []}
    tv.save_episode(str(v), {"name": "A", "season_number": 1, "episode_number": 1}, {"title": "S"},
                    prober=lambda _v: info)
    back = nfo.parse_episode(str(tmp_path / "e.nfo"))
    assert back["fileinfo"]["video"]["width"] == 3840 and back["fileinfo"]["video"]["duration"] == 3600


def test_capture_frame_needs_ffmpeg(tmp_path, monkeypatch):
    import shutil
    import pytest
    monkeypatch.setattr(shutil, "which", lambda _n: None)
    with pytest.raises(RuntimeError, match="FFmpeg"):
        tv.capture_frame(str(tmp_path / "x.mkv"))


def _open_tv(window, wait, tmp_path):
    lib, got = _show(tmp_path)
    media_ui.set_library_folders("tv", [str(lib)])
    keys.put("tmdb", "k")
    window.show_section("tv")
    assert wait(lambda: len(window.tv.shows) == 1)
    return lib, got


def test_tv_section(window, wait, tmp_path, web):
    _lib, _got = _open_tv(window, wait, tmp_path)
    t = window.tv.tree
    assert t.topLevelItemCount() == 1 and t.topLevelItem(0).text(0) == "Game of Thrones (2011)"
    assert t.topLevelItem(0).child(0).text(0) == "Season 1" and t.topLevelItem(0).child(0).childCount() == 4
    t.setCurrentItem(t.topLevelItem(0).child(0).child(1))
    assert "S01E02" in window.tv.d_title.text()


def test_tv_editor(window, wait, tmp_path, web, no_ffprobe):
    _lib, got = _open_tv(window, wait, tmp_path)
    window.tv.tree.setCurrentItem(window.tv.tree.topLevelItem(0))

    def drive(dlg):
        assert wait(lambda: dlg.result_list.count() == 1)             # no NFO: searched by itself
        dlg.result_list.setCurrentRow(0)
        assert wait(lambda: len(dlg.tmdb_eps) == 3)
        assert dlg.f["title"].text() == "Game of Thrones" and dlg.networks.names == ["HBO"]
        f2 = str(got / "Season 1" / "got.s01e02.720p.mkv")
        assert dlg.eps[f2]["title"] == "The Kingsroad"
        dlg.ep_table.setCurrentCell(dlg.ep_files.index(f2), 0)
        dlg.ef["title"].setText("The King's Road")                     # an edit to one episode
        dlg._store_episode()
        dlg.fetch_episode()                                            # FETCH FROM TMDB on another? on this one:
        assert wait(lambda: dlg.eps[f2]["directors"] == "Tim Van Patten")
        assert dlg.eps[f2]["title"] == "Winter Is Coming"              # fetch overwrites (recorded answer is E1)
        dlg.ef["title"].setText("The King's Road")
        dlg._store_episode()
        assert dlg.season_art == {1: "/s1.jpg"}
        dlg.save()
        assert wait(lambda: dlg.saved)
        return True

    window.answers["dialog"] = drive
    window.tv.edit_selected()
    assert (got / "tvshow.nfo").exists() and (got / "poster.jpg").exists() and (got / "season01-poster.jpg").exists()
    ep = nfo.parse_episode(str(got / "Season 1" / "got.s01e02.720p.nfo"))
    assert ep["title"] == "The King's Road" and ep["directors"] == ["Tim Van Patten"]
    s = window.tv.shows[0]
    assert s["has_nfo"] and s["episodes_with_nfo"] == 4 and s["tmdb_id"] == 1399   # E09 too: its fields


def test_scrape_episodes_and_rename_from_library(window, wait, tmp_path, web, no_ffprobe):
    _lib, got = _open_tv(window, wait, tmp_path)
    nfo.write(str(got / "tvshow.nfo"), nfo.tvshow_nfo({"id": 1399, "title": "Game of Thrones"}))
    window.tv.rescan_selected()
    window.tv.load(force=True)
    assert wait(lambda: window.tv.shows and window.tv.shows[0]["has_nfo"])
    window.tv.tree.setCurrentItem(window.tv.tree.topLevelItem(0))
    window.tv.rename_box.setChecked(False)
    window.tv.scrape_episodes()
    assert wait(lambda: window.tv.episodes_btn.isEnabled() and window.tv.shows[0]["episodes_with_nfo"] == 3)
    window.tv.tree.setCurrentItem(window.tv.tree.topLevelItem(0))
    window.tv.rename_selected()
    assert (got / "Season 1" / "Game of Thrones - S01E03 - Lord Snow.mkv").exists()
    window.undo_batch()
    assert (got / "Season 1" / "Episode 3.mkv").exists()


def test_missing_season_skipped(tmp_path, web):
    seasons = tv.fetch_seasons(TMDB("k"), 1399, [1, 7])
    assert list(seasons) == [1]
    import pytest
    from pr7h.scrapers import ScrapeError
    with pytest.raises(ScrapeError):
        tv.fetch_seasons(TMDB("k"), 1399, [7])


def test_details_poster_row_then_landscape_then_fanart(window, wait, tmp_path, web):
    """As MOVIES (the owner's order): poster and info on top, the landscape under them, the fanart last. An episode
    shows its own thumb in the landscape's place, the show's fanart under it."""
    from PIL import Image
    lib, got = _show(tmp_path)
    for name, size in (("poster.jpg", (500, 750)), ("landscape.jpg", (1000, 562)), ("fanart.jpg", (1280, 720)),
                       ("Season 1/got.s01e02.720p-thumb.jpg", (640, 360))):
        Image.new("RGB", size, (20, 40, 90)).save(got / name)
    media_ui.set_library_folders("tv", [str(lib)])
    window.show_section("tv")
    page = window.tv
    assert wait(lambda: len(page.shows) == 1)
    window.resize(1600, 1000)
    t = page.tree
    t.setCurrentItem(t.topLevelItem(0))
    wait(lambda: False, 0.3)
    top = lambda w: w.mapTo(page, w.rect().topLeft()).y()  # noqa: E731
    assert top(page.d_poster) + page.d_poster.height() <= top(page.d_landscape) < top(page.d_fanart)
    assert page.d_landscape.source.endswith("landscape.jpg") and page.d_fanart.source.endswith("fanart.jpg")
    assert page.d_landscape.size() == page.d_fanart.size() and page.d_fanart.height() > 200
    t.setCurrentItem(t.topLevelItem(0).child(0).child(1))                            # S01E02, which has a thumb
    assert page.d_landscape.source.endswith("got.s01e02.720p-thumb.jpg")
    assert page.d_fanart.source.endswith("fanart.jpg") and page.d_poster.source.endswith("poster.jpg")
    t.setCurrentItem(t.topLevelItem(0).child(0).child(0))                            # S01E01: no thumb
    assert page.d_landscape.source.endswith("landscape.jpg")
