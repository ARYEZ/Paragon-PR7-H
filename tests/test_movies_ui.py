"""The MOVIES section and the Movie Editor, with recorded TMDB answers."""

import os

from pr7h import keys, media_ui, nfo


def _lib(tmp_path):
    lib = tmp_path / "Movies"
    (lib / "the.matrix.1999.1080p").mkdir(parents=True)
    (lib / "the.matrix.1999.1080p" / "the.matrix.1999.1080p.mkv").write_bytes(b"x")
    (lib / "Heat (1995)").mkdir()
    (lib / "Heat (1995)" / "Heat.mkv").write_bytes(b"x")
    (lib / "Heat (1995)" / "Heat.nfo").write_text(nfo.movie_nfo({"id": 949, "title": "Heat", "year": "1995"}),
                                                   encoding="utf-8")
    return lib


def _open_movies(window, wait, tmp_path):
    lib = _lib(tmp_path)
    media_ui.set_library_folders("movie", [str(lib)])
    keys.put("tmdb", "key")
    window.show_section("movies")
    page = window.movies
    assert wait(lambda: len(page.movies) == 2)
    return page, lib


def test_sections(window):
    assert window.stack.currentWidget() is window.sections["renamer"]
    window.show_section("movies")
    assert window.section_buttons["movies"].isChecked() and window.header.subtitle == "MOVIES"
    window.show_section("nonsense")
    assert window.stack.currentWidget() is window.sections["renamer"]


def test_library_lists_and_filters(window, wait, tmp_path, web):
    page, _lib_dir = _open_movies(window, wait, tmp_path)
    assert [m["name"] for m in page.shown] == ["Heat", "the matrix"]
    page.filter.setText("heat")
    assert [m["name"] for m in page.shown] == ["Heat"]
    page.filter.clear()
    page.missing.setCurrentIndex(page.missing.findData("has_nfo"))
    assert [m["name"] for m in page.shown] == ["the matrix"]
    page.missing.setCurrentIndex(0)
    page.table.selectRow(0)
    assert page.d_title.text() == "Heat (1995)" and "TMDB 949" in page.d_meta.text()


def test_scrape_with_editor(window, wait, tmp_path, web, no_ffprobe):
    page, lib = _open_movies(window, wait, tmp_path)
    page.table.selectRow(1)                                        # the matrix: no NFO
    seen = {}

    def drive(dlg):
        assert wait(lambda: dlg.result_list.count() == 2)          # searched TMDB by itself (no NFO)
        assert dlg.q.text() == "the matrix" and dlg.q_year.text() == "1999"
        dlg.result_list.setCurrentRow(0)
        assert wait(lambda: dlg.details.get("id") == 603)
        assert dlg.f["title"].text() == "The Matrix" and dlg.genres.selected() == ["Action", "Science Fiction"]
        assert dlg.art["poster"] == "/p603.jpg"
        dlg.f["sort_title"].setText("Matrix 1")                    # the original dropped these edits
        dlg.f["trailer"].setText("https://example.com/trailer")
        dlg.tags.new.setText("cyberpunk")
        dlg.tags._add()
        dlg.rename.setChecked(True)
        dlg.save()
        assert wait(lambda: dlg.saved)
        seen["video"] = dlg.video
        return True

    window.answers["dialog"] = drive
    page.edit_selected()
    folder = lib / "The Matrix (1999)"
    assert seen["video"] == str(folder / "The Matrix (1999).mkv")
    names = sorted(p.name for p in folder.iterdir())
    assert names == ["The Matrix (1999).mkv", "The Matrix (1999).nfo", "fanart.jpg", "landscape.jpg", "logo.png",
                     "poster.jpg"]
    back = nfo.parse_movie(str(folder / "The Matrix (1999).nfo"))
    assert back["sort_title"] == "Matrix 1" and back["trailer"] == "https://example.com/trailer"
    assert back["tags"] == ["cyberpunk"] and back["id"] == 603
    m = next(m for m in page.movies if m["tmdb_id"] == 603)       # the library shows it straight away
    assert m["has_nfo"] and m["has_poster"] and m["name"] == "The Matrix"
    window.undo_batch()                                            # the rename is in the renamer's history
    assert (lib / "the.matrix.1999.1080p" / "the.matrix.1999.1080p.mkv").exists()


def test_editor_reads_existing_nfo(window, wait, tmp_path, web, no_ffprobe):
    page, _lib_dir = _open_movies(window, wait, tmp_path)
    page.table.selectRow(0)

    def drive(dlg):
        assert dlg.f["title"].text() == "Heat" and dlg.f["id"].text() == "949"
        assert dlg.result_list.item(0).text() == "From the NFO: Heat"
        return False

    window.answers["dialog"] = drive
    page.edit_selected()
    assert not any("search/movie" in u for u in web.urls)          # an NFO: no search until asked


def test_needs_key(window, wait, tmp_path, web):
    page, _lib_dir = _open_movies(window, wait, tmp_path)
    keys.put("tmdb", "")
    errors = []
    window.answers["error"] = errors.append
    page.table.selectRow(0)
    page.edit_selected()
    assert errors and "API key" in errors[0]


def test_rename_from_library(window, wait, tmp_path, web):
    page, lib = _open_movies(window, wait, tmp_path)
    page.table.selectRow(0)                                        # Heat (has an NFO)
    os.rename(lib / "Heat (1995)" / "Heat.mkv", lib / "Heat (1995)" / "heat.1995.mkv")
    os.rename(lib / "Heat (1995)" / "Heat.nfo", lib / "Heat (1995)" / "heat.1995.nfo")
    page.rescan_selected()
    page.table.selectRow(0)
    page.rename_selected()
    assert sorted(p.name for p in (lib / "Heat (1995)").iterdir()) == ["Heat (1995).mkv", "Heat (1995).nfo"]


def test_details_poster_row_then_landscape_then_fanart(window, wait, tmp_path, web):
    """The owner's order: poster and info on top, the landscape under them, the fanart last; both wide pictures 16:9
    and as large as the panel's room allows."""
    from PIL import Image
    heat = _lib(tmp_path) / "Heat (1995)"
    for name, size in (("poster.jpg", (500, 750)), ("landscape.jpg", (1000, 562)), ("fanart.jpg", (1280, 720))):
        Image.new("RGB", size, (90, 20, 40)).save(heat / name)
    media_ui.set_library_folders("movie", [str(heat.parent)])
    window.show_section("movies")
    page = window.movies
    assert wait(lambda: len(page.movies) == 2)
    page.table.selectRow(0)
    window.resize(1600, 1000)
    wait(lambda: False, 0.3)
    top = lambda w: w.mapTo(page, w.rect().topLeft()).y()  # noqa: E731
    assert top(page.d_poster) < top(page.d_landscape) < top(page.d_fanart)
    assert top(page.d_landscape) >= top(page.d_poster) + page.d_poster.height()        # below the poster row
    assert page.d_landscape.source.endswith("landscape.jpg") and page.d_fanart.source.endswith("fanart.jpg")
    w, h = page.d_fanart.width(), page.d_fanart.height()
    assert page.d_landscape.size() == page.d_fanart.size() and abs(w * 9 - h * 16) <= 16 and h > 200
    assert top(page.d_fanart) + h <= top(page.edit_btn)                                  # the buttons stay in view
    page.table.clearSelection()
    page.show_details()
    assert page.d_landscape.text() == "NO LANDSCAPE" and not page.d_landscape.source


def test_big_pictures_never_stop_the_window_shrinking(window, wait, tmp_path, web):
    page, _ = _open_movies(window, wait, tmp_path)
    window.show_section("movies")
    window.resize(1900, 1400)
    wait(lambda: False, 0.3)
    big = page.d_fanart.height()
    window.resize(1300, 800)
    wait(lambda: False, 0.3)
    assert window.height() == 800 and page.d_fanart.height() < big
    assert window.minimumSizeHint().height() < 900                     # fits a 1080p screen with room to spare


def test_details_follow_the_movie_last_clicked(window, wait, tmp_path, web):
    from PySide6.QtCore import QItemSelectionModel
    page, _ = _open_movies(window, wait, tmp_path)
    page.table.selectRow(1)                                            # the matrix
    sm = page.table.selectionModel()
    sm.setCurrentIndex(page.table.model().index(0, 0),                  # Ctrl-click Heat: both selected
                       QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
    assert len(page.selected()) == 2 and page.d_title.text() == "Heat (1995)"
    sm.setCurrentIndex(page.table.model().index(1, 0), QItemSelectionModel.SelectionFlag.NoUpdate)
    assert page.d_title.text().lower().startswith("the matrix")
