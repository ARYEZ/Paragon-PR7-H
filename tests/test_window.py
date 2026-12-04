"""The window, driven the way a person uses it: add files, add methods, read the preview, START BATCH, undo."""
import json
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent

from conftest import names
from pr7h import app, rename


def column(w, c):
    return [w.model.index(r, c).data() for r in range(w.model.rowCount())]


def test_add_a_folder_and_preview(window, folder):
    window.open_paths([str(folder)])
    assert column(window, 0) == ["notes.txt", "show.s01e01.mkv", "show.s01e02.mkv", "show.s01e10.mkv"]  # natural
    window.add_method("replace").find = "."
    window.methods[0].replace = " "
    window.add_method("case")                        # Title Case by default
    window.refresh()
    assert column(window, 1) == ["Notes.txt", "Show S01E01.mkv", "Show S01E02.mkv", "Show S01E10.mkv"]
    assert "4 items" in window.count_label.text() and "4 to rename" in window.count_label.text()
    assert window.start_btn.isEnabled()
    assert window.open_paths([str(folder)]) == 0     # already in the list


def test_subfolders_and_folders_too(window, folder):
    window.recursive.setChecked(True)
    window.with_folders.setChecked(True)
    window.open_paths([str(folder)])
    assert "Extras" in column(window, 0) and "trailer.mp4" in column(window, 0)


def test_start_batch_then_undo(window, folder):
    window.open_paths([str(folder)])
    tv = window.add_method("tv")
    tv.show_name = "Show"
    tv.position = "replace"
    window.filter.setText(".mkv")
    window.refresh()
    assert column(window, 1) == ["Show - S01E01.mkv", "Show - S01E02.mkv", "Show - S01E03.mkv"]
    asked = []
    window.answers["confirm"] = lambda text: asked.append(text) or True
    batch = window.start_batch()
    assert len(batch.renamed) == 3 and "1 filtered-out item is left" in asked[0]
    assert names(folder) == ["Extras", "Show - S01E01.mkv", "Show - S01E02.mkv", "Show - S01E03.mkv", "notes.txt"]
    assert (folder / "Show - S01E03.mkv").read_text() == "show.s01e10.mkv"
    assert column(window, 0) == ["Show - S01E01.mkv", "Show - S01E02.mkv", "Show - S01E03.mkv"]  # the list follows
    assert window.undo_btn.isEnabled()
    window.undo_batch()
    assert names(folder) == ["Extras", "notes.txt", "show.s01e01.mkv", "show.s01e02.mkv", "show.s01e10.mkv"]
    assert not window.undo_btn.isEnabled()


def test_saying_no_renames_nothing(window, folder):
    window.open_paths([str(folder)])
    window.add_method("case").case = "upper"
    window.answers["confirm"] = False
    assert window.start_batch() is None and "notes.txt" in names(folder)


def test_problems_stop_the_batch(window, folder):
    window.open_paths([str(folder / "notes.txt"), str(folder / "show.s01e01.mkv")])
    window.add_method("number").position = "replace"
    window.methods[0].step = 0                        # every file gets "01"
    window.add_method("case").apply_to = "ext"
    window.methods[1].case = "lower"
    m = window.add_method("insert")
    m.text, m.position, m.apply_to = "x", 0, "ext"   # both become 01.xtxt / 01.xmkv: different, no problem
    window.refresh()
    assert not any(window.model.problems)
    window.methods[2].enabled = False
    window.methods[1].apply_to = "both"
    window.methods[1].case = "lower"
    r = window.add_method("replace")
    r.find, r.replace, r.apply_to = r"\..*", ".txt", "both"
    r.regex = True
    window.refresh()
    assert column(window, 5) == ["2 files would get this name"] * 2
    assert not window.start_btn.isEnabled()
    errors = []
    window.answers["error"] = errors.append
    assert window.start_batch() is None and errors and "Nothing was renamed" in errors[0]


def test_the_method_list(window):
    window.add_method("replace")
    window.add_method("case")
    window.add_method("number")
    assert window.method_list.count() == 3 and window.method_list.currentRow() == 2
    assert window.method_list.item(0).text().startswith("1. REPLACE")
    window.move_method(-1)                            # Number above Case
    assert [m.KIND for m in window.methods] == ["replace", "number", "case"] and window.method_list.currentRow() == 1
    window.method_list.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert not window.methods[0].enabled
    window.method_list.setCurrentRow(2)
    window.remove_method()
    assert [m.KIND for m in window.methods] == ["replace", "number"]


def test_the_editor_changes_the_method(window, folder):
    window.open_paths([str(folder / "notes.txt")])
    window.add_method("insert")
    editor = window.editor
    editor.inputs["text"].setText("My ")
    editor.inputs["apply_to"].setCurrentIndex(rename.APPLY_TO.index("name"))
    window.refresh()
    assert column(window, 1) == ["My notes.txt"]
    assert "“My ”" in window.method_list.item(0).text()                      # the list shows the settings
    editor.inputs["from_end"].setChecked(True)
    window.refresh()
    assert column(window, 1) == ["notesMy .txt"]
    window.add_method("case")
    window.editor.inputs["case"].setCurrentIndex(list(rename.CASES).index("upper"))
    window.refresh()
    assert column(window, 1) == ["NOTESMY .txt"]


def test_swap_only_the_selected_files(window, tmp_path):
    for n in ("A - B.txt", "C - D.txt"):
        (tmp_path / n).write_text(n)
    window.open_paths([str(tmp_path / "A - B.txt"), str(tmp_path / "C - D.txt")])
    window.add_method("swap").only_selected = True
    window.refresh()
    assert column(window, 1) == ["A - B.txt", "C - D.txt"]
    sel = window.table.selectionModel()
    sel.select(window.model.index(1, 0), QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
    window.refresh()
    assert column(window, 1) == ["A - B.txt", "D - C.txt"]


def test_remove_clear_and_sort(window, folder):
    window.open_paths([str(folder)])
    window.table.selectRow(0)
    window.remove_selected()
    assert "notes.txt" not in column(window, 0)
    window.sort_by(0)
    window.sort_by(0)                                 # again: reversed
    assert column(window, 0) == ["show.s01e10.mkv", "show.s01e02.mkv", "show.s01e01.mkv"]
    window.clear()
    assert window.model.rowCount() == 0 and not window.start_btn.isEnabled()


def test_presets_and_pyrenamer_import(window, tmp_path):
    window.add_method("replace").find = "_"
    window.answers["preset_name"] = "Underscores"
    path = window.save_preset()
    window.clear_methods()
    window.load_preset(path)
    assert [m.KIND for m in window.methods] == ["replace"] and window.methods[0].find == "_"
    old = Path.home() / ".pyrenamer" / "presets"
    old.mkdir(parents=True)
    (old / "Old one.json").write_text('{"name": "Old one", "case": {"type": "upper"}, "options": {}}')
    (old / "broken.json").write_text("{not json")
    infos = []
    window.answers["info"] = infos.append
    assert window.import_pyrenamer() == 1 and "Imported 1" in infos[-1]
    assert [n for n, _ in rename.list_presets()] == ["Old one", "Underscores"]


def test_export_log(window, folder, tmp_path):
    window.open_paths([str(folder / "notes.txt")])
    window.add_method("case").case = "upper"
    window.start_batch()
    out = tmp_path / "log.csv"
    window.answers["log_file"] = str(out)
    window.export_log()
    assert "NOTES.txt" in out.read_text()


def test_drop_files_from_explorer(window, folder, qapp):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(folder / "notes.txt"))])
    ev = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, data, Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.NoModifier)
    window.table.dropEvent(ev)
    assert column(window, 0) == ["notes.txt"]


def test_one_window_takes_files_from_later_launches(window, folder, wait):
    """Explorer starts PR7-H once per selected file: each later one hands its files to the open window."""
    server = app.listen(window)
    assert server is not None
    # A second process, as Explorer starts one: on Windows a named pipe's write is finished by the thread that owns
    # the socket, so a bare Python thread in this process isn't what really happens (and never delivered there).
    root = str(Path(__file__).resolve().parents[1])
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from PySide6.QtCore import QCoreApplication; "
            "q = QCoreApplication([]); from pr7h import app; sys.exit(0 if app.hand_over([sys.argv[2]]) else 3)")
    proc = subprocess.Popen([sys.executable, "-c", code, root, str(folder / "notes.txt")])
    assert wait(lambda: column(window, 0) == ["notes.txt"], timeout=30)
    assert wait(lambda: proc.poll() is not None, timeout=15)
    assert proc.returncode == 0
    server.close()


def test_command_line():
    paths, new = app.parse(["-new-window", "a.txt", '"b c.txt"'])
    assert new and paths == [os.path.abspath("a.txt"), os.path.abspath("b c.txt")]
    assert app.wants_tags(["--tags", "x"]) and not app.wants_tags(["tags"])     # a folder called "tags" isn't it


def test_tag_with_pr7h_hands_the_album_to_tags(window, tmp_path, wait):
    """Explorer's "Tag with PR7-H" (PR7-L's entry): a later launch with --tags opens the folder in TAGS."""
    import shutil
    album = tmp_path / "Album"
    album.mkdir()
    for n, ext in (("01 a", "flac"), ("02 b", "mp3")):
        shutil.copy(Path(__file__).parent / "data" / f"blank.{ext}", album / f"{n}.{ext}")
    server = app.listen(window)
    root = str(Path(__file__).resolve().parents[1])
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from PySide6.QtCore import QCoreApplication; "
            "q = QCoreApplication([]); from pr7h import app; sys.exit(0 if app.hand_over([sys.argv[2]], 'tags') else 3)")
    proc = subprocess.Popen([sys.executable, "-c", code, root, str(album)])
    assert wait(lambda: len(window.tags.model.rows) == 2, timeout=30)
    assert window.current_section == "tags" and window.tags.folder == str(album)
    assert wait(lambda: proc.poll() is not None, timeout=15) and proc.returncode == 0
    server.close()


def test_finish_switch(window):
    from pr7h import theme
    window.set_finish("aurora")
    assert theme.FINISH == "aurora" and window.acts["finish_aurora"].isChecked()
    window.set_finish("obsidian")


def test_selftest_renames_undoes_and_tags(tmp_path):
    """--selftest (CI runs it with the installed exe): rename + undo, and TAGS' engine writes a tag into a WAV."""
    folder = tmp_path / "Files"
    folder.mkdir()
    for n in ("alpha.txt", "beta.txt"):
        (folder / n).write_text(n)
    out = tmp_path / "out.json"
    root = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "PYTHONPATH": root}
    subprocess.run([sys.executable, "-m", "pr7h", "--selftest", str(folder), str(out)], env=env, timeout=120,
                   cwd=str(tmp_path))
    got = json.loads(out.read_text(encoding="utf-8"))
    assert got["renamed"] == ["ALPHA_01.txt", "BETA_02.txt"] and got["after"] == ["alpha.txt", "beta.txt"]
    assert got["tags"] == "PR7-H selftest" and got["tag_formats_missing"] == []
