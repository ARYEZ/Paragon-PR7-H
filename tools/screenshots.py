"""Screenshots of the real window (offscreen) renaming stand-in files: python tools/screenshots.py OUT_DIR"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

_cfg = Path(tempfile.gettempdir()) / "pr7h_offscreen.json"
_cfg.write_text(json.dumps({"screens": [{"name": "s", "x": 0, "y": 0, "width": 3200, "height": 2200,
                                          "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
os.environ.setdefault("QT_QPA_PLATFORM", f"offscreen:configfile={_cfg}")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
work = Path(tempfile.mkdtemp())
os.environ["PR7H_DATA"] = str(work / "data")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(work / "settings"))
from pr7h import theme  # noqa: E402
from pr7h.main_window import MainWindow, apply_look  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/screenshots")
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
theme.load_fonts()
apply_look(app)
show = work / "The Northern Line" / "Season 1"
show.mkdir(parents=True)
for i, title in enumerate(["pilot", "the.night.shift", "signal.failure", "end.of.the.line", "terminus",
                           "mind.the.gap", "last.train", "northbound"], 1):
    (show / f"the.northern.line.s01e{i:02d}.{title}.720p.WEB-DL.mkv").write_text("x")
(show / "the.northern.line.s01e01.pilot.nfo").write_text("<episodedetails/>")


def settle(sec=0.5):
    end = time.time() + sec
    while time.time() < end:
        app.processEvents(); time.sleep(.02)


def shot(w, name):
    settle(.3)
    w.grab().save(str(out / f"{name}.png"))
    print(out / f"{name}.png")


w = MainWindow()
w.answers.update({"error": lambda t: print("error:", t), "info": None, "confirm": True})
w.resize(1440, 860)
w.show()
w.open_paths([str(show)])
w.filter.setText(".mkv")
rm = w.add_method("replace")
rm.find, rm.replace, rm.regex = r"\.(720p|1080p).*$", "", True
rp = w.add_method("replace")
rp.find, rp.replace = ".", " "
w.add_method("case")
tv = w.add_method("tv")
tv.show_name, tv.position, tv.separator = "The Northern Line", "prefix", " - "
cut = w.add_method("replace")
cut.find, cut.replace, cut.regex = r"The Northern Line S01e\d+ ", "", True
w.methods_changed(select=3)
w.refresh()
shot(w, "main_window")
w.set_finish("aurora")
shot(w, "main_window_aurora")
w.set_finish("obsidian")

# MOVIES: a stand-in library (made-up titles, home-made posters), and the editor with recorded TMDB answers
sys.path.insert(0, str(ROOT / "tests"))
from PIL import Image, ImageDraw  # noqa: E402
from pr7h import keys, media_ui, nfo, scrapers  # noqa: E402
import tmdb_fake  # noqa: E402

lib = work / "Movies"
films = [("Glass Harbour", 2019, (120, 20, 40)), ("The Last Signal", 2021, (40, 30, 70)),
         ("Northbound", 2016, (20, 60, 70)), ("Paper Moons", 2012, (90, 60, 20)), ("Quiet Engines", 2023, (60, 20, 60))]
for i, (title, year, col) in enumerate(films):
    d = lib / f"{title} ({year})"
    d.mkdir(parents=True)
    (d / f"{title}.mkv").write_text("x")
    if i != 3:
        img = Image.new("RGB", (500, 750), col)
        dr = ImageDraw.Draw(img)
        for k in range(0, 750, 6):
            dr.line([(0, k), (500, k)], fill=tuple(min(255, c + k // 8) for c in col))
        img.save(d / "poster.jpg")
        Image.new("RGB", (1280, 720), tuple(c // 2 for c in col)).save(d / "fanart.jpg")
        nfo.write(str(d / f"{title}.nfo"), nfo.movie_nfo({
            "id": 1000 + i, "title": title, "year": str(year), "runtime": 96 + i * 7, "vote_average": 6.8 + i / 5,
            "genres": [["Drama", "Mystery"], ["Science Fiction", "Thriller"], ["Adventure"], ["Romance"],
                       ["Action", "Science Fiction"]][i],
            "overview": "A stand-in plot for the screenshot: a harbour town, a signal nobody can trace, and a "
                        "lighthouse keeper who knows more than she says."}))
media_ui.set_library_folders("movie", [str(lib)])
keys.STORE = "settings"
keys.put("tmdb", "screenshot")
scrapers.fetch = tmdb_fake.FakeWeb()
w.show_section("movies")
settle(1.0)
w.movies.table.selectRow(0)
shot(w, "movies")
w.movies.table.selectRow(3)


def editor(dlg):
    dlg.resize(1360, 860)
    dlg.show()
    settle(1.0)
    if dlg.result_list.count():
        dlg.result_list.setCurrentRow(0)
    settle(1.0)
    shot(dlg, "movie_editor")
    return False


w.answers["dialog"] = editor
w.movies.edit_selected()

from pr7h.artwork_ui import ImageChooser  # noqa: E402
ch = ImageChooser("movie", 603, "poster", "Quiet Engines")
ch.resize(1000, 640)
ch.show()
settle(1.5)
shot(ch, "image_chooser")
ch.close()
w.show_section("renamer")
w.close()
