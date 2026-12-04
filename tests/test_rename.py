"""The renaming methods, the problem checks and running a batch (rename.py, no Qt), on real files."""
import json
import os
from datetime import datetime

import pytest

import sample_files
from conftest import names
from pr7h import rename as r
from pr7h.files import FileItem


def item(tmp_path, name, text="x"):
    p = tmp_path / name
    p.write_text(text)
    return FileItem.of(str(p))


def ctx(i=0, it=None, selected=False):
    return r.Context(i, 10, it or FileItem("/nowhere/x.txt"), selected)


# --------------------------------------------------------------------------- methods
def test_replace():
    assert r.Replace(find=".", replace=" ").transform("show.s01e01", ctx()) == "show s01e01"
    assert r.Replace(find="S01", replace="X").transform("s01 S01", ctx()) == "X X"                 # case ignored
    assert r.Replace(find="S01", replace="X", case_sensitive=True).transform("s01 S01", ctx()) == "s01 X"
    assert r.Replace(find="a", replace="b", occurrence="first").transform("aaa", ctx()) == "baa"
    assert r.Replace(find="a", replace="b", occurrence="last").transform("aaa", ctx()) == "aab"
    assert r.Replace(find=r"(\w+) - (\w+)", replace=r"\2 - \1", regex=True).transform("A - B", ctx()) == "B - A"
    assert r.Replace(find="(", replace="x", regex=True).transform("a(b", ctx()) == "a(b"            # bad pattern
    assert r.Replace(find="a", replace="\\1").transform("a", ctx()) == "\\1"                        # literal text
    assert r.Replace(find="", replace="x").transform("abc", ctx()) == "abc"


def test_remove():
    assert r.Remove(start=0, count=4).transform("The Film", ctx()) == "Film"
    assert r.Remove(count=3, from_end=True).transform("Film-x1", ctx()) == "Film"
    assert r.Remove(start=2, count=2, from_end=True).transform("abcdef", ctx()) == "abef"
    assert r.Remove(count=99).transform("abc", ctx()) == ""
    assert r.Remove(digits=True).transform("a1b22", ctx()) == "ab"
    assert r.Remove(brackets=True).transform("Film (2001) [1080p]", ctx()) == "Film 2001 1080p"
    assert r.Remove(punctuation=True).transform("It's, done!", ctx()) == "Its done"
    assert r.Remove(all_special=True).transform("a#b - c@d", ctx()) == "ab - cd"


def test_insert():
    assert r.Insert(text="New ", position=0).transform("Film", ctx()) == "New Film"
    assert r.Insert(text="!", position=0, from_end=True).transform("Film", ctx()) == "Film!"
    assert r.Insert(text="-", position=2, from_end=True).transform("Film", ctx()) == "Fi-lm"
    assert r.Insert(text="x", position=99).transform("ab", ctx()) == "abx"


def test_case():
    assert r.Case(case="title").transform("it's HERE's the end", ctx()) == "It's Here's The End"
    assert r.Case(case="sentence").transform("hELLO World", ctx()) == "Hello world"
    assert r.Case(case="upper").transform("ab", ctx()) == "AB"
    assert r.Case(case="swap").transform("aB", ctx()) == "Ab"


def test_number_and_tv():
    n = r.Number(start=1, step=1, padding=3, position="prefix", separator=" ")
    assert [n.transform("x", ctx(i)) for i in range(3)] == ["001 x", "002 x", "003 x"]
    assert r.Number(position="replace", padding=0, start=5, step=5).transform("x", ctx(2)) == "15"
    tv = r.TVShow(season=2, episode_start=1, position="replace")
    assert tv.transform("x", ctx(4)) == "S02E05"
    tv = r.TVShow(season=1, max_episodes=10, position="replace", format="0x00")
    assert [tv.transform("x", ctx(i)) for i in (0, 9, 10, 23)] == ["1x01", "1x10", "2x01", "3x04"]
    tv = r.TVShow(show_name="Show", position="prefix")
    assert tv.transform("Pilot", ctx()) == "Show - S01E01 - Pilot"
    assert r.TVShow(format="Season 0 Episode 0", position="replace").transform("x", ctx(1)) == "Season 1 Episode 2"


def test_datetime(tmp_path):
    it = item(tmp_path, "a.txt")
    os.utime(it.path, (0, datetime(2020, 5, 6, 7, 8).timestamp()))
    it.forget_metadata()
    assert r.DateTime(format="%Y-%m-%d", source="modified").transform("a", ctx(0, it)) == "2020-05-06_a"
    assert r.DateTime(format="%H:%M", position="suffix", separator=" ").transform("a", ctx(0, it)) == "a 07-08"
    photo = FileItem.of(str(sample_files.jpeg(tmp_path / "p.jpg", taken="2019:01:02 03:04:05")))
    assert r.DateTime(source="taken", format="%Y%m%d", position="replace").transform("p", ctx(0, photo)) == "20190102"


def test_metadata_from_real_tags(tmp_path):
    song = FileItem.of(str(sample_files.mp3(tmp_path / "x.mp3", artist="Low Tide", title="Evening",
                                            tracknumber="3/12", date="2021-04-01")))
    m = r.Metadata(template="{track:2} {artist} - {title} ({year})")
    assert m.transform("x", ctx(0, song)) == "03 Low Tide - Evening (2021)"
    bare = FileItem.of(str(sample_files.mp3(tmp_path / "bare.mp3")))
    assert m.transform("bare", ctx(0, bare)) == "bare"                       # a tag missing: the fallback
    assert r.Metadata(template="{artist}/{title}").transform("x", ctx(0, song)) == "Low Tide_Evening"
    photo = FileItem.of(str(sample_files.jpeg(tmp_path / "p.jpg", model="X100")))
    assert r.Metadata(template="{model} {width}x{height}").transform("p", ctx(0, photo)) == "X100 64x48"


def test_swap():
    assert r.Swap().transform("Artist - Title", ctx()) == "Title - Artist"
    assert r.Swap(delimiter="_").transform("a_b_c", ctx()) == "c_b_a"
    assert r.Swap(only_selected=True).transform("A - B", ctx(selected=False)) == "A - B"
    assert r.Swap(only_selected=True).transform("A - B", ctx(selected=True)) == "B - A"


def test_apply_to_name_extension_or_both(tmp_path):
    it = item(tmp_path, "My Film.MKV")
    assert r.new_name(it, [r.Case(case="lower")], 0, 1) == "my film.MKV"
    assert r.new_name(it, [r.Case(case="lower", apply_to="ext")], 0, 1) == "My Film.mkv"
    assert r.new_name(it, [r.Case(case="lower", apply_to="both")], 0, 1) == "my film.mkv"
    assert r.new_name(it, [r.Replace(find="mkv", replace="mp4", apply_to="ext")], 0, 1) == "My Film.mp4"
    d = tmp_path / "Folder.With.Dots"
    d.mkdir()
    folder = FileItem.of(str(d))
    assert r.new_name(folder, [r.Replace(find=".", replace=" ")], 0, 1) == "Folder With Dots"   # no extension
    off = r.Case(case="upper", enabled=False)
    assert r.new_name(it, [off], 0, 1) == "My Film.MKV"


def test_methods_in_order(tmp_path):
    items = [item(tmp_path, f"show.s01e0{i}.mkv") for i in (1, 2)]
    methods = [r.Replace(find=".", replace=" "), r.Case(case="title"),
               r.TVShow(show_name="Show", position="replace")]
    assert r.preview(items, methods) == ["Show - S01E01.mkv", "Show - S01E02.mkv"]


# --------------------------------------------------------------------------- problems
def test_problems(tmp_path):
    a, b, c = item(tmp_path, "a.txt"), item(tmp_path, "b.txt"), item(tmp_path, "c.txt")
    (tmp_path / "taken.txt").write_text("someone else's")
    probs = r.problems([a, b, c], ["same.txt", "same.txt", "taken.txt"])
    assert probs[0] == probs[1] == "2 files would get this name"
    assert probs[2] == "A file with this name is already there"
    assert r.problems([a, b], ["b.txt", "a.txt"]) == [None, None]                 # a swap is fine
    assert r.problems([a, b], ["b.txt", "b.txt"])[0] == "“b.txt” is in the batch but keeps its name"
    assert r.problems([a], ["A.TXT"]) == [None]                                   # only the case changes
    assert "empty" in r.problems([a], [""])[0]
    assert "allow" in r.problems([a], ["a:b.txt"])[0]
    assert "dot" in r.problems([a], ["a."])[0]
    assert "keeps for itself" in r.problems([a], ["CON.txt"])[0]


# --------------------------------------------------------------------------- running and undoing
def test_run_and_undo(tmp_path):
    items = [item(tmp_path, n, n) for n in ("a.txt", "b.txt", "c.txt")]
    batch = r.run([(it.path, str(tmp_path / n)) for it, n in zip(items, ("1.txt", "2.txt", "3.txt"))])
    assert names(tmp_path) == ["1.txt", "2.txt", "3.txt"] and not batch.errors
    assert (tmp_path / "2.txt").read_text() == "b.txt"
    back = r.undo(batch)
    assert names(tmp_path) == ["a.txt", "b.txt", "c.txt"] and batch.undone and len(back.renamed) == 3


def test_swaps_chains_and_case_only(tmp_path):
    a, b, c = (item(tmp_path, n, n) for n in ("a.txt", "b.txt", "c.txt"))
    # a -> b, b -> c, c -> a: every target is held by another file of the batch
    batch = r.run([(a.path, b.path), (b.path, c.path), (c.path, a.path)])
    assert not batch.errors and names(tmp_path) == ["a.txt", "b.txt", "c.txt"]
    assert [(tmp_path / n).read_text() for n in ("a.txt", "b.txt", "c.txt")] == ["c.txt", "a.txt", "b.txt"]
    assert not [n for n in os.listdir(tmp_path) if n.startswith(".pr7h-")]     # no temporary names left
    r.undo(batch)
    assert [(tmp_path / n).read_text() for n in ("a.txt", "b.txt", "c.txt")] == ["a.txt", "b.txt", "c.txt"]
    batch = r.run([(a.path, str(tmp_path / "A.TXT"))])
    assert not batch.errors and names(tmp_path) == ["A.TXT", "b.txt", "c.txt"]


def test_a_failure_leaves_the_file_and_carries_on(tmp_path):
    a, b = item(tmp_path, "a.txt"), item(tmp_path, "b.txt")
    (tmp_path / "exists.txt").write_text("keep me")
    batch = r.run([(a.path, str(tmp_path / "exists.txt")), (b.path, str(tmp_path / "new.txt"))])
    assert batch.errors[0][0] == a.path and "already there" in batch.errors[0][1]
    assert names(tmp_path) == ["a.txt", "exists.txt", "new.txt"]
    assert (tmp_path / "exists.txt").read_text() == "keep me"                   # never overwritten

    def flaky(src, dst):
        if dst.endswith("c.txt"):
            raise PermissionError(13, "in use")
        os.rename(src, dst)
    x, y = item(tmp_path, "x.txt", "x"), item(tmp_path, "y.txt", "y")
    # x <-> y with step 2 failing for the file going to... c.txt: the swap partner goes through, x stays as x
    batch = r.run([(x.path, str(tmp_path / "c.txt")), (y.path, str(tmp_path / "z.txt"))], rename=flaky)
    assert "refused" in batch.errors[0][1] and (tmp_path / "x.txt").read_text() == "x"
    assert (tmp_path / "z.txt").read_text() == "y"


def test_history_survives_a_restart(tmp_path):
    it = item(tmp_path, "a.txt")
    h = r.History(tmp_path / "h.json")
    h.add(r.run([(it.path, str(tmp_path / "b.txt"))]))
    h.add(r.Batch())                                                            # nothing renamed: not kept
    h2 = r.History(tmp_path / "h.json")
    assert len(h2.batches) == 1 and h2.last_undoable().renamed[0][1] == str(tmp_path / "b.txt")
    r.undo(h2.last_undoable())
    h2.save()
    assert r.History(tmp_path / "h.json").last_undoable() is None and names(tmp_path) == ["a.txt", "h.json"]


def test_export_log(tmp_path):
    it = item(tmp_path, "a.txt")
    batch = r.run([(it.path, str(tmp_path / "b.txt"))])
    batch.errors.append(("/x/c.txt", "Windows refused"))
    for ext in ("txt", "csv", "json"):
        out = tmp_path / f"log.{ext}"
        r.export_log([batch], str(out))
        text = out.read_text(encoding="utf-8")
        assert "b.txt" in text and "Windows refused" in text
    assert json.loads((tmp_path / "log.json").read_text())[0]["renamed"][0][0].endswith("a.txt")


# --------------------------------------------------------------------------- presets
def test_presets_round_trip(tmp_path):
    methods = [r.Replace(find=".", replace=" ", apply_to="both"), r.Case(case="upper", enabled=False),
               r.TVShow(season=3, show_name="Show")]
    path = r.save_preset("My: preset", methods, tmp_path)
    assert path.name == "My_ preset.json"
    back = r.load_preset(path)
    assert [m.to_dict() for m in back] == [m.to_dict() for m in methods]
    assert r.list_presets(tmp_path) == [("My: preset", path)]
    data = json.loads(path.read_text())
    data["methods"].append({"kind": "from-the-future"})
    data["methods"][0]["unknown"] = 1
    data["methods"][0]["apply_to"] = "nonsense"
    path.write_text(json.dumps(data))
    loaded = r.load_preset(path)
    assert len(loaded) == 3 and loaded[0].apply_to == "name"


def test_pyrenamer_presets_convert():
    """A preset saved by the original PyRenamer (paragon_publisher.py) renames the same way here."""
    state = {"replace": {"find": ".", "replace": " ", "regex": False, "case_sensitive": True},
             "remove": {"start": "0", "count": "0", "from_end": False, "digits": False, "spaces": False,
                        "illegal": False, "brackets": True, "punctuation": False, "all_special": False},
             "insert": {"text": "", "position": "0", "from_end": False},
             "case": {"type": "title"},
             "number": {"enabled": False, "start": "1", "step": "1", "padding": "2", "position": "suffix",
                        "separator": "_"},
             "tv": {"enabled": True, "season": "2", "episode_start": "1", "episode_step": "1",
                    "max_episodes": "0", "format": "S00E00", "separator": " - ", "position": "prefix",
                    "include_show": True, "show_name": "Show"},
             "datetime": {"enabled": False}, "metadata": {"enabled": False},
             "swap": {"enabled": True, "delimiter": " - "},
             "options": {"include_extension": False, "include_folders": False},
             "name": "Old", "created": "2025-01-01T00:00:00"}
    methods = r.from_pyrenamer(state)
    assert [m.KIND for m in methods] == ["replace", "remove", "case", "tv", "swap"]
    assert methods[3].season == 2 and methods[3].show_name == "Show" and methods[4].only_selected
    it = FileItem("/x/my.film (2001).mkv")
    assert r.new_name(it, methods[:4], 0, 1) == "Show - S02E01 - My Film 2001.mkv"


@pytest.mark.parametrize("kind", list(r.METHODS))
def test_every_method_has_a_summary_and_round_trips(kind):
    m = r.METHODS[kind]()
    assert isinstance(m.summary(), str) and m.summary()
    assert r.method_from(m.to_dict()) == m
