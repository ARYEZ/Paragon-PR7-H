"""Stage 9 in the window: the batch mode row (Rename / Copy / Move into an output folder pattern), the new methods'
editors (the lines box and FROM A TEXT FILE…), the preview of new folders and dates, START BATCH and Undo."""
import os
from datetime import datetime
from pathlib import Path

import sample_files
from conftest import names
from pr7h import rename, settings


def column(w, c):
    return [w.model.index(r, c).data() for r in range(w.model.rowCount())]


def set_mode(w, mode):
    w.mode.setCurrentIndex(list(rename.MODES).index(mode))


def test_move_into_a_pattern_folder_and_undo(window, tmp_path):
    src = tmp_path / "Inbox"
    src.mkdir()
    for n, day in (("a.jpg", "2023:05:06 07:08:09"), ("b.jpg", "2024:01:02 03:04:05")):
        sample_files.jpeg(src / n, taken=day)
    window.open_paths([str(src)])
    assert not window.output.isEnabled()                         # Rename: files stay where they are
    set_mode(window, "move")
    assert window.output.isEnabled() and settings.get("batch_mode") == "move"
    window.output.setText(str(tmp_path / "Photos" / "{taken:%Y}"))
    window.refresh()
    assert column(window, 2) == [str(tmp_path / "Photos" / "2023"), str(tmp_path / "Photos" / "2024")]
    assert "2 to move" in window.count_label.text() and window.start_btn.isEnabled()
    asked = []
    window.answers["confirm"] = lambda text: asked.append(text) or True
    batch = window.start_batch()
    assert asked[0].startswith("Move 2 items into the output folder?")
    assert (tmp_path / "Photos" / "2023" / "a.jpg").exists() and not (src / "a.jpg").exists()
    assert batch.mode == "move" and window.items[0].path == str(tmp_path / "Photos" / "2023" / "a.jpg")
    window.undo()
    assert names(src) == ["a.jpg", "b.jpg"] and not (tmp_path / "Photos").exists()
    assert window.items[0].path == str(src / "a.jpg")


def test_copy_with_new_names_then_undo_deletes_the_copies(window, folder, tmp_path):
    window.open_paths([str(folder / "notes.txt")])
    set_mode(window, "copy")
    window.output.setText(str(tmp_path / "Backup"))
    window.add_method("case").case = "upper"
    window.refresh()
    assert column(window, 1) == ["NOTES.txt"] and column(window, 2) == [str(tmp_path / "Backup")]
    batch = window.start_batch()
    assert (tmp_path / "Backup" / "NOTES.txt").read_text() == "notes.txt" and (folder / "notes.txt").exists()
    assert window.items[0].path == str(folder / "notes.txt")           # the list keeps the original
    assert window.status_label.text() == "Copied 1 item" and batch.copied
    window.undo()
    assert not (tmp_path / "Backup").exists() and (folder / "notes.txt").exists()
    assert window.status_label.text() == "Deleted the copies of 1 item"


def test_copy_needs_a_new_name_or_place(window, folder):
    window.open_paths([str(folder / "notes.txt")])
    set_mode(window, "copy")
    m = window.add_method("timestamp")
    m.source, m.custom = "custom", "2001-02-03 04:05"
    window.refresh()
    assert not window.start_btn.isEnabled() and window.start_batch() is None   # no copy: the original is left alone


def test_a_bad_output_folder_is_a_problem(window, folder):
    window.open_paths([str(folder / "notes.txt")])
    set_mode(window, "move")
    window.output.setText("Sorted?")
    window.refresh()
    assert column(window, 5)[0].startswith("The folder “Sorted?”") and not window.start_btn.isEnabled()


def test_set_dates_shows_the_new_date_and_undoes(window, folder):
    f = folder / "notes.txt"
    before = os.stat(f).st_mtime
    window.open_paths([str(f)])
    window.add_method("timestamp")
    ed = window.editor
    assert "apply_to" not in ed.inputs                            # it changes the file, not its name
    ed.inputs["source"].setCurrentIndex(list(rename.TIME_SOURCES).index("custom"))
    ed.inputs["custom"].setText("2001-02-03 04:05")
    window.refresh()
    assert column(window, 4) == ["2001-02-03 04:05"] and column(window, 1) == ["notes.txt"]
    assert "1 with new dates or attributes" in window.count_label.text()
    asked = []
    window.answers["confirm"] = lambda text: asked.append(text) or True
    window.start_batch()
    assert asked[0].startswith("Change the dates or attributes of 1 item?")
    assert datetime.fromtimestamp(os.stat(f).st_mtime) == datetime(2001, 2, 3, 4, 5)
    assert window.model.index(0, 4).data() == "2001-02-03 04:05"     # read again from the file
    window.undo()
    assert os.stat(f).st_mtime == before
    assert window.undo_order == [] and not window.undo_btn.isEnabled()


def test_list_from_a_text_file(window, folder, tmp_path):
    window.open_paths([str(folder)])
    window.filter.setText(".mkv")
    window.add_method("list")
    lst = tmp_path / "titles.txt"
    lst.write_text("Pilot\nThe Return\n", encoding="utf-8")
    window.answers["text_file"] = str(lst)
    box = window.editor.inputs["names"]
    box.findChild(type(window.start_btn), None).click()               # FROM A TEXT FILE…
    assert box.box.toPlainText() == "Pilot\nThe Return"
    window.refresh()
    assert column(window, 1) == ["Pilot.mkv", "The Return.mkv", "show.s01e10.mkv"]
    window.methods[0].apply_to = "both"
    window.refresh()
    assert column(window, 1)[0] == "Pilot"


def test_every_new_method_has_an_editor(window):
    for kind in ("trim", "renumber", "list", "list_replace", "timestamp", "attributes", "metadata"):
        window.add_method(kind)
        assert window.editor.title.text() == rename.METHODS[kind].TITLE.upper()
        assert set(window.editor.inputs) >= {f for f, *_ in __import__("pr7h.main_window", fromlist=["SPEC"]).SPEC[kind]}
    assert [a.text() for a in window.method_menu.actions()] == [c.TITLE for c in rename.METHODS.values()]


def test_mode_and_folder_are_remembered(window, qapp):
    set_mode(window, "copy")
    window.output.setText("Backup\\{ext}")
    from pr7h.main_window import MainWindow
    again = MainWindow()
    assert again.batch_mode() == "copy" and again.output.text() == "Backup\\{ext}"
    again.close()
    set_mode(window, "rename")
