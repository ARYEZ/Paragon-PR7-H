"""Stage 7: the file library (FILES section)."""

import os

from pr7h import library


def _tree(tmp_path):
    d = tmp_path / "Stuff"
    (d / "sub").mkdir(parents=True)
    (d / ".hidden").mkdir()
    for n in ("clip 10.mp4", "clip 2.mkv", "song.mp3", "photo.JPG", "notes.txt", "data.bin", ".secret"):
        (d / n).write_bytes(b"x" * 10)
    (d / "sub" / "deep.flac").write_bytes(b"y")
    (d / ".hidden" / "no.mp4").write_bytes(b"z")
    return d


def test_scan_and_filter(tmp_path):
    d = _tree(tmp_path)
    top = library.scan_library(str(d))
    assert [e["name"] for e in top] == ["clip 2.mkv", "clip 10.mp4", "data.bin", "notes.txt", "photo.JPG", "song.mp3"]
    assert {e["name"]: e["kind"] for e in top}["photo.JPG"] == "images"
    deep = library.scan_library(str(d), recursive=True)
    assert [e["folder"] for e in deep if e["name"] == "deep.flac"] == ["sub"]
    assert "no.mp4" not in [e["name"] for e in deep]
    assert [e["name"] for e in library.shown(deep, "audio")] == ["deep.flac", "song.mp3"]
    assert [e["name"] for e in library.shown(deep, "all", "CLIP")] == ["clip 2.mkv", "clip 10.mp4"]
    assert "data.bin" not in [e["name"] for e in library.shown(deep, "documents")]


def test_files_section_sends_to_renamer(window, wait, tmp_path):
    d = _tree(tmp_path)
    window.answers["library_folder"] = str(d)
    window.show_section("files")
    page = window.files
    page.change_folder()
    wait(lambda: len(page.entries) == 6)
    video = next(b for b in page.kinds.buttons() if b.property("kind") == "video")
    video.click()
    assert [e["name"] for e in page.model.entries] == ["clip 2.mkv", "clip 10.mp4"]
    page.model.tick_all(True)
    assert page.count.text() == "2 of 6 files · 2 selected"
    page.subfolders.setChecked(True)
    wait(lambda: len(page.entries) == 7)
    assert len(page.model.ticked) == 2              # ticks survive a rescan
    page.send()
    assert window.current_section == "renamer"
    assert sorted(os.path.basename(it.path) for it in window.items) == ["clip 10.mp4", "clip 2.mkv"]


def test_manage_presets_and_files_only(window, tmp_path):
    from pr7h import rename
    rename.save_preset("Keep", [rename.Replace(find="a", replace="b")])
    rename.save_preset("Drop", [rename.Case()])

    def drive(dlg):
        assert dlg.list.count() == 2
        dlg.list.setCurrentRow([dlg.list.item(i).text().startswith("Drop") for i in range(2)].index(True))
        dlg.delete()
        assert dlg.list.count() == 1 and dlg.list.item(0).text().startswith("Keep")
        dlg.list.setCurrentRow(0)
        dlg.load()
        return True
    window.answers["dialog"] = drive
    window.manage_presets()
    assert [n for n, _p in rename.list_presets()] == ["Keep"]
    assert [m.KIND for m in window.methods] == ["replace"]
    window.set_files_only(True)
    assert not window.methods_panel.isVisible() and window.current_section == "renamer"
    window.set_files_only(False)
    assert window.methods_panel.isVisible()
