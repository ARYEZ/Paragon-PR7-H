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

# stage 9: photos given dated names and moved into year / month folders, their dates set from the camera
import sample_files  # noqa: E402
from pr7h import rename as _rename  # noqa: E402
cam = work / "Camera import"
cam.mkdir()
for i, day in enumerate(["2024:03:09 10:15:02", "2024:03:09 10:16:40", "2024:04:21 18:02:11", "2024:04:21 18:05:57",
                         "2024:06:02 07:44:30", "2024:07:14 21:12:09"]):
    sample_files.jpeg(cam / f"DSC_{4410 + i * 3}.JPG", taken=day, model="Paragon X1")
for m in list(w.methods):
    w.methods.remove(m)
w.items.clear()
w.filter.setText("")
w.open_paths([str(cam)])
nn = w.add_method("metadata")
nn.template = "{taken:%Y-%m-%d %H.%M.%S} {model}"
w.add_method("case").case = "lower"
w.methods[-1].apply_to = "ext"
w.add_method("timestamp")
w.mode.setCurrentIndex(list(_rename.MODES).index("move"))
w.output.setText(str(work / "Photos" / "{taken:%Y}" / "{taken:%m}"))
w.methods_changed(select=2)
w.refresh()
shot(w, "batch_modes")
w.mode.setCurrentIndex(0)
w.output.setText("")

# MOVIES: a stand-in library (made-up titles, home-made posters), and the editor with recorded TMDB answers
sys.path.insert(0, str(ROOT / "tests"))
from PIL import Image, ImageDraw  # noqa: E402
from pr7h import keys, media_ui, nfo, scrapers, settings  # noqa: E402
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
        land = Image.new("RGB", (1000, 562), tuple(min(255, c + 40) for c in col))       # Kodi's landscape: 16:9
        ImageDraw.Draw(land).rectangle([60, 380, 940, 470], fill=(250, 248, 245))
        land.save(d / "landscape.jpg")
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

# TV SHOWS: a stand-in show (the editor finds the recorded show)
tvlib = work / "TV"
for title, year, n in (("The Northern Line", 2022, 8), ("Harbour Lights", 2019, 6)):
    for season in (1, 2):
        sd = tvlib / f"{title} ({year})" / f"Season {season}"
        sd.mkdir(parents=True)
        for e in range(1, n + 1):
            (sd / f"{title.lower().replace(' ', '.')}.s{season:02d}e{e:02d}.mkv").write_text("x")
    Image.new("RGB", (500, 750), (30, 40, 90)).save(tvlib / f"{title} ({year})" / "poster.jpg")
    land = Image.new("RGB", (1000, 562), (60, 70, 120))
    ImageDraw.Draw(land).rectangle([60, 380, 940, 470], fill=(250, 248, 245))
    land.save(tvlib / f"{title} ({year})" / "landscape.jpg")
    Image.new("RGB", (1280, 720), (20, 26, 60)).save(tvlib / f"{title} ({year})" / "fanart.jpg")
nfo.write(str(tvlib / "Harbour Lights (2019)" / "tvshow.nfo"), nfo.tvshow_nfo({
    "id": 1399, "title": "Harbour Lights", "year": "2019", "status": "Ended", "genres": ["Drama"],
    "networks": ["Channel 7"], "overview": "A stand-in plot: a harbour, its lights, and the people who keep them on."}))
media_ui.set_library_folders("tv", [str(tvlib)])
w.show_section("tv")
settle(1.0)
w.tv.tree.expandAll()
w.tv.tree.setCurrentItem(w.tv.tree.topLevelItem(0))
shot(w, "tv")


def tv_editor(dlg):
    dlg.resize(1440, 900)
    dlg.show()
    settle(1.5)
    dlg.tabs.setCurrentIndex(2)
    settle(.5)
    shot(dlg, "tv_editor")
    return False


w.answers["dialog"] = tv_editor
w.tv.edit_selected()

# MUSIC: stand-in albums of real (silent) MP3s
from sample_files import mp3  # noqa: E402
mlib = work / "Music"
for artist, album, songs, col in (("The Signals", "Night Drive", ["Ignition", "Long Road Home", "Lights Out", "Static",
                                                                   "Harbour Wall", "Northbound"], (150, 30, 50)),
                                  ("Glass Harbour", "Paper Moons", ["Tide", "Lantern", "Salt"], (30, 60, 110))):
    ad = mlib / artist / album
    ad.mkdir(parents=True)
    for i, song in enumerate(songs, 1):
        mp3(ad / f"{i:02d} {song}.mp3", seconds=2, title=song, artist=artist, album=album, tracknumber=str(i),
            date="2021", genre="Electronic")
    img = Image.new("RGB", (500, 500), col)
    ImageDraw.Draw(img).ellipse((120, 120, 380, 380), outline=(240, 120, 40), width=12)
    img.save(ad / "cover.jpg")
    Image.new("RGB", (1280, 720), tuple(c // 2 for c in col)).save(ad.parent / "fanart.jpg")   # the artist's
    land = Image.new("RGB", (1000, 562), tuple(min(255, c + 40) for c in col))
    ImageDraw.Draw(land).text((40, 470), artist.upper(), fill=(250, 245, 240))
    land.save(ad.parent / "landscape.jpg")
media_ui.set_library_folders("music", [str(mlib)])
w.show_section("music")
settle(1.5)
w.music.artist_list.setCurrentRow(1)
settle(1.0)
shot(w, "music")
from pr7h.music_ui import TagEditor  # noqa: E402
te = TagEditor(sorted(str(p) for p in (mlib / "The Signals" / "Night Drive").glob("*.mp3")), w)
from pr7h import tags as _tags  # noqa: E402
te.set_cover((mlib / "The Signals" / "Night Drive" / "cover.jpg").read_bytes())
te.resize(1100, 760)
te.show()
settle(.5)
shot(te, "tag_editor")
te.close()

# TAGS (PR7-L's Mp3tag-style editor, 0.8.0): the album in the grid, two tracks selected, the panel showing < keep >
for f in (mlib / "The Signals" / "Night Drive").glob("*.mp3"):
    _tags.write_cover(str(f), (mlib / "The Signals" / "Night Drive" / "cover.jpg").read_bytes())
w.tags._restored = True
w.show_section("tags")
w.tags.load([str(mlib / "The Signals" / "Night Drive")])
from PySide6.QtCore import QItemSelectionModel  # noqa: E402
for r in (1, 2):
    w.tags.view.selectionModel().select(w.tags.model.index(r, 0),
                                        QItemSelectionModel.Select | QItemSelectionModel.Rows)
settle(.8)
shot(w, "tags")

fl = work / "Holiday"
(fl / "Clips").mkdir(parents=True)
for n, size in (("beach day.mp4", 48_000_000), ("sunset.jpg", 2_400_000), ("harbour.jpg", 3_100_000),
                ("itinerary.pdf", 180_000), ("notes.txt", 4_000), ("campfire song.mp3", 6_200_000)):
    with open(fl / n, "wb") as fh:
        fh.truncate(size)
for n in ("boat 01.mkv", "boat 02.mkv", "boat 10.mkv"):
    with open(fl / "Clips" / n, "wb") as fh:
        fh.truncate(120_000_000)
settings.set("files_folder", str(fl))
settings.set("files_subfolders", True)
w.files.folder = str(fl)
w.files.path_label.setText(str(fl))
w.files.subfolders.setChecked(True)
w.show_section("files")
settle(1.0)
w.files.model.tick_all(True)
w.files.model.toggle(3)
settle(.3)
shot(w, "files")

w.show_section("harvester")
hv = w.harvester
hv.source.setText(str(work / "Downloads"))
hv.dest.setText(str(work / "TV"))
hv.genre.setCurrentText("Music")
hv.channel.setText("@thesignals")
hv.urls.setPlainText("https://www.youtube.com/@thesignals/videos")
hv.env_label.setText("✓ tools OK · yt-dlp 2026.11.01")
for line in ("Found 3 video file(s) in Downloads", "[1/3] The Signals - Ignition [abcdefghijk].mkv",
             "New show: The Signals", "Ignition [abcdefghijk].mkv → The Signals/01x01 - Ignition - The Signals - "
             "Music - 1080 - 2 - AAC - None.mkv", "[2/3] The Signals - Long Road [bcdefghijkl].mkv",
             "Long Road [bcdefghijkl].mkv → The Signals/01x02 - Long Road - The Signals - Music - 1080 - 2 - AAC - "
             "None.mkv"):
    hv._line(line)
hv.bar.setValue(660)
settle(1.0)
hv.env_label.setText("✓ tools OK · yt-dlp 2026.11.01")   # after the real check (this machine may lack yt-dlp)
w.status("Organize…")
shot(w, "harvester")

from pr7h.artwork_ui import ImageChooser  # noqa: E402
ch = ImageChooser("movie", 603, "poster", "Quiet Engines")
ch.resize(1000, 640)
ch.show()
settle(1.5)
shot(ch, "image_chooser")
ch.close()
w.show_section("renamer")
w.close()
