"""Stage 9: the rest of Advanced Renamer's methods (New Name's tags, Trim, Renumber, List, List Replace, Set Dates,
Set Attributes) and its Copy / Move batch modes, with Undo, on real files in temp folders."""
import os
import sys
from datetime import datetime

import pytest

import sample_files
from pr7h import rename as r
from pr7h.files import FileItem


def item(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return FileItem.of(str(path))


def ctx(i=0, it=None):
    return r.Context(i, 10, it or FileItem("/nowhere/x.txt"))


# --------------------------------------------------------------------------- name methods
def test_new_name_tags(tmp_path):
    (tmp_path / "Trip" / "Day 1").mkdir(parents=True)
    photo = FileItem.of(str(sample_files.jpeg(tmp_path / "Trip" / "Day 1" / "IMG_1.jpg", taken="2023:05:06 07:08:09")))
    m = r.Metadata(template="{taken:%Y-%m-%d %H.%M} {folder} {n:3}")
    assert m.transform(photo.stem, ctx(4, photo)) == "2023-05-06 07.08 Day 1 005"
    assert r.Metadata(template="{folder2} - {original}.{ext}").transform("IMG_1", ctx(0, photo)) == "Trip - IMG_1.jpg"
    song = FileItem.of(str(sample_files.mp3(tmp_path / "s.mp3", artist="AC/DC", title="Back")))
    assert r.Metadata(template="{artist} - {title}").transform("s", ctx(0, song)) == "AC_DC - Back"   # value cleaned
    assert r.Metadata(template="{album} x", fallback="{n:2} {original}").transform("s", ctx(1, song)) == "02 s"
    assert r.Metadata.TITLE == "New Name" and r.Metadata.KIND == "metadata"                       # presets still load


def test_trim():
    assert r.Trim().transform(" _Film   (2001)_. ", ctx()) == "Film (2001)"
    assert r.Trim(where="end", collapse=False).transform("_a  b_", ctx()) == "_a  b"
    assert r.Trim(chars="", max_length=4).transform("abcdefg", ctx()) == "abcd"
    assert r.Trim(max_length=5).transform("abcd efg", ctx()) == "abcd"                 # no space left at the end


def test_renumber():
    assert r.Renumber(padding=3).transform("Episode 7 of 12", ctx()) == "Episode 007 of 12"
    assert r.Renumber(which=1, from_end=True, change=10).transform("Disc 1 Track 3", ctx()) == "Disc 1 Track 13"
    assert r.Renumber(which=0, change=-1).transform("01-02", ctx()) == "00-01"
    assert r.Renumber(which=0, change=-5).transform("3", ctx()) == "0"                  # never below zero
    assert r.Renumber(which=5).transform("1 2", ctx()) == "1 2"                         # no fifth number
    assert r.Renumber(change=1).transform("09", ctx()) == "10" and r.Renumber(change=1).transform("x", ctx()) == "x"


def test_list_and_list_replace():
    m = r.ListNames(names="Intro\n\nOutro\n")
    assert [m.transform(f"t{i}", ctx(i)) for i in range(4)] == ["Intro", "t1", "Outro", "t3"]
    assert m.summary() == "2 names"
    lr = r.ListReplace(pairs="feat. | ft.\n_ | \nnot a pair\n & | and ")
    assert lr.table() == [("feat.", "ft."), ("_", ""), ("&", "and")]
    assert lr.transform("A_B feat. C & D", ctx()) == "AB ft. C and D"
    assert r.ListReplace(pairs="a|\\1").transform("a", ctx()) == "\\1"                   # literal text
    assert r.ListReplace(pairs="A|b", case_sensitive=True).transform("aA", ctx()) == "ab"


def test_date_in_name():
    assert r.date_in_name("IMG_20240131_142501.jpg") == datetime(2024, 1, 31, 14, 25, 1)
    assert r.date_in_name("2024-01-31 14.25 party") == datetime(2024, 1, 31, 14, 25)
    assert r.date_in_name("VID-20240131-WA0003.mp4") == datetime(2024, 1, 31)
    assert r.date_in_name("Track 12345678") is None and r.date_in_name("20241399") is None


# --------------------------------------------------------------------------- the plan
def test_plan_and_check_copy_move(tmp_path):
    a = item(tmp_path / "in" / "a.txt")
    b = item(tmp_path / "in" / "b.txt")
    out = tmp_path / "out"
    steps = r.plan([a, b], [r.Case(case="upper")], "move", str(out / "{folder}"))
    assert [s.target for s in steps] == [str(out / "in" / "A.txt"), str(out / "in" / "B.txt")]
    assert r.check(steps, "move") == [None, None]
    rel = r.plan([a], [], "copy", "Backup\\{ext}")                           # relative: inside the file's folder
    assert rel[0].target == os.path.join(a.folder, "Backup", "txt", "a.txt")
    assert r.plan([a], [], "copy", "")[0].moves is False                      # no folder, no new name: nothing to do
    (tmp_path / "in" / "Backup").mkdir()
    same = r.plan([a, b], [r.Replace(find="b", replace="a")], "copy", str(out))
    assert r.check(same, "copy") == ["2 files would get this name"] * 2
    item(out / "a.txt")
    assert r.check(r.plan([a], [], "copy", str(out)), "copy") == ["A file with this name is already there"]
    assert r.check(r.plan([a], [], "move", str(tmp_path / "bad?")), "move")[0].startswith("The folder “bad?”")
    folder = FileItem.of(str(tmp_path / "in"))
    assert r.check(r.plan([folder], [], "move", "{original}"), "move") == ["A folder can't go inside itself"]


def test_missing_tag_leaves_no_empty_folder(tmp_path):
    song = FileItem.of(str(sample_files.mp3(tmp_path / "s.mp3", artist="Ana", title="T")))
    st = r.plan([song], [], "move", str(tmp_path / "Music" / "{artist}" / "{album}"))[0]
    assert st.target == str(tmp_path / "Music" / "Ana" / "s.mp3")


def test_move_into_new_folders_and_undo(tmp_path):
    files = [item(tmp_path / "in" / n) for n in ("1.txt", "2.txt")]
    steps = r.plan(files, [], "move", str(tmp_path / "out" / "deep"))
    batch = r.execute(steps, "move")
    assert sorted(os.listdir(tmp_path / "out" / "deep")) == ["1.txt", "2.txt"] and not batch.errors
    assert batch.made_dirs == [str(tmp_path / "out"), str(tmp_path / "out" / "deep")]
    back = r.undo(batch)
    assert sorted(os.listdir(tmp_path / "in")) == ["1.txt", "2.txt"] and not back.errors
    assert not (tmp_path / "out").exists()                                    # the folders it made, gone again
    assert sorted(o for o, _ in back.renamed) == sorted(n for _, n in batch.renamed)


def test_move_across_drives_falls_back_to_copy_and_delete(tmp_path, monkeypatch):
    f = item(tmp_path / "a.txt", "data")
    real = os.rename

    def no_cross(src, dst):
        if os.path.dirname(src) != os.path.dirname(dst):
            raise OSError(r.errno.EXDEV, "Invalid cross-device link")
        real(src, dst)
    monkeypatch.setattr(r.os, "rename", no_cross)
    batch = r.execute(r.plan([f], [], "move", str(tmp_path / "other")), "move")
    assert (tmp_path / "other" / "a.txt").read_text() == "data" and not (tmp_path / "a.txt").exists()
    assert batch.renamed and not batch.errors


def test_copy_keeps_originals_and_undo_deletes_only_unchanged_copies(tmp_path):
    files = [item(tmp_path / "in" / n, n) for n in ("a.txt", "b.txt")]
    batch = r.execute(r.plan(files, [r.Insert(text="copy of ")], "copy", str(tmp_path / "out")), "copy")
    assert sorted(os.listdir(tmp_path / "in")) == ["a.txt", "b.txt"]
    assert sorted(os.listdir(tmp_path / "out")) == ["copy of a.txt", "copy of b.txt"]
    assert batch.mode == "copy" and len(batch.copied) == 2 and not batch.renamed
    (tmp_path / "out" / "copy of b.txt").write_text("edited since, and longer")
    back = r.undo(batch)
    assert os.listdir(tmp_path / "out") == ["copy of b.txt"]                  # the edited copy is kept ...
    assert back.errors == [(str(tmp_path / "out" / "copy of b.txt"), "The copy changed after it was made: it was kept")]
    assert sorted(os.listdir(tmp_path / "in")) == ["a.txt", "b.txt"]          # ... and the originals never moved


def test_copy_a_folder(tmp_path):
    d = tmp_path / "Album"
    item(d / "01.mp3")
    batch = r.execute(r.plan([FileItem.of(str(d))], [], "copy", str(tmp_path / "Backup")), "copy")
    assert (tmp_path / "Backup" / "Album" / "01.mp3").exists() and (d / "01.mp3").exists()
    r.undo(batch)
    assert not (tmp_path / "Backup").exists() and (d / "01.mp3").exists()


# --------------------------------------------------------------------------- dates and attributes
def test_set_dates_from_exif_and_name_then_undo(tmp_path):
    photo = FileItem.of(str(sample_files.jpeg(tmp_path / "p.jpg", taken="2020:02:03 04:05:06")))
    named = item(tmp_path / "IMG_20190101_120000.jpg")
    old = {p: os.stat(p).st_mtime for p in (photo.path, named.path)}
    m1 = r.Timestamp(source="taken")
    steps = r.plan([photo, named], [m1], "rename")
    assert steps[0].times == {"modified": datetime(2020, 2, 3, 4, 5, 6)} and steps[1].times == {}   # no EXIF: left
    steps = r.plan([photo, named], [r.Timestamp(source="name", shift_minutes=-60)], "rename")
    assert steps[1].times == {"modified": datetime(2019, 1, 1, 11, 0)}
    batch = r.execute(r.plan([photo, named], [m1, r.Timestamp(source="name")], "rename"), "rename")
    assert datetime.fromtimestamp(os.stat(photo.path).st_mtime) == datetime(2020, 2, 3, 4, 5, 6)
    assert datetime.fromtimestamp(os.stat(named.path).st_mtime) == datetime(2019, 1, 1, 12, 0)
    assert len(batch.changed) == 2 and batch.did_something and not batch.renamed
    r.undo(batch)
    assert {p: os.stat(p).st_mtime for p in (photo.path, named.path)} == old


def test_set_dates_already_right_is_no_change(tmp_path):
    f = item(tmp_path / "a.txt")
    when = datetime(2021, 6, 1, 8, 0)
    os.utime(f.path, (when.timestamp(), when.timestamp()))
    f.forget_metadata()
    assert r.plan([f], [r.Timestamp(source="custom", custom="2021-06-01 08:00")])[0].changes_file is False


def test_created_date_and_hidden_are_windows_only_here(tmp_path):
    f = item(tmp_path / "a.txt")
    steps = r.plan([f], [r.Timestamp(source="custom", custom="2020-01-01", set_created=True, set_modified=False),
                         r.Attributes(hidden="set")])
    batch = r.execute(steps)
    if sys.platform == "win32":
        assert not batch.errors and r.get_attrs(f.path)["hidden"]
        assert datetime.fromtimestamp(os.stat(f.path).st_birthtime).date() == datetime(2020, 1, 1).date()
        r.undo(batch)
        assert not r.get_attrs(f.path)["hidden"]
    else:
        assert batch.errors == [(f.path, "Only Windows lets a file's created date be set")]


def test_read_only_set_with_dates_and_undone(tmp_path):
    f = item(tmp_path / "a.txt")
    old_mtime = os.stat(f.path).st_mtime
    batch = r.execute(r.plan([f], [r.Timestamp(source="custom", custom="2001-02-03 04:05"),
                                   r.Attributes(read_only="set")]))
    assert r.get_attrs(f.path)["readonly"] and not batch.errors
    assert datetime.fromtimestamp(os.stat(f.path).st_mtime) == datetime(2001, 2, 3, 4, 5)
    r.undo(batch)
    assert not r.get_attrs(f.path)["readonly"] and os.stat(f.path).st_mtime == old_mtime
    # a file that was read-only already gets its dates and stays read-only, before and after Undo
    r.set_attrs(f.path, readonly=True)
    f.forget_metadata()
    b2 = r.execute(r.plan([f], [r.Timestamp(source="custom", custom="2002-02-02")]))
    assert r.get_attrs(f.path)["readonly"] and not b2.errors
    r.undo(b2)
    assert r.get_attrs(f.path)["readonly"] and os.stat(f.path).st_mtime == old_mtime
    r.set_attrs(f.path, readonly=False)


def test_history_keeps_the_new_batches(tmp_path):
    f = item(tmp_path / "in" / "a.txt")
    batch = r.execute(r.plan([f], [], "move", str(tmp_path / "out")), "move")
    h = r.History(tmp_path / "h.json")
    h.add(batch)
    again = r.History(tmp_path / "h.json").last_undoable()
    assert (again.mode, again.renamed, again.made_dirs) == ("move", batch.renamed, batch.made_dirs)
    r.undo(again)
    assert (tmp_path / "in" / "a.txt").exists() and not (tmp_path / "out").exists()
    only_dates = r.execute(r.plan([FileItem.of(str(tmp_path / "in" / "a.txt"))],
                                  [r.Timestamp(source="custom", custom="2010-10-10")]))
    h.add(only_dates)
    assert h.last_undoable() is only_dates                                     # a dates-only batch counts too


def test_export_log_lists_copies_and_changes(tmp_path):
    f = item(tmp_path / "a.txt")
    c = r.execute(r.plan([f], [], "copy", str(tmp_path / "c")), "copy")
    d = r.execute(r.plan([f], [r.Timestamp(source="custom", custom="2010-10-10")]))
    r.export_log([c, d], str(tmp_path / "log.csv"))
    text = (tmp_path / "log.csv").read_text()
    assert "copied" in text and "changed" in text


def test_copy_never_changes_the_original(tmp_path):
    f = item(tmp_path / "a.txt")
    before = os.stat(f.path).st_mtime
    stamp = r.Timestamp(source="custom", custom="2001-01-01")
    assert r.plan([f], [stamp], "copy", "")[0].changes_file is False          # no copy made: nothing planned
    forced = r.Step(f, f.path, times={"modified": datetime(2001, 1, 1)})      # even a hand-made step
    batch = r.execute([forced], "copy")
    assert os.stat(f.path).st_mtime == before and not batch.did_something


def test_windows_paths_keep_their_folder(monkeypatch):
    """With Windows' path rules (ntpath, on any system): os.path.join(r"C:\\x", "a:b.txt") is "a:b.txt" (a: read as a
    drive), which once hid a colon from the problem check. Names and folder parts are joined as text instead."""
    import ntpath
    import types
    win = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")})
    win.path, win.sep = ntpath, "\\"
    monkeypatch.setattr(r, "os", win)
    it = types.SimpleNamespace(path=r"C:\x\a.txt", name="a.txt", stem="a", ext="txt", folder="C:\\x", is_dir=False,
                               metadata={})
    assert r._join("C:\\x", "a:b.txt") == r"C:\x\a:b.txt" and r._join("C:\\", "a.txt") == r"C:\a.txt"
    assert "allow" in r.problems([it], ["a:b.txt"])[0]
    c = r.Context(0, 1, it)
    assert r.target_folder(r"D:\Photos\{ext}", c) == r"D:\Photos\txt"
    assert r.target_folder(r"Sorted:old\{ext}", c) == r"C:\x\Sorted:old\txt"       # inside the file's own folder ...
    step = r.Step(it, r"C:\x\Sorted:old\a.txt")
    assert r.check([step], "move")[0].startswith("The folder “Sorted:old”")          # ... and refused, not a drive
