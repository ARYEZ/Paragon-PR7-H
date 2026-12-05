"""Stage 5: tags, covers, tag <-> filename, MusicBrainz (recorded answers), the music library and dialogs."""

import os

from sample_files import mp3
from tmdb_fake import JPEG, PNG

from pr7h import media_ui, music, musicbrainz, rename, tags


def _album(tmp_path):
    d = tmp_path / "Music" / "The Signals" / "Night Drive"
    d.mkdir(parents=True)
    files = [str(mp3(d / "01 ignition.mp3", title="ignition", artist="Signals", tracknumber="1")),
             str(mp3(d / "02 long road.mp3", title="Long Road", artist="Signals", tracknumber="2")),
             str(mp3(d / "03 lights.mp3", title="lights out", artist="Signals", tracknumber="3"))]
    return d, files


def test_read_write_mp3_extras(tmp_path):
    p = str(mp3(tmp_path / "a.mp3", title="A", artist="B"))
    assert tags.write_tags(p, {"comment": "note", "publisher": "Label", "bpm": "120", "year": "1999", "track": "4",
                               "copyright": "(c)", "conductor": "C", "mood": "calm"}) == []
    t = tags.read_tags(p)
    assert (t["comment"], t["publisher"], t["bpm"], t["year"], t["track"]) == ("note", "Label", "120", "1999", "4")
    assert t["copyright"] == "(c)" and t["conductor"] == "C" and t["mood"] == "calm"
    assert t["_bitrate"] > 0 and t["_duration"] > 0
    tags.write_tags(p, {"comment": ""})
    assert "comment" not in tags.read_tags(p)


def test_covers(tmp_path):
    p = str(mp3(tmp_path / "a.mp3", title="A"))
    assert tags.read_cover(p) is None
    tags.write_cover(p, PNG)
    assert tags.read_cover(p) == PNG and tags.mime_of(PNG) == "image/png"
    tags.write_cover(p, JPEG)
    assert tags.read_cover(p) == JPEG
    tags.write_cover(p, None)
    assert tags.read_cover(p) is None
    tags.remove_all_tags(p)
    assert "title" not in tags.read_tags(p)


def test_patterns():
    t = {"artist": "AC/DC", "title": "T.N.T.", "track": "3", "year": "1975"}
    assert tags.tags_to_name(t, "%track% - %artist% - %title%") == "03 - AC_DC - T.N.T"
    assert tags.tags_to_name({"title": "X"}, "%artist% - %title%") == "X"
    assert tags.tags_to_name({}, "%artist%") == ""
    assert tags.name_to_tags("07 - Band - Song (Live).mp3", "%track% - %artist% - %title%") == \
        {"track": "07", "artist": "Band", "title": "Song (Live)"}
    assert tags.name_to_tags("Band - 1999 - Album.mp3", "%artist% - %year% - %album%")["year"] == "1999"
    assert tags.name_to_tags("nothing here.mp3", "%track% - %title%") is None


def test_rename_pairs_and_undo(tmp_path):
    _d, files = _album(tmp_path)
    pairs = tags.rename_pairs(files, "%track% - %title%")
    assert [os.path.basename(b) for _a, b in pairs] == ["01 - ignition.mp3", "02 - Long Road.mp3", "03 - lights out.mp3"]
    batch = rename.run(pairs)
    assert len(batch.renamed) == 3
    rename.undo(batch)
    assert os.path.exists(files[0])


def test_musicbrainz(web):
    rel = musicbrainz.search_release("Night Drive", "The Signals")
    assert rel[0]["id"] == "rel-1" and rel[0]["tracks"] == 3 and rel[0]["year"] == "2015"
    assert 'release%3A%22Night+Drive%22' in web.urls[-1]
    tracks = musicbrainz.release_tracks("rel-1")
    assert tracks[1] == {"track": "2", "title": "Long Road Home", "artist": "The Signals feat. Ana",
                         "albumartist": "The Signals", "album": "Night Drive", "year": "2015", "discnumber": "",
                         "duration": 240,
                         "ids": {"musicbrainz_albumid": "rel-1", "musicbrainz_releasegroupid": "rg-1",
                                 "musicbrainz_albumartistid": "art-signals", "musicbrainz_releasetrackid": "trk-2",
                                 "musicbrainz_trackid": "rec-2", "musicbrainz_artistid": "art-signals; art-ana"}}
    rec = musicbrainz.search_recording("Ignition", "The Signals")
    assert rec[0]["album"] == "Night Drive" and rec[0]["track"] == "1"
    assert musicbrainz.cover("rel-1") == JPEG and musicbrainz.cover("nope") is None


def test_auto_match():
    tracks = [{"track": "1", "title": "Ignition"}, {"track": "2", "title": "Long Road Home"},
              {"track": "3", "title": "Lights Out"}]
    files = ["/m/c lights out.mp3", "/m/a ignition.mp3", "/m/b something.mp3"]
    m = musicbrainz.auto_match(tracks, files, {files[2]: {"track": "2"}})
    assert m == {0: 1, 1: 2, 2: 0}


def test_scan_music(tmp_path):
    d, _files = _album(tmp_path)
    (d.parent / "loose.mp3").write_bytes((d / "01 ignition.mp3").read_bytes())
    (d / "cover.jpg").write_bytes(JPEG)
    (d.parent.parent / "Nobody" / "Empty").mkdir(parents=True)
    artists = music.scan_music(str(d.parent.parent))
    assert [a["name"] for a in artists] == ["The Signals"]
    a = artists[0]
    assert [al["name"] for al in a["albums"]] == ["The Signals", "Night Drive"] and a["track_count"] == 4
    assert a["albums"][1]["has_cover"] and a["albums"][0]["loose"]


# ------------------------------------------------------------------------------------------------ dialogs
def test_tag_editor_apply_all_changed_only(window, tmp_path):
    from pr7h.music_ui import TagEditor
    _d, files = _album(tmp_path)
    dlg = TagEditor(files, window)
    assert dlg.f["title"].text() == "ignition"
    dlg.all_box.setChecked(True)
    dlg.f["album"].setText("Night Drive")
    dlg.dirty.add("album")
    dlg.labels.new.setText("Glass Records")
    dlg.labels._add()
    dlg.set_cover(JPEG)
    dlg.save()
    for f in files:
        t = tags.read_tags(f)
        assert t["album"] == "Night Drive" and t["publisher"] == "Glass Records"
        assert tags.read_cover(f) == JPEG
    assert [tags.read_tags(f)["title"] for f in files] == ["ignition", "Long Road", "lights out"]   # titles kept
    dlg.go(1)
    assert dlg.f["title"].text() == "Long Road" and dlg.pos.text() == "2 / 3"


def test_save_to_all(window, tmp_path):
    from pr7h.music_ui import TagEditor
    _d, files = _album(tmp_path)
    dlg = TagEditor(files, window)
    dlg.f["albumartist"].setText("The Signals")

    def choose(sub):
        _dlg, boxes, _cover = dlg._save_all_dialog
        boxes["albumartist"].setChecked(True)
        return True

    window.answers["dialog"] = choose
    dlg.save_to_all()
    assert all(tags.read_tags(f)["albumartist"] == "The Signals" for f in files)
    assert tags.read_tags(files[1])["title"] == "Long Road"


def test_tag_to_filename_from_renamer(window, tmp_path):
    d, files = _album(tmp_path)
    window.open_paths(files)

    def drive(dlg):
        dlg.pattern.setCurrentText("%track% - %artist% - %title%")
        dlg.apply()
        return True

    window.answers["dialog"] = drive
    window.tag_filename("tag_to_filename", window.renamer_audio())
    assert sorted(os.listdir(d)) == ["01 - Signals - ignition.mp3", "02 - Signals - Long Road.mp3",
                                     "03 - Signals - lights out.mp3"]
    assert window.items[0].name == "01 - Signals - ignition.mp3"          # the renamer's list followed
    window.undo_batch()
    assert os.path.exists(files[0]) and window.items[0].path == files[0]


def test_filename_to_tag(window, tmp_path):
    from pr7h.music_ui import TagFilenameDialog
    p = str(mp3(tmp_path / "05 - Band - Tune.mp3", title="x"))
    dlg = TagFilenameDialog("filename_to_tag", [p], window)
    dlg.pattern.setCurrentText("%track% - %artist% - %title%")
    dlg.apply()
    t = tags.read_tags(p)
    assert (t["track"], t["artist"], t["title"]) == ("05", "Band", "Tune")


def test_album_lookup(window, wait, tmp_path, web):
    from pr7h.music_ui import AlbumLookup
    d, files = _album(tmp_path)
    dlg = AlbumLookup(files, window)
    dlg.album.setText("Night Drive")
    dlg.search()
    assert wait(lambda: dlg.list.count() == 1)
    dlg.list.setCurrentRow(0)
    assert wait(lambda: len(dlg.tracks) == 3 and dlg.combos[2].currentIndex() == 3)
    dlg.apply()
    t = tags.read_tags(files[1])
    assert (t["title"], t["artist"], t["albumartist"], t["album"], t["year"]) == \
        ("Long Road Home", "The Signals feat. Ana", "The Signals", "Night Drive", "2015")
    assert tags.read_cover(files[0]) == JPEG and (d / "cover.jpg").exists()
    # the MusicBrainz ids, in Picard's fields (a UFID frame for the recording, as Picard writes it)
    from mutagen.id3 import ID3
    from pr7h.tagger import tags as engine
    f = engine.read(files[1]).fields
    assert f["MUSICBRAINZ_ALBUMID"] == ["rel-1"] and f["MUSICBRAINZ_TRACKID"] == ["rec-2"]
    assert f["MUSICBRAINZ_ARTISTID"] == ["art-signals", "art-ana"] and f["MUSICBRAINZ_RELEASEGROUPID"] == ["rg-1"]
    assert ID3(files[1]).getall("UFID:http://musicbrainz.org")[0].data == b"rec-2"
    # Undo (Ctrl+Z) puts every file's tag back as it was, cover included
    window.acts["undo"].trigger()
    t = tags.read_tags(files[1])
    assert (t["title"], t.get("album")) == ("Long Road", None) and tags.read_cover(files[0]) is None
    assert "MUSICBRAINZ_ALBUMID" not in engine.read(files[1]).fields


def test_musicbrainz_song_in_editor(window, wait, tmp_path, web):
    from pr7h.music_ui import TagEditor
    _d, files = _album(tmp_path)
    ed = TagEditor(files[:1], window)

    def drive(dlg):
        assert wait(lambda: dlg.list.count() == 1)
        dlg.list.setCurrentRow(0)
        assert wait(lambda: dlg.preview_cover is not None)
        dlg.apply()
        return True

    window.answers["dialog"] = drive
    ed.lookup()
    assert ed.f["title"].text() == "Ignition" and ed.f["album"].text() == "Night Drive" and ed.cover == JPEG
    ed.save()
    assert tags.read_tags(files[0])["album"] == "Night Drive"


def test_music_section(window, wait, tmp_path):
    d, _files = _album(tmp_path)
    media_ui.set_library_folders("music", [str(d.parent.parent)])
    window.show_section("music")
    page = window.music
    assert wait(lambda: len(page.artists) == 1)
    assert page.album_list.count() == 1 and page.a_title.text() == "Night Drive"
    assert wait(lambda: page.tracks.item(1, 1) is not None and page.tracks.item(1, 1).text() == "Long Road")
    assert len(page.album_files()) == 3


def test_open_in_tags_hands_the_files_over(window, tmp_path, wait):
    """OPEN IN TAGS (was OPEN IN PR7-L): the editor's files become TAGS' list; unsaved edits are asked about."""
    from pr7h.music_ui import TagEditor
    _d, files = _album(tmp_path)
    ed = TagEditor(files, window)
    ed.f["title"].setText("x")
    ed.dirty.add("title")
    window.answers["confirm"] = False
    ed.open_in_tags()
    assert window.current_section != "tags"                     # said no: nothing happens
    window.answers["confirm"] = True
    window.answers["save_tags"] = False
    ed.open_in_tags()
    assert window.current_section == "tags"
    assert wait(lambda: len(window.tags.model.rows) == len(files), timeout=20)
    assert sorted(t.path for t in window.tags.model.rows) == sorted(files)
    window.show_section("renamer")


def test_music_details_layout(window, wait, tmp_path):
    """As MOVIES and TV SHOWS (0.9.3): cover and album info on top, then the landscape, then the fanart; the album
    folder's own wide pictures win over the artist's; the tracks stay below."""
    d, _files = _album(tmp_path)
    artist = d.parent
    (artist / "fanart.jpg").write_bytes(JPEG)
    (artist / "landscape.png").write_bytes(PNG)
    (d / "fanart.jpg").write_bytes(JPEG)                         # the album's own: wins over the artist's
    scanned = music.artist_entry(str(artist))
    assert scanned["fanart_path"] == str(artist / "fanart.jpg")
    assert scanned["albums"][0]["fanart_path"] == str(d / "fanart.jpg")
    assert scanned["albums"][0]["landscape_path"] == ""
    media_ui.set_library_folders("music", [str(artist.parent)])
    window.show_section("music")
    page = window.music
    assert wait(lambda: page.a_title.text() == "Night Drive")
    assert page.fanart.source == str(d / "fanart.jpg")
    assert page.landscape.source == str(artist / "landscape.png")    # none in the album: the artist's
    window.resize(1400, 900)
    window.show()
    wait(lambda: page.art.height() > 100)
    top = lambda w: w.mapTo(page, w.rect().topLeft()).y()            # noqa: E731
    assert top(page.cover) < top(page.landscape) < top(page.fanart) < top(page.tracks)
    assert abs(page.landscape.width() * 9 - page.landscape.height() * 16) < 20   # 16:9
    window.show_section("renamer")


def test_music_cache_is_rescanned_for_the_new_fields(tmp_path):
    from pr7h import media
    media.save_cache("music", str(tmp_path), [{"name": "x"}])
    assert media.load_cache("music", str(tmp_path)) == [{"name": "x"}]
    import json
    p = next(media.cache_dir().glob("music_*.json"))
    data = json.loads(p.read_text())
    data["version"] = 1                                          # a cache written before 0.9.3
    p.write_text(json.dumps(data))
    assert media.load_cache("music", str(tmp_path)) is None
    assert media.cache_version("movies") == media.CACHE_VERSION     # movies and TV keep theirs
